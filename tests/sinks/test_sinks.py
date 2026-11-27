"""CSV and Excel sinks and the sink registry (BL-008, ADR-0019). Fictional data."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from openpyxl import load_workbook

from openleadscore.core import BreakdownItem
from openleadscore.sinks.base import Sink
from openleadscore.sinks.csv_sink import CsvSink
from openleadscore.sinks.excel_sink import MAX_WIDTH, ExcelSink
from openleadscore.sinks.model import EvidenceItem, LeadOutput, ScoreOutput
from openleadscore.sinks.registry import SinkError, available, sink_for

AT = datetime(2026, 11, 27, 9, 30, tzinfo=UTC)
PAGE = "https://wig-studio.example/brands"
WARM = LeadOutput(
    domain="wig-studio.example",
    status="scored",
    source_id="L-1",
    name="Wig Studio",
    label="Warm",
    total=45,
    fit=25,
    readiness=0,
    engagement=20,
    breakdown=(
        BreakdownItem(rule_id="F-TYPE", points=25, reason="business_type=wig_specialist"),
        BreakdownItem(rule_id="E-PRICING", points=20, reason="pricing_page in window"),
    ),
    evidence=(
        EvidenceItem("business_type", "wig_specialist", PAGE, "=We fit human hair wigs."),
        EvidenceItem("competitor_brands", "Brand A", PAGE),
    ),
    flags=("needs_contact",),
    emails=("hello@wig-studio.example",),
    phones=("+1 401 555 0100", "401 555 0123"),
    location_count=2,
    research="ok",
    researched_at=datetime(2026, 11, 20, 14, 0, tzinfo=timezone(timedelta(hours=-5))),
)
HOT = replace(WARM, source_id="L-2", domain="salon.example", name="Salon", label="Hot", total=70)
EQUAL = replace(WARM, source_id="L-3", domain="third.example", name="Third")
NONE = LeadOutput(domain="facebook.com", status="no_company_website")


def output(
    rows: tuple[LeadOutput, ...] = (WARM, NONE, HOT, EQUAL), **changes: object
) -> ScoreOutput:
    base = ScoreOutput(
        rows=rows,
        by_lead=True,
        scored_at=AT,
        as_of=AT - timedelta(hours=1),
        ruleset="rulesets/examples/wig_wholesale/ruleset.yaml",
        ruleset_version="ruleset-v1",
        fit_versions={"US": "fit-us", "EU": "fit-eu"},
        research_cost_usd=0.0123456789,
        attributions=("© OpenStreetMap contributors, ODbL",),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def values(path: Path, sheet: str) -> list[tuple[object, ...]]:
    return list(load_workbook(path)[sheet].iter_rows(values_only=True))


def summary_of(path: Path) -> dict[object, object]:
    return {row[0]: row[1] for row in values(path, "Summary")[1:]}


def test_ranked_puts_the_highest_total_first_keeps_input_order_among_equals() -> None:
    assert output().ranked() == (HOT, WARM, EQUAL, NONE)


def test_excel_workbook_sheets(tmp_path: Path) -> None:
    path = tmp_path / "raw" / "scores.xlsx"
    ExcelSink().write(output(), path)
    book = load_workbook(path)
    assert book.sheetnames == ["Summary", "Leads", "Breakdown", "Evidence", "Attribution"]
    summary = summary_of(path)
    assert summary["Scored at (UTC)"] == datetime(2026, 11, 27, 9, 30)
    assert summary["As of (UTC)"] == datetime(2026, 11, 27, 8, 30)
    assert summary["Ruleset"] == "rulesets/examples/wig_wholesale/ruleset.yaml"
    assert (summary["ruleset_version"], summary["fit_version EU"], summary["fit_version US"]) == (
        "ruleset-v1",
        "fit-eu",
        "fit-us",
    )
    assert summary["Research cost of the results used (USD)"] == 0.012346
    assert summary["Scoring cost (USD)"] == 0
    assert (summary["Leads"], summary["Scored"], summary["Not scored"]) == (4, 3, 1)
    assert (summary["Label: Warm"], summary["Label: Hot"]) == (2, 1)

    leads = values(path, "Leads")
    assert leads[0][:5] == ("source_id", "domain", "name", "label", "total")
    assert [row[0] for row in leads[1:]] == ["L-2", "L-1", "L-3", None]
    warm = dict(zip(leads[0], leads[2], strict=True))
    assert (warm["fit"], warm["engagement"], warm["flags"]) == (25, 20, "needs_contact")
    assert warm["phones"] == "+1 401 555 0100, 401 555 0123"
    assert warm["researched_at (UTC)"] == datetime(2026, 11, 20, 19, 0)  # -05:00 to UTC
    unscored = dict(zip(leads[0], leads[4], strict=True))
    assert (unscored["domain"], unscored["status"], unscored["label"]) == (
        "facebook.com",
        "no_company_website",
        None,
    )

    breakdown = values(path, "Breakdown")
    assert breakdown[0] == ("source_id", "domain", "name", "label", "rule_id", "points", "reason")
    assert breakdown[1] == ("L-2", "salon.example", "Salon", "Hot", "F-TYPE", 25,
                            "business_type=wig_specialist")  # fmt: skip
    assert len(breakdown) == 1 + 3 * 2

    evidence = values(path, "Evidence")
    assert evidence[0][-4:] == ("field", "value", "quote", "url")
    assert evidence[2][-4:] == ("competitor_brands", "Brand A", None, PAGE)
    assert values(path, "Attribution") == [
        ("attribution",),
        ("© OpenStreetMap contributors, ODbL",),
    ]


def test_text_from_websites_is_never_a_formula(tmp_path: Path) -> None:
    path = tmp_path / "scores.xlsx"
    ExcelSink().write(output(), path)
    quote = load_workbook(path)["Evidence"]["F2"]  # source_id, domain, name, field, value, quote
    assert (quote.value, quote.data_type) == ("=We fit human hair wigs.", "s")


def test_every_sheet_has_a_frozen_bold_header_a_filter_and_fitted_widths(tmp_path: Path) -> None:
    long_reason = "x" * 200
    rows = (replace(WARM, breakdown=(BreakdownItem(rule_id="R", points=1, reason=long_reason),)),)
    path = tmp_path / "scores.xlsx"
    ExcelSink().write(output(rows), path)
    book = load_workbook(path)
    for sheet in book.worksheets:
        assert sheet.freeze_panes == "A2"
        assert sheet.auto_filter.ref == sheet.dimensions
        assert all(cell.font.bold for cell in sheet[1])
    widths = book["Breakdown"].column_dimensions
    assert widths["G"].width == MAX_WIDTH  # the long reason is capped
    assert widths["E"].width == len("rule_id") + 2
    assert book["Leads"]["P2"].number_format == "yyyy-mm-dd hh:mm"


def test_domains_without_source_ids_and_without_attribution(tmp_path: Path) -> None:
    path = tmp_path / "scores.xlsx"
    ExcelSink().write(output(by_lead=False, attributions=()), path)
    book = load_workbook(path)
    assert "Attribution" not in book.sheetnames
    assert values(path, "Leads")[0][:3] == ("domain", "name", "label")
    assert summary_of(path)["Domains"] == 4


def test_csv_keeps_the_input_order_and_the_columns_of_ols_score(tmp_path: Path) -> None:
    path = tmp_path / "scores.csv"
    CsvSink().write(output(by_lead=False), path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# © OpenStreetMap contributors, ODbL"
    assert lines[1].startswith("domain,name,status,label,total,fit,readiness,engagement,breakdown")
    assert [line.split(",")[0] for line in lines[2:]] == [
        "wig-studio.example",
        "facebook.com",
        "salon.example",
        "third.example",
    ]
    assert lines[3] == "facebook.com,,no_company_website" + "," * 14
    assert '"business_type=wig_specialist: ""=We fit human hair wigs."" <' in lines[2]
    assert "competitor_brands=Brand A: <https://wig-studio.example/brands>" in lines[2]


@dataclass
class _Entry:
    value: str
    sink: type

    def load(self) -> type:
        return self.sink


class _JsonSink:
    name: str = "json"
    suffixes: tuple[str, ...] = (".json",)

    def write(self, output: ScoreOutput, path: Path) -> None:
        path.write_text(str(len(output.rows)))


class _OtherCsv(_JsonSink):
    name = "other"
    suffixes = (".csv",)


def test_the_sink_is_chosen_by_the_file_ending() -> None:
    assert isinstance(sink_for(Path("reports/raw/a.xlsx")), ExcelSink)
    assert isinstance(sink_for(Path("reports/raw/a.CSV")), CsvSink)
    with pytest.raises(SinkError, match=r"no sink writes \.txt \(use \.csv, \.xlsx\)"):
        sink_for(Path("a.txt"))
    with pytest.raises(SinkError, match="no sink writes files without an ending"):
        sink_for(Path("scores"))


def test_a_plugin_sink_is_added_and_may_not_take_a_used_ending() -> None:
    def plugins(*sinks: type) -> Iterable[_Entry]:
        return [_Entry(f"plugin.module:{s.__name__}", s) for s in sinks]

    found: tuple[Sink, ...] = available(lambda: plugins(_JsonSink))  # type: ignore[arg-type, return-value]
    assert [s.name for s in found] == ["csv", "xlsx", "json"]
    assert isinstance(sink_for(Path("a.json"), found), _JsonSink)
    with pytest.raises(
        SinkError, match=r"'plugin\.module:_OtherCsv' uses the name or an ending of sink 'csv'"
    ):
        available(lambda: plugins(_OtherCsv))  # type: ignore[arg-type, return-value]


def test_installed_plugins_are_read_from_the_entry_point_group() -> None:
    assert [s.name for s in available()][:2] == ["csv", "xlsx"]
