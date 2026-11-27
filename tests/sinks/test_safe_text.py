"""BL-070: text from outside never starts like a formula in the CSV; numbers and the code's own
values are unchanged; the Excel sink writes such text as text. Fictional data."""

import csv
from datetime import UTC, datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

from openleadscore.core import BreakdownItem
from openleadscore.sinks.csv_sink import COLUMNS, CsvSink
from openleadscore.sinks.excel_sink import ExcelSink
from openleadscore.sinks.model import EvidenceItem, LeadOutput, ScoreOutput
from openleadscore.sinks.safe_text import EXTERNAL_TEXT_COLUMNS, FORMULA_STARTS, safe_cell

AT = datetime(2026, 11, 27, tzinfo=UTC)


@pytest.mark.parametrize("start", FORMULA_STARTS)
def test_text_starting_like_a_formula_gets_a_leading_quote(start: str) -> None:
    assert safe_cell(f"{start}HYPERLINK(1)") == f"'{start}HYPERLINK(1)"


@pytest.mark.parametrize(
    "value", ["Wig Studio", "'quoted", " =space first", "a=b", "", 5, -15, 0.5, None]
)
def test_other_values_are_unchanged(value: object) -> None:
    assert safe_cell(value) == value


def lead(start: str) -> LeadOutput:
    text = f"{start}cmd|' /C calc'!A0"
    return LeadOutput(
        domain=f"{start}shop.example",
        status="scored",
        source_id=f"{start}L-1",
        name=text,
        label="Warm",
        total=-5,
        fit=-15,
        readiness=0,
        engagement=10,
        breakdown=(BreakdownItem(rule_id="F-SEGMENT", points=-15, reason=text),),
        evidence=(EvidenceItem("segment", text, "https://shop.example/", text),),
        flags=("needs_contact",),
        emails=(f"{start}a@shop.example",),
        phones=(f"{start}1 401 555 0100",),
        location_count=1,
        research="ok",
    )


def output(start: str, by_lead: bool = True) -> ScoreOutput:
    return ScoreOutput(
        rows=(lead(start),),
        by_lead=by_lead,
        scored_at=AT,
        as_of=AT,
        ruleset="r.yaml",
        ruleset_version="v",
        fit_versions={"US": "f"},
        research_cost_usd=0.0,
    )


def test_the_external_columns_are_csv_columns() -> None:
    assert EXTERNAL_TEXT_COLUMNS.issubset({"source_id", *COLUMNS})


@pytest.mark.parametrize("start", FORMULA_STARTS)
def test_csv_cells_of_external_columns_never_start_like_a_formula(
    tmp_path: Path, start: str
) -> None:
    path = tmp_path / "scores.csv"
    CsvSink().write(output(start), path)
    with path.open(newline="", encoding="utf-8") as handle:
        (row,) = csv.DictReader(handle)
    for column in EXTERNAL_TEXT_COLUMNS:
        assert not row[column].startswith(FORMULA_STARTS), column
    assert row["source_id"] == f"'{start}L-1" and row["name"].startswith(f"'{start}cmd|")
    assert row["emails"] == f"'{start}a@shop.example"
    assert (row["total"], row["fit"], row["readiness"]) == ("-5", "-15", "0")  # numbers as they are
    assert (row["label"], row["status"], row["flags"]) == ("Warm", "scored", "needs_contact")


def test_a_domains_file_output_is_protected_too(tmp_path: Path) -> None:
    path = tmp_path / "scores.csv"
    CsvSink().write(output("=", by_lead=False), path)
    with path.open(newline="", encoding="utf-8") as handle:
        (row,) = csv.DictReader(handle)
    assert row["domain"] == "'=shop.example" and "source_id" not in row


@pytest.mark.parametrize("start", FORMULA_STARTS)
def test_excel_writes_external_text_as_text_never_as_a_formula(tmp_path: Path, start: str) -> None:
    path = tmp_path / "scores.xlsx"
    ExcelSink().write(output(start), path)
    book = load_workbook(path)
    texts = [
        cell
        for sheet in book.worksheets
        for row in sheet.iter_rows(min_row=2)
        for cell in row
        if isinstance(cell.value, str) and cell.value.startswith(start)
    ]
    assert texts and all(cell.data_type == "s" for cell in texts)
    leads = list(book["Leads"].iter_rows(values_only=True))
    total = dict(zip(leads[0], leads[1], strict=True))["total"]
    assert total == -5
