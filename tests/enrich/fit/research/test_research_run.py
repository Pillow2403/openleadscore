from datetime import timedelta
from typing import cast

import httpx2
import pytest

from fetch_support import redirect
from llm_support import PRICING, reply, usage_json
from openleadscore.core.models import FitStatus
from openleadscore.enrich.fit.answers import LlmAnswer, Page
from openleadscore.enrich.fit.consensus import combine
from openleadscore.enrich.fit.research.convert import PREFLIGHT_DOMAIN
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.enrich.fit.research.run import MAX_API_ERROR_STREAK, ResearchRun, Status
from openleadscore.enrich.fit.verify import FitChecker
from openleadscore.store.migrate import SchemaNotCurrentError
from openleadscore.store.records import FitRecord, LlmCallRecord
from openleadscore.store.sqlite import SqliteStore
from research_support import (
    DOMAINS,
    SETTINGS,
    Clock,
    FakeOpenAI,
    make_run,
    migrated_store,
    research_order,
    site_routes,
    web,
)
from support import WIG_PATH, wig, wig_data

US = "United States"


def leads(*domains: str) -> list[DomainInput]:
    return [DomainInput(d, US) for d in domains]


def domain_calls(store: SqliteStore, run_id: str) -> list[LlmCallRecord]:
    """The run's logged calls without the preflight probe."""
    return [c for c in store.llm_calls(run_id) if c.domain != PREFLIGHT_DOMAIN]


def values(results: tuple[object, ...]) -> dict[str, object]:
    return {r.field: r.value for r in results}  # type: ignore[attr-defined]


def test_three_domains_then_a_second_run_uses_the_cache_without_llm_calls() -> None:
    store, site, ai, clock = migrated_store(), web(*DOMAINS), FakeOpenAI(), Clock()
    first = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(*DOMAINS))
    assert first.status == "succeeded" and first.check is not None
    assert [o.status for o in first.outcomes] == [Status.OK] * 3
    assert values(first.outcomes[0].results) == {
        "business_type": "wig_specialist",
        "segment": "neutral",
        "competitor_brands": ("Jon Renau",),
        "association_member": "yes",
        "competitor_site": "no",
    }
    assert all(o.unanimous for o in first.outcomes)
    assert ai.llm_calls == 9
    probe, *calls = store.llm_calls(first.run_id)
    assert (probe.domain, probe.fit_cache_id, probe.cost_usd) == (
        PREFLIGHT_DOMAIN,
        None,
        first.check.cost_usd,
    )
    assert [c.call_no for c in calls] == [1, 2, 3] * 3
    assert all(c.fit_cache_id is not None and c.error is None for c in calls)
    assert all(c.served_model == "gpt-6-luna-2026-10-01" for c in calls)
    spent = sum(c.cost_usd for c in calls) + first.check.cost_usd
    assert first.spent_usd == pytest.approx(spent) and spent > 0
    run = store.get_run(first.run_id)
    assert (run.status, run.mode, run.counts) == ("succeeded", "live", {"ok": 3})
    assert run.cost_usd == pytest.approx(first.spent_usd)
    assert set(run.params["fit_versions"]) == {"US", "EU"}  # type: ignore[arg-type]
    assert len(store.fetch_calls(first.run_id)) == len(site.requests) > 0
    for domain in DOMAINS:
        (record,) = store.fit_history(domain)
        assert record.status == "ok" and record.served_models == ("gpt-6-luna-2026-10-01",) * 3
        assert timedelta(days=75) <= record.expires_at - record.researched_at <= timedelta(days=105)
        (snap,) = store.snapshots(domain)
        assert snap.content_hash == record.content_hash and snap.model_input

    fetched = len(site.requests)
    second = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(*DOMAINS))
    assert [o.status for o in second.outcomes] == [Status.CACHED] * 3
    assert [o.results for o in second.outcomes] == [o.results for o in first.outcomes]
    assert ai.llm_calls == 9 and len(site.requests) == fetched
    assert domain_calls(store, second.run_id) == []  # only the preflight probe


def test_an_expired_result_of_an_unchanged_website_is_reused() -> None:
    store, site, ai, clock = migrated_store(), web(DOMAINS[0]), FakeOpenAI(), Clock()
    make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    clock.advance(200)
    again = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    (outcome,) = again.outcomes
    assert outcome.status is Status.REUSED and ai.llm_calls == 3
    old, new = store.fit_history(DOMAINS[0])
    assert new.reused_from == old.id and new.results == old.results
    assert new.researched_at == clock.now and new.run_id == again.run_id


def test_a_changed_website_is_asked_again() -> None:
    store, ai, clock = migrated_store(), FakeOpenAI(), Clock()
    make_run(store, web(DOMAINS[0]).fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    clock.advance(200)
    changed = web()
    changed.routes |= site_routes(DOMAINS[0], name="Alpha Wigs, new look")
    again = make_run(store, changed.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    assert again.outcomes[0].status is Status.OK and ai.llm_calls == 6


def test_a_home_page_redirect_to_another_domain_is_followed() -> None:
    store, ai, clock = migrated_store(), FakeOpenAI(), Clock()
    site = web(DOMAINS[1])
    site.routes[f"https://{DOMAINS[0]}/"] = redirect(f"https://{DOMAINS[1]}/")
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    assert summary.outcomes[0].status is Status.OK
    assert store.snapshots(DOMAINS[0])[0].redirected_to == DOMAINS[1]


def test_a_failed_website_is_cached_for_a_week_unless_retried() -> None:
    store, site, ai, clock = migrated_store(), web(), FakeOpenAI(), Clock()
    first = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    (outcome,) = first.outcomes
    assert (outcome.status, outcome.problem) == (Status.FAILED, "http_404")
    (record,) = store.fit_history(DOMAINS[0])
    assert (record.status, record.problem, record.expires_at - record.researched_at) == (
        "failed",
        "http_404",
        timedelta(days=7),
    )
    assert store.snapshots(DOMAINS[0])[0].problem == "http_404"
    clock.advance(6)
    skipped = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    assert skipped.outcomes[0].status is Status.SKIPPED_RECENT_FAILURE
    retried = make_run(store, site.fetcher(), PRICING, clock, ai.provider(), retry_failed=True).run(
        leads(DOMAINS[0])
    )
    assert retried.outcomes[0].status is Status.FAILED and ai.llm_calls == 0


def test_no_usable_answer_is_a_cached_llm_failure() -> None:
    refusal = httpx2.Response(200, json=reply(refusal=True, usage=usage_json()))
    store, site, clock = migrated_store(), web(DOMAINS[0]), Clock()
    ai = FakeOpenAI(script=[refusal] * 3)
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    (outcome,) = summary.outcomes
    assert (outcome.status, outcome.problem, len(outcome.runs)) == (Status.FAILED, "llm_error", 3)
    (record,) = store.fit_history(DOMAINS[0])
    assert record.problem == "llm_error" and record.answers is not None
    calls = domain_calls(store, summary.run_id)
    assert {c.error_kind for c in calls} == {"no_answer"} and calls[0].fit_cache_id == record.id
    assert calls[0].cost_usd > 0


def test_transient_errors_are_not_cached_and_five_in_a_row_stop_the_run() -> None:
    domains = [f"site-{n}.example" for n in range(MAX_API_ERROR_STREAK + 2)]
    store, site, clock = migrated_store(), web(*domains), Clock()
    failures: list[httpx2.Response | Exception] = [httpx2.Response(500, json={})]
    ai = FakeOpenAI(scripts={d: failures * 3 for d in domains})
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(*domains))
    assert [o.status for o in summary.outcomes] == [Status.LLM_API_ERROR] * MAX_API_ERROR_STREAK
    assert summary.status == "failed" and "5 domains in a row" in (summary.note or "")
    not_started = research_order(domains)[MAX_API_ERROR_STREAK:]
    assert summary.pending == tuple(d for d in domains if d in not_started)
    assert {o.domain for o in summary.outcomes}.isdisjoint(summary.pending)
    assert all(store.fit_history(d) == () for d in domains)
    calls = domain_calls(store, summary.run_id)
    assert len(calls) == 15 and {(c.error_kind, c.fit_cache_id) for c in calls} == {
        ("transient", None)
    }


def test_one_good_domain_resets_the_error_streak() -> None:
    almost = MAX_API_ERROR_STREAK - 1
    domains = [f"site-{n}.example" for n in range(2 * almost + 1)]
    errors: list[httpx2.Response | Exception] = [httpx2.Response(500, json={}) for _ in range(3)]
    good: list[httpx2.Response | Exception] = [
        httpx2.Response(200, json=reply(usage=usage_json())) for _ in range(3)
    ]
    order = research_order(domains)  # errors, then one good domain, then errors again
    ai = FakeOpenAI(scripts={d: list(good if n == almost else errors) for n, d in enumerate(order)})
    store, site, clock = migrated_store(), web(*domains), Clock()
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(*domains))
    assert summary.status == "succeeded" and len(summary.outcomes) == len(domains)
    assert [o.status for o in summary.outcomes].count(Status.LLM_API_ERROR) == 2 * almost


def test_the_budget_stops_the_run_cleanly_before_any_llm_call() -> None:
    store, site, ai, clock = migrated_store(), web(*DOMAINS), FakeOpenAI(), Clock()
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider(), budget_usd=0.001).run(
        leads(*DOMAINS)
    )
    assert summary.status == "stopped" and "budget 0.00 USD reached" in (summary.note or "")
    assert summary.outcomes == [] and summary.pending == DOMAINS
    assert ai.llm_calls == 0 and store.fit_history(DOMAINS[0]) == ()
    assert store.get_run(summary.run_id).status == "stopped"


def test_a_failed_preflight_researches_nothing() -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(401, json={"error": {"message": "x", "code": "invalid_api_key"}})

    from llm_support import client
    from openleadscore.enrich.fit.llm.openai_provider import OpenAIProvider

    store, site, clock = migrated_store(), web(*DOMAINS), Clock()
    summary = make_run(store, site.fetcher(), PRICING, clock, OpenAIProvider(client(refuse))).run(
        leads(*DOMAINS)
    )
    assert summary.status == "failed" and (summary.note or "").startswith("preflight: auth_failed")
    assert summary.outcomes == [] and site.requests == []


def test_a_stop_error_during_the_calls_stops_the_run() -> None:
    no_credit = httpx2.Response(
        429, json={"error": {"message": "x", "code": "insufficient_quota", "type": "x"}}
    )
    store, site, clock = migrated_store(), web(*DOMAINS), Clock()
    ai = FakeOpenAI(scripts={d: [no_credit] for d in DOMAINS})
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(*DOMAINS))
    assert summary.status == "failed" and "quota_exhausted" in (summary.note or "")
    assert summary.pending == DOMAINS and store.fit_history(DOMAINS[0]) == ()


def test_a_dry_run_fetches_and_estimates_without_llm_calls_or_fit_results() -> None:
    store, ai, clock = migrated_store(), FakeOpenAI(), Clock()
    site = web(*DOMAINS[:2])
    summary = make_run(store, site.fetcher(), PRICING, clock).run(leads(*DOMAINS))
    statuses = [(o.status, o.problem) for o in summary.outcomes]
    assert statuses == [(Status.ESTIMATED, None)] * 2 + [(Status.FAILED, "http_404")]
    assert summary.dry_run and summary.check is None and summary.estimate_usd > 0
    assert all(store.fit_history(d) == () for d in DOMAINS)
    assert all(len(store.snapshots(d)) == 1 for d in DOMAINS)
    assert ai.requests == [] and store.get_run(summary.run_id).mode == "dry_run"


def test_a_dry_run_reports_a_reusable_result_without_copying_it() -> None:
    store, site, ai, clock = migrated_store(), web(DOMAINS[0]), FakeOpenAI(), Clock()
    make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    clock.advance(200)
    dry = make_run(store, site.fetcher(), PRICING, clock).run(leads(DOMAINS[0]))
    assert dry.outcomes[0].status is Status.REUSED and len(store.fit_history(DOMAINS[0])) == 1


def test_regions_come_from_the_country_unless_one_is_given() -> None:
    store, site, clock = migrated_store(), web(*DOMAINS), Clock()
    items = [DomainInput(DOMAINS[0], "Germany"), DomainInput(DOMAINS[1], None)]
    auto = make_run(store, site.fetcher(), PRICING, clock).run(items)
    assert [(o.region, o.status) for o in auto.outcomes] == [
        ("EU", Status.ESTIMATED),
        (None, Status.NO_REGION),
    ]
    given = make_run(store, site.fetcher(), PRICING, clock, region="US").run(items)
    assert [o.region for o in given.outcomes] == ["US", "US"]


def test_a_snapshot_is_enough_to_re_run_the_checks_and_the_vote() -> None:
    store, site, ai, clock = migrated_store(), web(DOMAINS[0]), FakeOpenAI(), Clock()
    make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(DOMAINS[0]))
    (record,) = store.fit_history(DOMAINS[0])
    (snap,) = store.snapshots(DOMAINS[0])
    page = Page.model_validate(snap.page)
    checker = FitChecker(wig(), snap.region)
    answers = cast(dict[str, list[dict[str, object]]], record.answers)
    verified = [
        checker.verify(LlmAnswer.model_validate(run["answer"]), page) for run in answers["runs"]
    ]
    consensus = combine(verified, checker)
    assert consensus is not None and consensus.fit_results() == record.results
    assert all(r.status is FitStatus.OK for r in record.results)


def test_an_unexpected_error_in_one_domain_is_reported_and_the_run_goes_on() -> None:
    class Broken:
        def __init__(self) -> None:
            self.calls: list[object] = []
            self.good = web(DOMAINS[1]).fetcher()

        def spawn(self) -> object:
            return self

        def homepage(self, domain: str) -> object:
            if domain == DOMAINS[0]:
                raise RuntimeError("disk full")
            return self.good.homepage(domain)

        def fetch(self, url: str, domain: str) -> object:
            return self.good.fetch(url, domain)

    store, clock = migrated_store(), Clock()
    run = make_run(store, Broken(), PRICING, clock)  # type: ignore[arg-type]
    summary = run.run(leads(*DOMAINS[:2]))
    assert [(o.status, o.problem) for o in summary.outcomes] == [
        (Status.ERROR, "RuntimeError: disk full"),
        (Status.ESTIMATED, None),
    ]
    assert summary.status == "succeeded" and store.get_run(run.run_id).status == "succeeded"
    assert store.snapshots(DOMAINS[0]) == ()


def test_an_unexpected_error_outside_a_domain_marks_the_run_failed() -> None:
    class BrokenStore(SqliteStore):
        def fit_history(self, domain: str) -> tuple[FitRecord, ...]:
            raise RuntimeError("disk full")

    store, clock = BrokenStore(":memory:"), Clock()
    store.migrate()
    run = make_run(store, web().fetcher(), PRICING, clock)
    with pytest.raises(RuntimeError):
        run.run(leads(DOMAINS[0]))
    stored = store.get_run(run.run_id)
    assert (stored.status, stored.note) == ("failed", "RuntimeError: disk full")


def test_the_schema_must_be_current() -> None:
    store, clock = SqliteStore(":memory:"), Clock()
    with pytest.raises(SchemaNotCurrentError):
        make_run(store, web().fetcher(), PRICING, clock).run(leads(DOMAINS[0]))


def test_a_run_needs_an_llm_section_and_a_budget_with_a_provider() -> None:
    from openleadscore.scoring import Ruleset

    data = wig_data()
    del data["llm"]
    store = migrated_store()
    with pytest.raises(ValueError, match="no llm section"):
        ResearchRun(
            Ruleset.model_validate(data), WIG_PATH.parent, store, web().fetcher(), SETTINGS,
            PRICING,
        )  # fmt: skip
    with pytest.raises(ValueError, match="both a provider and a budget"):
        ResearchRun(
            wig(), WIG_PATH.parent, store, web().fetcher(), SETTINGS, PRICING,
            provider=FakeOpenAI().provider(),
        )  # fmt: skip
