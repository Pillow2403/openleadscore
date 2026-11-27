"""`ols score --leads` and `ols leads domains` end to end on fictional data (ADR-0018): Fit from
the stored research of each lead's domain, Engagement from its events, no fetch, no LLM call."""

import csv
from pathlib import Path

import pytest
import yaml
from openpyxl import load_workbook
from typer.testing import CliRunner

from openleadscore.cli import app
from openleadscore.scoring import load_ruleset, ruleset_version
from support import DISCOVERY_PATH, WIG_PATH, freemail, rival_exclusions  # noqa: F401
from test_cli_score import db  # noqa: F401  (fixture: fictional stored research)

runner = CliRunner()
pytestmark = pytest.mark.usefixtures("freemail")  # L-1's email is at a free provider


def wig_path(tmp_path: Path) -> Path:
    """wig_wholesale with the fictional competitor of L-3 (an overlay: same research)."""
    path = tmp_path / "wig-with-rival.yaml"
    overlay = {"extends": str(WIG_PATH), "domain_exclusions": rival_exclusions()}
    path.write_text(yaml.safe_dump(overlay), encoding="utf-8")
    return path


AS_OF = "2026-11-24T12:00:00+00:00"
LEADS = (
    "Record ID,Company,Website,Country,Email,Created\n"
    "L-1,Wig Studio,https://shop.example/,US,owner@freemail.example,2026-11-01\n"
    "L-2,Wig Studio Annex,,US,manager@shop.example,2026-11-02\n"  # same domain: same research
    "L-3,Rival Partner,partner.example,US,jane@rival-wigs.example,\n"  # competitor email domain
    "L-4,No Contact,,US,,\n"
    "L-5,Quiet Salon,quiet.example,US,,\n"
)
EVENTS = (
    "Record ID,Activity,When\n"
    "L-1,wholesale_form,2026-11-20\n"
    "L-1,email_open,2026-11-21T08:00:00Z\n"
    "L-1,email_open,2026-11-22\n"  # each type counts once
    "L-2,pricing_page,2026-01-01\n"  # outside the 90-day window
    "L-9,email_open,2026-11-20\n"  # not in the leads file: ignored and counted
)
MAPPING = (
    "leads:\n  source_id: Record ID\n  company: Company\n  website: Website\n  domain: null\n"
    "  country: Country\n  email: Email\n  created_at: Created\n"
    "events:\n  source_id: Record ID\n  type: Activity\n  occurred_at: When\n"
)


def files(tmp_path: Path, leads: str = LEADS, events: str = EVENTS) -> dict[str, str]:
    paths = {"--leads": leads, "--events": events, "--mapping": MAPPING}
    for option, text in paths.items():
        (tmp_path / option.strip("-")).write_text(text, encoding="utf-8")
    return {option: str(tmp_path / option.strip("-")) for option in paths}


def score(tmp_path: Path, db: Path, **given: str) -> tuple[int, str, str, list[dict[str, str]]]:  # noqa: F811
    out = tmp_path / "raw" / "leads-scores.csv"
    args = {
        "--ruleset": str(wig_path(tmp_path)),
        "--out": str(out),
        "--db": str(db),
        "--as-of": AS_OF,
    }
    args |= given
    result = runner.invoke(app, ["score", *[x for kv in args.items() for x in kv]])
    text = out.read_text(encoding="utf-8").splitlines() if out.exists() else []
    rows = list(csv.DictReader(line for line in text if not line.startswith("# ")))
    return result.exit_code, result.stdout, result.stderr, rows


def test_score_leads_with_events(tmp_path: Path, db: Path) -> None:  # noqa: F811
    code, stdout, _, rows = score(tmp_path, db, **files(tmp_path))
    assert code == 0, stdout
    assert list(rows[0])[:3] == ["source_id", "domain", "name"]
    by = {r["source_id"]: r for r in rows}
    assert list(by) == ["L-1", "L-2", "L-3", "L-4", "L-5"]  # the file's order
    one = by["L-1"]
    assert (one["domain"], one["name"], one["research"]) == ("shop.example", "Wig Studio", "ok")
    assert (one["fit"], one["engagement"], one["total"]) == ("25", "35", "60")
    assert "wholesale_form" in one["breakdown"] and "email_open" in one["breakdown"]
    two = by["L-2"]  # a company email domain is the research domain; its event is too old
    assert (two["domain"], two["fit"], two["engagement"]) == ("shop.example", "25", "0")
    assert (by["L-3"]["label"], by["L-3"]["exclusion_reason"]) == ("Excluded", "competitor")
    assert (by["L-4"]["label"], by["L-4"]["exclusion_reason"]) == ("Excluded", "no_contact_info")
    assert (by["L-4"]["domain"], by["L-4"]["research"]) == ("", "none")
    assert (by["L-5"]["research"], by["L-5"]["label"]) == ("failed", "Needs Review")
    lines = stdout.splitlines()
    assert lines[0] == f"Scored 5 of 5 leads as of {AS_OF}"
    assert lines[1] == "Ignored 1 events of source ids not in " + files(tmp_path)["--leads"]


def test_score_leads_without_events_or_mapping(tmp_path: Path, db: Path) -> None:  # noqa: F811
    leads = tmp_path / "plain.csv"
    leads.write_text("source_id,company,domain,country\nA-1,Wig Studio,shop.example,US\n")
    code, stdout, _, rows = score(tmp_path, db, **{"--leads": str(leads)})
    assert code == 0, stdout
    assert (rows[0]["source_id"], rows[0]["fit"], rows[0]["engagement"]) == ("A-1", "25", "0")
    assert "Ignored" not in stdout


@pytest.mark.parametrize(
    ("leads", "events", "message"),
    [
        ("Id,Company\n1,A\n", EVENTS, "missing columns 'Record ID' (source_id)"),
        (LEADS, "Record ID,Activity,When\nL-1,webinar,2026-11-20\n", "event type 'webinar'"),
        (LEADS, "Record ID,Activity,When\nL-1,email_open,11/20/2026\n", "line 2: occurred_at"),
    ],
)
def test_score_leads_reports_file_problems(
    tmp_path: Path,
    db: Path,  # noqa: F811
    leads: str,
    events: str,
    message: str,
) -> None:
    code, _, stderr, rows = score(tmp_path, db, **files(tmp_path, leads, events))
    assert code == 2 and message in stderr and rows == []


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({}, "give either --domains-file or --leads"),
        ({"--leads": "a.csv", "--domains-file": "d.txt"}, "give either --domains-file or --leads"),
        ({"--domains-file": "d.txt", "--events": "e.csv"}, "--events and --mapping need --leads"),
    ],
)
def test_score_needs_one_input(
    tmp_path: Path,
    db: Path,  # noqa: F811
    given: dict[str, str],
    message: str,
) -> None:
    code, _, stderr, _ = score(tmp_path, db, **given)
    assert code == 2 and message in stderr


def test_events_need_a_ruleset_with_engagement(tmp_path: Path, db: Path) -> None:  # noqa: F811
    given = files(tmp_path) | {"--ruleset": str(DISCOVERY_PATH)}
    code, _, stderr, _ = score(tmp_path, db, **given)
    assert code == 2 and "the ruleset has no engagement section" in stderr


def test_leads_domains_writes_each_research_domain_once(tmp_path: Path) -> None:
    given = files(tmp_path)
    out = tmp_path / "raw" / "domains.txt"
    result = runner.invoke(
        app,
        ["leads", "domains", "--leads", given["--leads"], "--mapping", given["--mapping"],
         "--ruleset", str(wig_path(tmp_path)), "--out", str(out)],
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    assert out.read_text(encoding="utf-8") == "quiet.example,US\nshop.example,US\n"
    assert result.stdout.splitlines() == [
        f"Leads: 5; domains written: 2 to {out}",
        "Not researched: excluded (competitor) 1, excluded (no_contact_info) 1",
    ]


def test_leads_domains_reports_file_problems(tmp_path: Path) -> None:
    leads = tmp_path / "leads.csv"
    leads.write_text("id\n1\n", encoding="utf-8")
    result = runner.invoke(
        app,
        ["leads", "domains", "--leads", str(leads), "--ruleset", str(WIG_PATH), "--out", "x.txt"],
    )
    assert result.exit_code == 2 and "missing columns 'source_id'" in result.stderr


def test_the_leads_own_contacts_count_for_readiness(tmp_path: Path, db: Path) -> None:  # noqa: F811
    leads = tmp_path / "plain.csv"
    leads.write_text(
        "source_id,company,domain,country,email\nA-1,New Shop,,US,hello@new-shop.example\n"
    )
    given = {"--leads": str(leads), "--ruleset": str(DISCOVERY_PATH)}
    code, stdout, _, rows = score(tmp_path, db, **given)
    assert code == 0, stdout
    assert rows[0]["domain"] == "new-shop.example"
    assert "has_email: hello@new-shop.example (source)" in rows[0]["breakdown"]
    assert rows[0]["emails"] == "hello@new-shop.example"


def test_score_to_excel_by_the_file_ending(tmp_path: Path, db: Path) -> None:  # noqa: F811
    out = tmp_path / "raw" / "leads-scores.xlsx"
    code, stdout, _, _ = score(tmp_path, db, **files(tmp_path), **{"--out": str(out)})
    assert code == 0, stdout
    book = load_workbook(out)
    assert book.sheetnames == ["Summary", "Leads", "Breakdown", "Evidence", "Attribution"]
    leads = list(book["Leads"].iter_rows(values_only=True))
    header = leads[0]
    ranked = [(row[0], row[header.index("total")]) for row in leads[1:]]
    assert ranked == [("L-1", 60), ("L-2", 25), ("L-3", 0), ("L-4", 0), ("L-5", 0)]  # input order
    # among equal totals
    summary = {row[0]: row[1] for row in book["Summary"].iter_rows(min_row=2, values_only=True)}
    assert summary["Leads"] == 5 and summary["Label: Excluded"] == 2
    assert summary["ruleset_version"] == ruleset_version(load_ruleset(wig_path(tmp_path)))
    assert summary["Research cost of the results used (USD)"] == 0  # the fixture logs no calls
    assert f"Details: {out}" in stdout


def test_score_refuses_an_unknown_file_ending(tmp_path: Path, db: Path) -> None:  # noqa: F811
    given = files(tmp_path) | {"--out": str(tmp_path / "scores.txt")}
    code, _, stderr, _ = score(tmp_path, db, **given)
    assert code == 2 and "no sink writes .txt (use .csv, .xlsx)" in stderr
