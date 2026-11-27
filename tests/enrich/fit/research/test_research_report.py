import csv
from pathlib import Path

import httpx2

from fetch_support import html
from llm_support import PRICING, reply, usage_json
from openleadscore.core.models import FitResult, FitStatus, Votes
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.enrich.fit.research.report import summary_text, write_csv
from openleadscore.enrich.fit.research.run import DomainOutcome, RunSummary, Status
from research_support import DOMAINS, Clock, FakeOpenAI, make_run, migrated_store, web

FIELDS = ["business_type", "segment", "competitor_brands", "association_member"]


def live_summary() -> RunSummary:
    refusal = httpx2.Response(200, json=reply(refusal=True, usage=usage_json()))
    timeout = httpx2.Response(500, json={})
    ai = FakeOpenAI(scripts={DOMAINS[0]: [refusal, timeout, refusal]})
    store, clock = migrated_store(), Clock()
    items = [DomainInput(d, "us") for d in (*DOMAINS, "missing.example")]
    items.append(DomainInput("nowhere.example", "Atlantis"))
    items.append(DomainInput("hairclub.com", "us"))
    return make_run(store, web(*DOMAINS).fetcher(), PRICING, clock, ai.provider()).run(items)


def test_live_summary_counts_cache_calls_failures_cost_and_agreement() -> None:
    text = summary_text(live_summary(), FIELDS, Path("reports/raw/research-x.csv"))
    lines = text.splitlines()
    assert lines[0].endswith("(live): succeeded")
    assert "Domains: 6; done 6; not done 0" in lines
    assert "Excluded by domain (not fetched): competitor 1" in lines
    assert lines[2].startswith("Preflight: model in response gpt-6-luna-2026-10-01, tier default")
    assert "Websites fetched: 4; no region: 1" in lines
    assert (
        "New LLM research: 3 domains, 9 calls; ok 2, failed 1, API errors (not cached) 0" in lines
    )
    assert "Failures by problem: llm_error 1, http_404 1" in lines
    assert "LLM call errors by kind: no_answer 2, transient 1" in lines
    assert any(
        line.startswith("Spent: 0.0") and line.endswith("of 1.00 USD budget") for line in lines
    )
    assert "All 3 calls agreed on every field: 2 of 2 (100%)" in lines
    assert lines[-1] == "Details (4 fields per domain): reports/raw/research-x.csv"


def test_summary_counts_nearly_empty_and_blocked_websites() -> None:
    store, clock = migrated_store(), Clock()
    site = web(DOMAINS[0])
    routes = {
        "empty.example": html("<p>Hi</p>"),
        "walled.example": html("<p>Access denied</p>", status=403),
        "challenge.example": html("<p>Access to this page has been denied.</p>"),
    }
    for domain, response in routes.items():
        site.routes[f"https://{domain}/"] = response
    site.routes["https://robots.example/robots.txt"] = html("User-agent: *\nDisallow: /")
    items = [DomainInput(d, "us") for d in (DOMAINS[0], *routes, "robots.example")]
    summary = make_run(store, site.fetcher(), PRICING, clock).run(items)
    lines = summary_text(summary, FIELDS, None).splitlines()
    assert "Nearly empty websites: 1 of 5 (20%)" in lines
    assert "Blocked websites: robots.txt 1, HTTP status 1, anti-bot page 1" in lines
    assert [o.blocked_by for o in summary.outcomes] == [None, None, "http", "anti_bot", "robots"]


def test_dry_and_stopped_summaries() -> None:
    store, clock = migrated_store(), Clock()
    dry = make_run(store, web(*DOMAINS).fetcher(), PRICING, clock).run(
        [DomainInput(d, "us") for d in DOMAINS]
    )
    text = summary_text(dry, FIELDS, None)
    assert "(dry run (no LLM calls)): succeeded" in text
    assert (
        f"Estimated LLM cost for 3 domains: expected {dry.expected_usd:.4f} USD (with prompt "
        f"cache), upper bound {dry.estimate_usd:.4f} USD (no cache; what the budget reserves)"
    ) in text
    assert 0 < dry.expected_usd < dry.estimate_usd
    assert "Preflight" not in text and "Details" not in text and "agreed" not in text
    assert "Nearly empty websites: 0 of 3 (0%)" in text
    none = summary_text(RunSummary("run-y", True, 0, None), FIELDS, None)
    assert "Nearly empty websites: 0 of 0\n" in none
    stopped = make_run(
        store, web(*DOMAINS).fetcher(), PRICING, clock, FakeOpenAI().provider(), budget_usd=0.001
    ).run([DomainInput(d, "us") for d in DOMAINS])
    assert "Stopped: budget 0.00 USD reached" in summary_text(stopped, FIELDS, None)


def test_csv_has_one_row_per_domain_with_values_and_votes(tmp_path: Path) -> None:
    summary = live_summary()
    path = tmp_path / "raw" / "research.csv"
    write_csv(path, summary, FIELDS)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    statuses = ["failed", "ok", "ok", "failed", "no_region", "excluded"]
    assert [r["status"] for r in rows] == statuses
    ok = rows[1]
    assert (ok["business_type"], ok["business_type_votes"]) == ("wig_specialist", "3/3")
    assert ok["competitor_brands"] == "Jon Renau" and ok["llm_calls"] == "3"
    assert ok["unanimous"] == "True" and ok["fit_cache_id"]
    assert (rows[0]["problem"], rows[0]["business_type"]) == ("llm_error", "")
    assert rows[4]["region"] == ""
    assert (rows[5]["domain"], rows[5]["problem"], rows[5]["llm_calls"]) == (
        "hairclub.com",
        "competitor",
        "0",
    )


def test_csv_writes_unknown_values_by_status(tmp_path: Path) -> None:
    unknown = FitResult(field="segment", status=FitStatus.UNKNOWN, votes=Votes(agree=1, runs=3))
    summary = RunSummary("run-x", False, 1, 1.0)
    summary.outcomes.append(DomainOutcome("alpha.example", "US", Status.OK, results=(unknown,)))
    path = tmp_path / "research.csv"
    write_csv(path, summary, FIELDS)
    (row,) = csv.DictReader(path.open(encoding="utf-8"))
    assert (row["segment"], row["segment_votes"], row["business_type"]) == ("unknown", "1/3", "")


def test_csv_lists_domains_not_done(tmp_path: Path) -> None:
    store, clock = migrated_store(), Clock()
    stopped = make_run(
        store, web(*DOMAINS).fetcher(), PRICING, clock, FakeOpenAI().provider(), budget_usd=0.001
    ).run([DomainInput(d, "us") for d in DOMAINS])
    path = tmp_path / "research.csv"
    write_csv(path, stopped, FIELDS)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert [(r["domain"], r["status"]) for r in rows] == [(d, "not_done") for d in DOMAINS]
