"""`ols score` end to end on fictional stored data: no fetch, no LLM call (ADR-0016, R-11)."""

import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import JsonValue
from typer.testing import CliRunner

from openleadscore.cli import app
from openleadscore.core import FitResult, FitStatus
from openleadscore.enrich.fit.llm.prompt import load_prompt_files
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.llm.version import fit_version
from openleadscore.store.records import DiscoveredRecord, FitRecord, RunRecord, SnapshotRecord
from openleadscore.store.records import FitStatus as FitStatusName
from openleadscore.store.sqlite import SqliteStore
from support import DISCOVERY_PATH, WIG_PATH, wig

runner = CliRunner()
AT = datetime(2026, 11, 20, 9, tzinfo=UTC)
AS_OF = "2026-11-24T12:00:00+00:00"
PAGE = "https://shop.example/collections/wigs"  # a store page (R-14)


def us_version() -> str:
    ruleset = wig()
    assert ruleset.llm is not None
    settings = LlmSettings(service_tier=ruleset.llm.service_tier)
    prompt = load_prompt_files(WIG_PATH.parent, ruleset)
    return fit_version(ruleset, "US", prompt, settings.runs, settings.model)


def research(
    domain: str,
    status: FitStatusName = "ok",
    version: str | None = None,
    at: datetime = AT,
    results: tuple[FitResult, ...] = (),
    answers: JsonValue = None,
) -> FitRecord:
    return FitRecord(
        domain=domain,
        region="US",
        fit_version=version or us_version(),
        content_hash="h",
        status=status,
        model="gpt-6-luna",
        researched_at=at,
        expires_at=at + timedelta(days=90),
        results=results,
        answers=answers,
        problem=None if status == "ok" else "near_empty",
    )


WIG_SHOP = FitResult(
    field="business_type",
    status=FitStatus.OK,
    value="wig_specialist",
    evidence_urls={"wig_specialist": PAGE},
)
ANSWERS: JsonValue = {
    "runs": [
        None,
        {
            "answer": {
                "fields": {
                    "business_type": {
                        "value": "wig_specialist",
                        "confidence": 0.9,
                        "evidence": [{"quote": "We fit human hair wigs.", "url": PAGE}],
                    }
                }
            },
            "extras": {},
        },
    ],
    "errors": [None, None],
    "rejections": [],
}


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "ols.sqlite"
    store = SqliteStore(path)
    store.migrate()
    store.start_run(RunRecord("disc", "discover", "live", "v", AT))
    store.add_fit(research("shop.example", results=(WIG_SHOP,), answers=ANSWERS))
    store.add_fit(research("quiet.example", status="failed"))
    store.add_fit(research("old.example", version="another-fit-version"))
    store.add_fit(research("late.example", at=datetime(2026, 11, 25, tzinfo=UTC)))
    store.add_discovered(
        [
            DiscoveredRecord(
                "disc",
                "osm_overpass",
                "node",
                1,
                "shop.example",
                None,
                True,
                2,
                "ODbL-1.0",
                AT,
                name="Wig Studio",
                email="hello@shop.example",
            ),
            DiscoveredRecord(
                "disc",
                "osm_overpass",
                "way",
                5,
                "shop.example",
                None,
                False,
                2,
                "ODbL-1.0",
                AT,
                phone="+1 401 555 0100",
            ),
            DiscoveredRecord(
                "disc",
                "osm_overpass",
                "node",
                7,
                "phone.example",
                None,
                True,
                1,
                "ODbL-1.0",
                AT,
                name="Phone Salon",
                phone="+1 401 555 0177",
            ),
        ]
    )
    contacts: JsonValue = {
        "shop_pages": [PAGE],
        "emails": [{"value": "HELLO@shop.example", "url": PAGE}],
        "phones": [{"value": "401 555 0123", "url": PAGE}],
    }
    store.add_snapshot(SnapshotRecord(None, "shop.example", "US", AT, contacts=contacts))
    store.add_snapshot(
        SnapshotRecord(
            None,
            "shop.example",
            "US",
            AT + timedelta(days=9),
            contacts={"shop_pages": [], "emails": [], "phones": []},
        )
    )
    store.close()
    return path


DOMAINS = "\n".join(
    [
        "shop.example,United States",
        "phone.example,us",
        "quiet.example,us",
        "old.example,us",
        "late.example,us",
        "hairclub.com,us",
        "facebook.com,us",
        "nowhere.example,Atlantis",
    ]
)


def run(tmp_path: Path, db: Path, *extra: str) -> tuple[list[str], list[dict[str, str]]]:
    domains = tmp_path / "domains.txt"
    domains.write_text(DOMAINS, encoding="utf-8")
    out = tmp_path / "raw" / "scores.csv"
    result = runner.invoke(
        app,
        [
            "score",
            "--ruleset",
            str(DISCOVERY_PATH),
            "--domains-file",
            str(domains),
            "--out",
            str(out),
            "--db",
            str(db),
            *extra,
        ],
    )
    assert result.exit_code == 0, result.output
    lines = out.read_text(encoding="utf-8").splitlines()
    return result.stdout.splitlines(), [
        dict(zip(lines[1].split(","), r, strict=True)) for r in csv.reader(lines[2:])
    ]


def test_score_reads_research_discovery_and_snapshots(tmp_path: Path, db: Path) -> None:
    stdout, rows = run(tmp_path, db, "--as-of", AS_OF)
    by = {r["domain"]: r for r in rows}
    assert [r["domain"] for r in rows] == [line.split(",")[0] for line in DOMAINS.splitlines()]
    shop = by["shop.example"]
    assert (shop["name"], shop["status"], shop["label"], shop["total"]) == (
        "Wig Studio",
        "scored",
        "Warm",
        "45",
    )
    assert (shop["fit"], shop["readiness"], shop["engagement"]) == ("25", "20", "0")
    assert shop["breakdown"] == (
        "F-TYPE +25 business_type=wig_specialist | R-ONLINE-STORE +8 has_online_store: "
        f"{PAGE} | R-EMAIL +6 has_email: hello@shop.example (osm) | "
        "R-LOCATIONS +6 location_count_gte: 2 places"
    )
    assert shop["evidence"] == f'business_type=wig_specialist: "We fit human hair wigs." <{PAGE}>'
    assert shop["emails"] == "hello@shop.example"  # the page's copy in upper case is the same
    assert shop["phones"] == "'+1 401 555 0100|401 555 0123"  # a leading + is escaped (BL-070)
    assert (shop["location_count"], shop["research"], shop["flags"]) == ("2", "ok", "")
    assert shop["researched_at"] == AT.isoformat()
    phone = by["phone.example"]
    assert (phone["label"], phone["research"], phone["readiness"], phone["flags"]) == (
        "Needs Review",
        "none",
        "3",
        "",
    )
    quiet = by["quiet.example"]
    assert (quiet["research"], quiet["flags"], quiet["exclusion_reason"]) == (
        "failed",
        "needs_contact",
        "",
    )
    assert by["old.example"]["research"] == "none"  # another fit_version is never used
    assert by["late.example"]["research"] == "none"  # researched after --as-of
    assert (by["hairclub.com"]["label"], by["hairclub.com"]["exclusion_reason"]) == (
        "Excluded",
        "competitor",
    )
    assert (by["facebook.com"]["status"], by["facebook.com"]["label"]) == ("no_company_website", "")
    assert by["nowhere.example"]["research"] == "none"  # no region
    assert stdout[0] == f"Scored 7 of 8 domains as of {AS_OF}"
    assert stdout[1] == "Labels: Needs Review 5, Warm 1, Excluded 1"
    assert stdout[2] == "Research: none 5, ok 1, failed 1"
    assert stdout[3] == "Flags: needs_contact 5"
    assert stdout[-1] == "© OpenStreetMap contributors, ODbL"
    assert (
        (tmp_path / "raw" / "scores.csv")
        .read_text()
        .startswith("# © OpenStreetMap contributors, ODbL\n")
    )


def test_the_newest_snapshot_before_as_of_is_used(tmp_path: Path, db: Path) -> None:
    _, rows = run(tmp_path, db, "--as-of", "2026-12-01")  # the later snapshot: no shop, no contact
    shop = next(r for r in rows if r["domain"] == "shop.example")
    assert "R-ONLINE-STORE" not in shop["breakdown"] and shop["emails"] == "hello@shop.example"


def test_without_discovery_data_no_attribution(tmp_path: Path) -> None:
    path = tmp_path / "empty.sqlite"
    SqliteStore(path).migrate()
    domains = tmp_path / "d.txt"
    domains.write_text("shop.example\n", encoding="utf-8")
    out = tmp_path / "s.csv"
    result = runner.invoke(
        app,
        [
            "score",
            "--ruleset",
            str(WIG_PATH),
            "--domains-file",
            str(domains),
            "--out",
            str(out),
            "--db",
            str(path),
            "--as-of",
            "2026-11-24",
        ],
    )
    assert result.exit_code == 0, result.output
    assert out.read_text().startswith("domain,name,status,label")
    assert "Labels: Needs Review 1" in result.stdout and "Flags: none" in result.stdout
    assert "OpenStreetMap" not in result.stdout


@pytest.mark.parametrize(
    ("args", "message", "code"),
    [
        (["--as-of", "yesterday"], "is not an ISO 8601", 2),
        (["--ruleset", "missing.yaml"], "cannot read file", 2),
        (["--domains-file", "missing.txt"], "No such file", 2),
        (["--db", "missing.sqlite"], "run `ols db migrate` first", 1),
    ],
)
def test_errors(tmp_path: Path, args: list[str], message: str, code: int) -> None:
    domains = tmp_path / "d.txt"
    domains.write_text("shop.example\n", encoding="utf-8")
    base = {
        "--ruleset": str(DISCOVERY_PATH),
        "--domains-file": str(domains),
        "--out": str(tmp_path / "s.csv"),
        "--db": str(tmp_path / "missing.sqlite"),
    }
    base |= dict(zip(args[::2], args[1::2], strict=True))
    result = runner.invoke(app, ["score", *[x for kv in base.items() for x in kv]])
    assert result.exit_code == code and message in result.stderr


def test_a_ruleset_without_llm(tmp_path: Path) -> None:
    text = DISCOVERY_PATH.read_text(encoding="utf-8").replace(
        "extends: ../wig_wholesale/ruleset.yaml", f"extends: {WIG_PATH}"
    )
    child = tmp_path / "child.yaml"
    child.write_text(text + "llm: null\n", encoding="utf-8")
    domains = tmp_path / "d.txt"
    domains.write_text("shop.example\n", encoding="utf-8")
    result = runner.invoke(
        app, ["score", "--ruleset", str(child), "--domains-file", str(domains), "--out", "x.csv"]
    )
    assert result.exit_code == 2 and "has no llm section" in result.stderr
