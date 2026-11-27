"""Domain exclusions and refused redirects in a research run (R-09). Nothing leaves the process."""

import httpx2
import pytest

from fetch_support import html, redirect
from llm_support import PRICING
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.enrich.fit.research.run import MAX_API_ERROR_STREAK, Status
from research_support import (
    DOMAINS,
    HOME,
    Clock,
    FakeOpenAI,
    make_run,
    migrated_store,
    research_order,
    web,
)

US = "United States"


def leads(*domains: str, country: str | None = US) -> list[DomainInput]:
    return [DomainInput(d, country) for d in domains]


@pytest.mark.parametrize("domain", ["hairclub.com", "www.bosley.com", "eu.aderans.com"])
def test_a_competitor_domain_is_excluded_without_fetch_llm_call_or_storage(domain: str) -> None:
    store, site, ai, clock = migrated_store(), web(), FakeOpenAI(), Clock()
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(domain))
    (outcome,) = summary.outcomes
    assert (outcome.status, outcome.problem, outcome.region) == (
        Status.EXCLUDED,
        "competitor",
        None,
    )
    assert site.requests == [] and ai.llm_calls == 0
    assert store.fit_history(domain) == () and store.snapshots(domain) == ()
    assert store.fetch_calls(summary.run_id) == ()
    assert summary.counts() == {"excluded": 1}


def test_exclusion_comes_before_the_region_and_the_cache() -> None:
    store, site, ai, clock = migrated_store(), web("hairclub.com"), FakeOpenAI(), Clock()
    first = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(
        leads("hairclub.com", country="Atlantis")
    )
    assert first.outcomes[0].status is Status.EXCLUDED  # not no_region


def test_excluded_domains_do_not_reset_the_api_error_streak() -> None:
    domains = [f"site-{n}.example" for n in range(MAX_API_ERROR_STREAK)]
    mixed = [*domains[:2], "jonrenau.com", *domains[2:], "late.example"]
    store, site, clock = migrated_store(), web(*domains, "late.example"), Clock()
    failures: list[httpx2.Response | Exception] = [httpx2.Response(500, json={})] * 3
    researched = [*domains, "late.example"]
    ai = FakeOpenAI(scripts={d: list(failures) for d in researched})
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(*mixed))
    statuses = [o.status for o in summary.outcomes]
    assert statuses.count(Status.LLM_API_ERROR) == MAX_API_ERROR_STREAK
    assert {o.domain: o.status for o in summary.outcomes}["jonrenau.com"] is Status.EXCLUDED
    # The excluded domain is settled before any research, so it cannot break the streak.
    assert summary.status == "failed" and summary.pending == (research_order(researched)[-1],)


@pytest.mark.parametrize(
    ("target", "problem"),
    [
        ("https://www.hairclub.com/", "redirect_to_competitor_site"),
        ("https://m.facebook.com/wig.studio", "redirect_to_platform"),
        ("https://linktr.ee/wigstudio", "redirect_to_platform"),
        ("https://gmail.com/", "redirect_to_platform"),
    ],
)
def test_a_refused_redirect_is_a_cached_failure_without_llm_call(target: str, problem: str) -> None:
    store, site, ai, clock = migrated_store(), web(), FakeOpenAI(), Clock()
    site.routes[f"https://{DOMAINS[0]}/"] = redirect(target)
    site.routes[target] = html(HOME.format(name="Somewhere else"))  # the target page is usable
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    (outcome,) = summary.outcomes
    assert (outcome.status, outcome.problem, outcome.blocked_by) == (Status.FAILED, problem, None)
    assert ai.llm_calls == 0
    # the home page and its redirect target only (as in the original): no related page
    assert [u for u in site.urls if not u.endswith("/robots.txt")] == [
        f"https://{DOMAINS[0]}/",
        target,
    ]
    (record,) = store.fit_history(DOMAINS[0])
    assert (record.status, record.problem) == ("failed", problem)
    assert record.detail is not None and record.detail.startswith(f"{DOMAINS[0]} -> ")
