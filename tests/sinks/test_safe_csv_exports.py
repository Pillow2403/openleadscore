"""BL-071: every CSV the project writes (`ols discover`, its call list, `ols research`) escapes
external text that starts like a formula, through the shared `SafeCsvWriter`. Fictional data."""

import csv
import io
from pathlib import Path

import pytest

from openleadscore.core.models import FitResult, FitStatus
from openleadscore.discovery.leads import NO_WEBSITE, Place
from openleadscore.discovery.models import DiscoveredCompany
from openleadscore.discovery.report import write_call_list
from openleadscore.discovery.report import write_csv as write_discovery_csv
from openleadscore.enrich.fit.research.report import write_csv as write_research_csv
from openleadscore.enrich.fit.research.run import DomainOutcome, RunSummary, Status
from openleadscore.sinks.safe_text import FORMULA_STARTS, SafeCsvWriter, research_external_columns


def hostile(start: str) -> DiscoveredCompany:
    return DiscoveredCompany(
        "node",
        7,
        name=f"{start}HYPERLINK(1)",
        website=f"{start}web",
        email=f"{start}mail",
        phone=f"{start}1 401 555 0100",
        address=f"{start}addr",
        country=f"{start}US",
        state=f"{start}RI",
        types=("shop",),
        matched_tags={"shop": f"{start}x"},
    )


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:  # a "\r" in a cell stays "\r"
        handle.readline()  # the attribution line
        return list(csv.DictReader(handle))


@pytest.mark.parametrize("start", FORMULA_STARTS)
def test_discover_csv_escapes_every_openstreetmap_text(tmp_path: Path, start: str) -> None:
    path = tmp_path / "places.csv"
    write_discovery_csv(path, (Place(hostile(start), f"{start}d.example", None),), "(c) OSM")
    (row,) = rows(path)
    for column in ("domain", "name", "website", "email", "phone", "address", "state", "country"):
        assert row[column].startswith("'" + start), column
    assert row["matched_tags"] == f"shop={start}x"  # starts with the key, already safe
    assert (row["is_key"], row["location_count"], row["osm_id"]) == ("0", "0", "7")


@pytest.mark.parametrize("start", FORMULA_STARTS)
def test_call_list_escapes_every_openstreetmap_text(tmp_path: Path, start: str) -> None:
    path = tmp_path / "calls.csv"
    assert write_call_list(path, (Place(hostile(start), None, NO_WEBSITE),), "(c) OSM") == 1
    (row,) = rows(path)
    for column in ("name", "phone", "email", "address", "state", "country", "website"):
        assert row[column].startswith("'" + start), column
    assert (row["reason"], row["osm_id"]) == (NO_WEBSITE, "7")


@pytest.mark.parametrize("start", FORMULA_STARTS)
def test_research_csv_escapes_domains_and_fit_values(tmp_path: Path, start: str) -> None:
    brands = FitResult(field="brands", status=FitStatus.OK, value=(f"{start}Brand", "Other"))
    kind = FitResult(field="kind", status=FitStatus.OK, value=f"{start}cafe")
    outcome = DomainOutcome(f"{start}d.example", "US", Status.OK, results=(brands, kind))
    summary = RunSummary("run-z", False, 1, None, [outcome], pending=(f"{start}later.example",))
    path = tmp_path / "research.csv"
    write_research_csv(path, summary, ["brands", "kind"])
    with path.open(newline="", encoding="utf-8") as handle:
        done, pending = list(csv.DictReader(handle))
    assert done["domain"] == f"'{start}d.example"
    assert done["brands"] == f"'{start}Brand|Other"
    assert done["kind"] == f"'{start}cafe"
    assert (done["status"], done["llm_calls"], done["cost_usd"]) == ("ok", "0", "0.000000")
    assert pending["domain"] == f"'{start}later.example" and pending["status"] == "not_done"


def test_research_external_columns_are_the_domain_and_each_field() -> None:
    assert research_external_columns(["a", "b"]) == {"domain", "a", "b"}


def test_safe_writer_leaves_other_columns_and_needs_one_cell_per_column() -> None:
    handle = io.StringIO()
    writer = SafeCsvWriter(handle, ("text", "number"), {"text"})
    writer.writerow(["=1+1", "-15"])
    assert handle.getvalue().splitlines() == ["text,number", "'=1+1,-15"]
    with pytest.raises(ValueError, match="zip"):
        writer.writerow(["only one"])
