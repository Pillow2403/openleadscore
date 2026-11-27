"""Parallel research (BL-041): eight workers give the same outcome per domain as one, the budget
is never overspent, each host gets at most one request per second, and the original system's stops,
time limit, resume, limit, interrupt and abandoned runs."""

import itertools
import json
import threading
from collections import Counter
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import httpx
import httpx2
import pytest

from fetch_support import FakeWeb, redirect
from llm_support import PRICING, client, usage_json
from openleadscore.enrich.fit.fetch.http import Fetcher
from openleadscore.enrich.fit.llm.budget import Budget
from openleadscore.enrich.fit.llm.openai_provider import OpenAIProvider
from openleadscore.enrich.fit.research.convert import PREFLIGHT_DOMAIN
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.enrich.fit.research.report import summary_text
from openleadscore.enrich.fit.research.run import (
    MAX_API_ERROR_STREAK,
    ResearchRun,
    Status,
)
from openleadscore.store.records import RunRecord
from openleadscore.store.sqlite import SqliteStore
from parallel_support import KINDS, build_world, differences, prepared_store, research
from research_support import (
    SETTINGS,
    Clock,
    FakeOpenAI,
    make_run,
    migrated_store,
    research_order,
    site_routes,
    web,
)
from support import WIG_PATH, wig

US = "United States"


def leads(domains: list[str] | tuple[str, ...]) -> list[DomainInput]:
    return [DomainInput(d, US) for d in domains]


@pytest.mark.parametrize("seed", [20261122, 7])
def test_eight_workers_give_the_same_outcomes_as_one(seed: int, tmp_path: Path) -> None:
    world = build_world(seed)
    db = tmp_path / "prepared.sqlite"
    prepared_store(world, db)
    one = research(world, db, workers=1)
    many = research(world, db, workers=8)
    assert differences(one, many) == []
    statuses = Counter(o.status for o in one.outcomes)
    assert len(one.outcomes) == 300 and one.status == "succeeded"
    assert statuses[Status.LLM_API_ERROR] == 4 and statuses[Status.REUSED] > 0
    assert statuses[Status.CACHED] > 0 and statuses[Status.SKIPPED_RECENT_FAILURE] > 0
    assert statuses[Status.NO_COMPANY_WEBSITE] > 0
    problems = {o.problem for o in one.outcomes}
    assert {"timeout", "dns", "blocked", "near_empty", "llm_error", "competitor"} <= problems
    assert {"redirect_to_competitor_site", "redirect_to_platform"} <= problems
    assert set(world.kinds.values()) == {*KINDS, "llm_api_error"}


class RecordingBudget(Budget):
    """Records, under the budget's lock, the state behind every reservation decision."""

    def __init__(self, limit_usd: float) -> None:
        super().__init__(limit_usd)
        self.decisions: list[tuple[float, float, float, bool]] = []
        self.peak = 0.0

    def _over(self, expected_usd: float) -> None:
        state = (self.spent_usd, self.reserved_usd, expected_usd)
        try:
            super()._over(expected_usd)
        except BaseException:
            self.decisions.append((*state, False))
            raise
        self.decisions.append((*state, True))
        self.peak = max(self.peak, self.spent_usd + self.reserved_usd + expected_usd)


def test_eight_workers_never_spend_past_the_budget() -> None:
    domains = [f"shop-{n:02d}.example" for n in range(60)]
    store, site, clock = migrated_store(), web(*domains), Clock()
    ai = FakeOpenAI(usage=usage_json(300, 100, 0, 20))
    budget = RecordingBudget(0.02)
    run = ResearchRun(
        wig(),
        WIG_PATH.parent,
        store,
        site.fetcher(),
        SETTINGS,
        PRICING,
        provider=ai.provider(),
        budget=budget,
        now=clock,
        sleep=lambda seconds: None,
        workers=8,
    )
    summary = run.run(leads(domains))
    ok = [o for o in summary.outcomes if o.status is Status.OK]
    refused = [d for (*_, allowed) in budget.decisions if not allowed for d in [None]]
    assert summary.status == "stopped" and "budget 0.02 USD reached" in (summary.note or "")
    assert 0 < len(ok) < len(domains) and len(ok) + len(summary.pending) == len(domains)
    assert summary.spent_usd <= budget.limit_usd and budget.peak <= budget.limit_usd
    assert sum(c.cost_usd for c in store.llm_calls(run.run_id)) <= budget.limit_usd
    for spent, reserved, expected, allowed in budget.decisions:
        assert allowed == (spent + reserved + expected <= budget.limit_usd)
    assert 1 <= len(refused) <= 8 and len(budget.decisions) == len(ok) + len(refused)
    assert ai.llm_calls == 3 * len(ok)
    assert all(store.fit_history(d) == () for d in summary.pending)


class ThreadClock:
    """Virtual seconds kept per thread: a thread's time moves only when it sleeps. Requests are
    sent the moment their slot comes, so the times seen by the fake web are exactly the slots the
    limiter handed out, whichever thread asked."""

    def __init__(self) -> None:
        self.local = threading.local()

    def __call__(self) -> float:
        now: float = getattr(self.local, "now", 1000.0)
        return now

    def sleep(self, seconds: float) -> None:
        self.local.now = self() + seconds


def test_no_host_gets_more_than_one_request_per_second_across_workers() -> None:
    domains = [f"shop-{n:02d}.example" for n in range(40)]
    routes: dict[str, object] = {}
    for domain in domains:
        routes[f"https://{domain}/"] = redirect(f"https://hub.example/{domain}/")
        routes |= {
            url.replace(f"https://{domain}", f"https://hub.example/{domain}"): response
            for url, response in site_routes(domain).items()
        }
    clock, seen, lock = ThreadClock(), [], threading.Lock()
    site = FakeWeb(routes)  # type: ignore[arg-type]

    def handle(request: httpx.Request) -> httpx.Response:
        with lock:
            seen.append((request.url.host, clock(), str(request.url)))
        return site.handle(request)

    fetcher = Fetcher(
        httpx.MockTransport(handle), resolver=site.resolve, sleep=clock.sleep, clock=clock
    )
    store = migrated_store()
    summary = make_run(store, fetcher, PRICING, Clock(), workers=8).run(leads(domains))
    assert len(summary.outcomes) == len(domains)
    by_host: dict[str, list[float]] = {}
    for host, at, _ in seen:
        by_host.setdefault(host, []).append(at)
    for times in by_host.values():
        times.sort()
        assert all(b - a >= 1.0 for a, b in itertools.pairwise(times))
    assert len(by_host["hub.example"]) > len(domains)
    assert [url for *_, url in seen].count("https://hub.example/robots.txt") == 1


def test_the_error_streak_counts_domains_in_the_order_they_finish() -> None:
    domains = [f"shop-{n:02d}.example" for n in range(30)]
    store, site, clock = migrated_store(), web(*domains), Clock()
    ai = FakeOpenAI(scripts={d: [httpx2.Response(500, json={})] * 3 for d in domains})
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider(), workers=8).run(
        leads(domains)
    )
    # Eight domains start at once and each finished one frees a worker for the next, until the
    # fifth failure in a row: at most 8 + 4 domains started; those running then finish.
    started = len(summary.outcomes)
    assert MAX_API_ERROR_STREAK == 5 and 8 <= started <= 12
    assert [o.status for o in summary.outcomes] == [Status.LLM_API_ERROR] * started
    assert summary.status == "failed" and "5 domains in a row" in (summary.note or "")
    assert len(summary.pending) == len(domains) - started
    assert sorted(o.domain for o in summary.outcomes) == sorted(research_order(domains)[:started])


def ticking(step: float, start: float = 0.0) -> Iterator[float]:
    now = start
    while True:
        yield now
        now += step


def test_the_time_limit_stops_new_domains_and_a_new_run_resumes() -> None:
    store, site, ai, clock = migrated_store(), web(*_FIVE), FakeOpenAI(), Clock()
    ticks = ticking(25.0)
    first = make_run(
        store,
        site.fetcher(),
        PRICING,
        clock,
        ai.provider(),
        time_limit_minutes=1,
        monotonic=lambda: next(ticks),
    ).run(leads(_FIVE))
    # The deadline is read at 0 s and is 60 s; starts are checked at 25 s and 50 s, then 75 s.
    order = research_order(_FIVE)
    assert [o.domain for o in first.outcomes] == [d for d in _FIVE if d in order[:2]]
    assert (
        first.status == "stopped" and first.note == "time limit reached (1 min); run again to go on"
    )
    assert set(first.pending) == set(order[2:])
    assert store.get_run(first.run_id).status == "stopped"
    second = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(_FIVE))
    statuses = {o.domain: o.status for o in second.outcomes}
    assert statuses == {d: Status.CACHED if d in order[:2] else Status.OK for d in _FIVE}
    assert ai.llm_calls == 3 * len(_FIVE) and second.status == "succeeded"


_FIVE = tuple(f"shop-{n}.example" for n in range(5))


def test_a_limit_researches_a_fixed_sample_and_leaves_the_rest() -> None:
    store, site, ai, clock = migrated_store(), web(*_FIVE), FakeOpenAI(), Clock()
    order = research_order(_FIVE)
    done: list[str] = []
    for _ in range(3):
        summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider(), limit=2).run(
            leads(_FIVE)
        )
        fresh = [o.domain for o in summary.outcomes if o.status is Status.OK]
        assert sorted(fresh) == sorted(order[len(done) : len(done) + 2])
        done += fresh
        assert set(summary.pending) == set(order[len(done) :])
    assert sorted(done) == sorted(_FIVE) and ai.llm_calls == 15
    params = store.get_run(summary.run_id).params
    assert (params["workers"], params["limit"], params["time_limit_minutes"]) == (1, 2, 300.0)


def test_ctrl_c_lets_running_domains_finish_and_records_a_failed_run() -> None:
    store, site, ai, clock = migrated_store(), web(*_FIVE), FakeOpenAI(), Clock()
    calls = iter([0.0, 1.0])

    def monotonic() -> float:
        # Read for the deadline, then before each start: the third reading is the interrupt.
        try:
            return next(calls)
        except StopIteration:
            raise KeyboardInterrupt from None

    run = make_run(
        store, site.fetcher(), PRICING, clock, ai.provider(), workers=2, monotonic=monotonic
    )
    with pytest.raises(KeyboardInterrupt):
        run.run(leads(_FIVE))
    first = research_order(_FIVE)[0]
    stored = store.get_run(run.run_id)
    assert (stored.status, stored.note, stored.counts) == ("failed", "KeyboardInterrupt", {"ok": 1})
    assert [r.status for r in store.fit_history(first)] == ["ok"]
    assert all(store.fit_history(d) == () for d in _FIVE if d != first)
    again = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads(_FIVE))
    assert [o.status for o in again.outcomes if o.domain == first] == [Status.CACHED]


def test_runs_running_for_over_six_hours_are_marked_abandoned() -> None:
    store, site, clock = migrated_store(), web(*_FIVE), Clock()
    started = clock() - timedelta(hours=7)
    store.start_run(RunRecord("crashed", "research", "live", "v", started))
    store.start_run(RunRecord("busy", "research", "live", "v", clock() - timedelta(hours=5)))
    summary = make_run(store, site.fetcher(), PRICING, clock).run(leads(_FIVE[:1]))
    assert summary.abandoned == 1
    assert (store.get_run("crashed").status, store.get_run("crashed").note) == (
        "failed",
        "abandoned",
    )
    assert store.get_run("busy").status == "running"
    text = summary_text(summary, [], None)
    assert "Earlier runs marked abandoned (still running after 6 hours): 1" in text.splitlines()


def test_bad_parallel_settings_are_refused() -> None:
    store, clock = migrated_store(), Clock()
    for name in ("workers", "time_limit_minutes", "limit"):
        with pytest.raises(ValueError, match="at least 1"):
            make_run(store, web().fetcher(), PRICING, clock, None, 1.0, **{name: 0})


class _Killed(BaseException):
    """The process dying: not an `Exception`, so no handler of the run takes it."""


class _DyingStore(SqliteStore):
    """After `dead` is set, nothing more reaches the database, as when the process is killed."""

    dead = False

    def _transaction(self):  # type: ignore[no-untyped-def]
        if self.dead:
            raise _Killed
        return super()._transaction()


def test_a_run_killed_in_the_middle_of_a_domain_keeps_its_finished_calls() -> None:
    store, site, clock = _DyingStore(":memory:"), web(*_FIVE), Clock()
    store.migrate()
    ai = FakeOpenAI()
    dying = research_order(_FIVE)[2]
    calls_of_dying = 0

    def handle(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls_of_dying
        if json.loads(request.content)["input"].startswith(f"Domain being researched: {dying}\n"):
            calls_of_dying += 1
            if calls_of_dying == 2:  # killed while the second call of the domain is sent
                store.dead = True
                raise _Killed
        return ai.handle(request)

    killed = make_run(
        store, site.fetcher(), PRICING, clock, OpenAIProvider(client(handle)), workers=1
    )
    with pytest.raises(_Killed):
        killed.run(leads(_FIVE))
    store.dead = False
    assert store.get_run(killed.run_id).status == "running"  # the end was never recorded
    logged = store.llm_calls(killed.run_id)
    assert [c.domain for c in logged if c.domain in (PREFLIGHT_DOMAIN, dying)] == [
        PREFLIGHT_DOMAIN,
        dying,
    ]
    (first_call,) = [c for c in logged if c.domain == dying]
    assert (first_call.call_no, first_call.fit_cache_id, first_call.error) == (1, None, None)
    assert first_call.cost_usd > 0
    assert len(logged) == 1 + 3 * 2 + 1  # preflight, two finished domains, one call

    clock.now += timedelta(hours=7)
    later = make_run(store, site.fetcher(), PRICING, clock, FakeOpenAI().provider())
    assert later.run(leads(_FIVE)).abandoned == 1
    abandoned = store.get_run(killed.run_id)
    assert (abandoned.status, abandoned.note, abandoned.counts) == (
        "failed",
        "abandoned",
        {"ok": 2},
    )
    assert abandoned.cost_usd == pytest.approx(sum(c.cost_usd for c in logged))
