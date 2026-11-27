"""One research run over a list of domains (ARCHITECTURE section 8), as in the original.

Order: runs left `running` for over `STALE_RUN_HOURS` are marked abandoned; preflight (schema
current, then a tiny call that checks the key and model); the plan: each domain's exclusions (an
excluded domain is not fetched, asked or stored, R-09), whether it is a shop's own website (a
platform or personal email domain is not, and is not fetched either, R-10), region and cache check
(a usable or recently failed result means the domain is done, so a stopped run resumes where it
stopped), the other domains in a fixed shuffled order, at most `limit` of them. Then up to
`workers` domains at once, each: fetch (logged, snapshot stored; a redirect to an excluded domain
or a platform is not followed), reuse when the website did not change, N calls within the shared
budget (each call logged as soon as it is done), checks, vote, cache write.

Stops, as in the original: no new domain starts after the time limit, after a `StopRunError` (no
access, no credit, budget reached) or after `MAX_API_ERROR_STREAK` researched domains in a row (in
the order they finish) whose calls all failed with a transient error; domains already started
finish. Transient-only results are never cached. An unexpected error in one domain is reported and
the run goes on; the domain is not cached.

A dry run fetches, stores snapshots and estimates the cost; it makes no LLM call and writes no
fit result.
"""

import random
import time
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from pydantic import JsonValue

from openleadscore.core.errors import StopRunError
from openleadscore.core.models import FitResult
from openleadscore.enrich.fit.fetch.http import Fetcher
from openleadscore.enrich.fit.fetch.problems import BlockKind, block_kind
from openleadscore.enrich.fit.fetch.redirects import redirect_check
from openleadscore.enrich.fit.fetch.site import gather
from openleadscore.enrich.fit.llm.ask import Asked, ask
from openleadscore.enrich.fit.llm.budget import Budget, BudgetReachedError
from openleadscore.enrich.fit.llm.cache import (
    CacheEntry,
    Lookup,
    Outcome,
    before_fetch,
    cache_days,
    reusable,
)
from openleadscore.enrich.fit.llm.calls import LlmRun, PreflightReport, Pricing, preflight
from openleadscore.enrich.fit.llm.cost import estimate_tokens
from openleadscore.enrich.fit.llm.prompt import load_prompt_files
from openleadscore.enrich.fit.llm.provider import LLMProvider, LlmRequest
from openleadscore.enrich.fit.llm.response import response_model
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.llm.version import fit_version
from openleadscore.enrich.fit.page_scan import PageScan, page_scan
from openleadscore.enrich.fit.region import region_for
from openleadscore.enrich.fit.research import convert
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.enrich.fit.research.workers import run_parallel
from openleadscore.enrich.fit.verify import FitChecker
from openleadscore.normalize.domains import not_company_website
from openleadscore.normalize.exclusions import domain_exclusion
from openleadscore.scoring import Ruleset, ruleset_version
from openleadscore.store.base import Store
from openleadscore.store.records import FitRecord, RunRecord, RunStatus

MAX_API_ERROR_STREAK = 5
DEFAULT_WORKERS = 8
DEFAULT_TIME_LIMIT_MINUTES = 300.0
ORDER_SEED = 20261015
"""The original system's fixed shuffle: with a limit, a run researches a random sample."""
STALE_RUN_HOURS = 6
LLM_ERROR = "llm_error"
"""Problem code of a domain where no call gave a usable answer."""


class Status(StrEnum):
    """What happened to one domain in a run."""

    EXCLUDED = "excluded"  # a domain exclusion of the ruleset: not fetched, asked or stored
    NO_COMPANY_WEBSITE = "no_company_website"  # a platform or personal email domain (R-10)
    CACHED = "cached"  # an unexpired result of this fit_version was used
    SKIPPED_RECENT_FAILURE = "skipped_recent_failure"
    REUSED = "reused"  # website unchanged: the previous result was copied, no LLM call
    OK = "ok"
    FAILED = "failed"  # website unusable, or no call gave an answer
    LLM_API_ERROR = "llm_api_error"  # every call failed with a transient error: not cached
    NO_REGION = "no_region"  # the lead's country is in no region of the ruleset
    ESTIMATED = "estimated"  # dry run: fetched and estimated, not asked
    ERROR = "error"  # unexpected error: reported, not cached, the run goes on


@dataclass(frozen=True, slots=True)
class DomainOutcome:
    domain: str
    region: str | None
    status: Status
    problem: str | None = None
    blocked_by: BlockKind | None = None
    results: tuple[FitResult, ...] = ()
    runs: tuple[LlmRun, ...] = ()
    estimate_usd: float = 0.0
    expected_usd: float = 0.0
    unanimous: bool | None = None
    fit_cache_id: int | None = None

    @property
    def cost_usd(self) -> float:
        return sum(run.cost_usd for run in self.runs)


@dataclass
class RunSummary:
    run_id: str
    dry_run: bool
    total: int
    budget_usd: float | None
    outcomes: list[DomainOutcome] = field(default_factory=list)
    spent_usd: float = 0.0
    status: RunStatus = "running"
    note: str | None = None
    pending: tuple[str, ...] = ()
    check: PreflightReport | None = None
    abandoned: int = 0

    @property
    def estimate_usd(self) -> float:
        """Upper bound of a dry run: the figure the budget reserves."""
        return sum(o.estimate_usd for o in self.outcomes)

    @property
    def expected_usd(self) -> float:
        """Likely cost of a dry run's domains, with the prompt cache."""
        return sum(o.expected_usd for o in self.outcomes)

    def counts(self) -> dict[str, int]:
        return dict(Counter(o.status.value for o in self.outcomes))


@dataclass(frozen=True, slots=True)
class _RegionSetup:
    fit_version: str
    scan: PageScan
    checker: FitChecker
    instructions: str


@dataclass(frozen=True, slots=True)
class _Task:
    """A domain to research: its region and its fit history read by the plan."""

    item: DomainInput
    region: str
    history: tuple[FitRecord, ...]


@dataclass
class _Stops:
    """Why the run stops starting new domains; `failed` wins over `stopped`, each keeps its
    first note."""

    streak: int = 0
    failed: str | None = None
    stopped: str | None = None
    pending: list[str] = field(default_factory=list)


def _record_of(
    entry: CacheEntry, entries: Sequence[CacheEntry], history: Sequence[FitRecord]
) -> FitRecord:
    """The record that `entry` (one of `entries`, by identity) was made from."""
    return next(r for e, r in zip(entries, history, strict=True) if e is entry)


class ResearchRun:
    """A research run of one ruleset against one store. `provider` and `budget` are None in a
    dry run; time, randomness and waits are injectable for tests."""

    def __init__(
        self,
        ruleset: Ruleset,
        ruleset_dir: Path,
        store: Store,
        fetcher: Fetcher,
        settings: LlmSettings,
        pricing: Pricing,
        *,
        provider: LLMProvider | None = None,
        budget: Budget | None = None,
        region: str | None = None,
        retry_failed: bool = False,
        workers: int = DEFAULT_WORKERS,
        time_limit_minutes: float = DEFAULT_TIME_LIMIT_MINUTES,
        limit: int | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        rng: random.Random | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        new_id: Callable[[], str] = lambda: str(uuid.uuid4()),
    ) -> None:
        if ruleset.llm is None:
            raise ValueError("the ruleset has no llm section")
        if (provider is None) != (budget is None):
            raise ValueError("a live run needs both a provider and a budget; a dry run neither")
        if workers < 1 or time_limit_minutes <= 0 or (limit is not None and limit < 1):
            raise ValueError("workers and limit must be at least 1, the time limit above 0")
        self.workers, self.time_limit_minutes, self.limit = workers, time_limit_minutes, limit
        self.monotonic = monotonic
        self.ruleset, self.llm, self.store, self.fetcher = ruleset, ruleset.llm, store, fetcher
        self.settings, self.pricing = settings, pricing
        self.provider, self.budget = provider, budget
        self.region, self.retry_failed = region, retry_failed
        self.now, self.rng, self.sleep = now, rng or random.SystemRandom(), sleep
        self.prompt = load_prompt_files(ruleset_dir, ruleset)
        self.model = response_model(ruleset.llm.response, ruleset.fit_fields)
        self.setups = {region: self._setup(region) for region in ruleset.regions}
        self.redirect_problem = redirect_check(ruleset.domain_exclusions)
        self.run_id = new_id()
        self._order: dict[str, int] = {}

    @property
    def dry_run(self) -> bool:
        return self.provider is None

    def _setup(self, region: str) -> _RegionSetup:
        version = fit_version(
            self.ruleset, region, self.prompt, self.settings.runs, self.settings.model
        )
        checker = FitChecker(self.ruleset, region)
        return _RegionSetup(
            version, page_scan(self.ruleset, region), checker, self.prompt.instructions
        )

    def run(self, domains: Sequence[DomainInput]) -> RunSummary:
        """Research `domains`; the summary lists them in the given order. The store's schema
        must be current."""
        self.store.require_current()
        summary = RunSummary(
            self.run_id, self.dry_run, len(domains), self.budget.limit_usd if self.budget else None
        )
        now = self.now()
        stale = now - timedelta(hours=STALE_RUN_HOURS)
        summary.abandoned = self.store.abandon_stale_runs(stale, now)
        self.store.start_run(
            RunRecord(
                run_id=self.run_id,
                command="research",
                mode="dry_run" if self.dry_run else "live",
                ruleset_version=ruleset_version(self.ruleset),
                started_at=self.now(),
                params=self._params(len(domains)),
            )
        )
        self._order = {item.domain: index for index, item in enumerate(domains)}
        try:
            self._run(domains, summary)
        except BaseException as exc:
            note = type(exc).__name__ + (f": {exc}" if str(exc) else "")
            self._finish(summary, "failed", note[:300])
            raise
        return summary

    def _params(self, total: int) -> dict[str, JsonValue]:
        return {
            "domains": total,
            "region": self.region or "auto",
            "retry_failed": self.retry_failed,
            "workers": self.workers,
            "time_limit_minutes": self.time_limit_minutes,
            "limit": self.limit,
            "budget_usd": self.budget.limit_usd if self.budget else None,
            "model": self.settings.model,
            "runs": self.settings.runs,
            "fit_versions": {r: setup.fit_version for r, setup in self.setups.items()},
        }

    def _run(self, domains: Sequence[DomainInput], summary: RunSummary) -> None:
        if self.provider is not None and self.budget is not None:
            started = time.monotonic()  # not the injected clock: a log field only
            try:
                summary.check = preflight(self.provider, self.settings, self.pricing)
            except StopRunError as exc:
                self._finish(summary, "failed", f"preflight: {exc}")
                return
            duration_ms = int((time.monotonic() - started) * 1000)
            self.store.add_llm_calls(
                [
                    convert.preflight_call(
                        summary.check, self.settings.model, self.run_id, duration_ms, self.now()
                    )
                ]
            )
            self.budget.spend(summary.check.cost_usd)
        deadline = self.monotonic() + self.time_limit_minutes * 60
        todo, later = self._plan(domains, summary)
        stops = _Stops(pending=[task.item.domain for task in later])

        def on_done(task: _Task, future: Future[DomainOutcome]) -> bool:
            return self._collect(task, future, summary, stops)

        scheduled = run_parallel(
            todo,
            self._research,
            on_done,
            workers=self.workers,
            deadline=deadline,
            clock=self.monotonic,
        )
        stops.pending += [task.item.domain for task in scheduled.not_started]
        summary.pending = tuple(sorted(stops.pending, key=self._order.__getitem__))
        if scheduled.timed_out:
            stops.stopped = stops.stopped or (
                f"time limit reached ({self.time_limit_minutes:g} min); run again to go on"
            )
        if stops.failed is not None:
            self._finish(summary, "failed", stops.failed)
        elif stops.stopped is not None:
            self._finish(summary, "stopped", stops.stopped)
        else:
            self._finish(summary, "succeeded", None)

    def _plan(
        self, domains: Sequence[DomainInput], summary: RunSummary
    ) -> tuple[list[_Task], list[_Task]]:
        """Settle the domains that need no fetch (excluded, no company website, no region, cached,
        recent failure); return the others in the fixed shuffled order, split at `limit`: (to
        research now, left for later)."""
        tasks: list[_Task] = []
        for item in domains:
            if reason := domain_exclusion(self.ruleset.domain_exclusions, (item.domain,)):
                summary.outcomes.append(
                    DomainOutcome(item.domain, None, Status.EXCLUDED, problem=reason)
                )
                continue
            if not_company_website(item.domain):
                summary.outcomes.append(DomainOutcome(item.domain, None, Status.NO_COMPANY_WEBSITE))
                continue
            region = self.region or region_for(self.ruleset.regions, item.country)
            if region is None:
                summary.outcomes.append(DomainOutcome(item.domain, None, Status.NO_REGION))
                continue
            history = self.store.fit_history(item.domain)
            if (done := self._done(item.domain, region, history)) is not None:
                summary.outcomes.append(done)
                continue
            tasks.append(_Task(item, region, history))
        tasks.sort(key=lambda task: task.item.domain)
        random.Random(ORDER_SEED).shuffle(tasks)  # noqa: S311 - a fixed order, not a secret
        cut = len(tasks) if self.limit is None else self.limit
        return tasks[:cut], tasks[cut:]

    def _done(
        self, domain: str, region: str, history: tuple[FitRecord, ...]
    ) -> DomainOutcome | None:
        """The outcome of a domain whose cache needs no new research, else None."""
        entries = [convert.cache_entry(r) for r in history]
        version = self.setups[region].fit_version
        decision, entry = before_fetch(entries, version, self.now(), self.retry_failed)
        if decision is Lookup.USE_CACHED and entry is not None:
            used = _record_of(entry, entries, history)
            return DomainOutcome(
                domain, region, Status.CACHED, results=used.results, fit_cache_id=used.id
            )
        if decision is Lookup.SKIP_RECENT_FAILURE:
            return DomainOutcome(domain, region, Status.SKIPPED_RECENT_FAILURE)
        return None

    def _collect(
        self, task: _Task, future: Future[DomainOutcome], summary: RunSummary, stops: _Stops
    ) -> bool:
        """Take one finished domain (main thread, in the order domains finish). True: start no
        new domain."""
        domain = task.item.domain
        try:
            outcome = future.result()
        except BudgetReachedError as exc:
            stops.pending.append(domain)
            stops.stopped = stops.stopped or str(exc.detail)
            return True
        except StopRunError as exc:
            stops.pending.append(domain)
            stops.failed = stops.failed or str(exc)
            return True
        except Exception as exc:  # one domain's error does not stop the run, as in the original
            problem = f"{type(exc).__name__}: {exc}"[:300]
            summary.outcomes.append(DomainOutcome(domain, task.region, Status.ERROR, problem))
            return False
        summary.outcomes.append(outcome)
        stops.streak = stops.streak + 1 if outcome.status is Status.LLM_API_ERROR else 0
        if stops.streak >= MAX_API_ERROR_STREAK and stops.failed is None:
            stops.failed = (
                f"LLM API failed for {stops.streak} domains in a row; nothing failed was cached"
            )
        return stops.failed is not None

    def _finish(self, summary: RunSummary, status: RunStatus, note: str | None) -> None:
        summary.outcomes.sort(key=lambda o: self._order[o.domain])
        summary.status, summary.note = status, note
        summary.spent_usd = self.budget.spent_usd if self.budget else 0.0
        self.store.finish_run(
            self.run_id,
            status,
            self.now(),
            note=note,
            counts=summary.counts(),
            cost_usd=self.store.run_llm_cost(self.run_id),
        )

    def _research(self, task: _Task) -> DomainOutcome:
        """Fetch and ask about one domain (a worker thread)."""
        domain, region, history = task.item.domain, task.region, task.history
        setup = self.setups[region]
        entries = [convert.cache_entry(r) for r in history]
        fetcher = self.fetcher.spawn()
        site = gather(fetcher, domain, setup.scan, self.redirect_problem)
        self.store.add_fetch_calls(convert.fetch_calls(fetcher.calls, self.run_id, domain))
        self.store.add_snapshot(convert.snapshot(site, region, self.run_id, self.now()))
        if site.problem is not None or site.content is None:
            code = site.problem.code if site.problem is not None else "no_content"
            detail = site.problem.detail if site.problem is not None else None
            return self._failed(domain, region, setup, None, code, detail)

        content = site.content
        previous = reusable(entries, setup.fit_version, content.content_hash)
        if previous is not None:
            source = _record_of(previous, entries, history)
            if self.dry_run:
                return DomainOutcome(domain, region, Status.REUSED, results=source.results)
            copied = self.store.copy_fit(source, self.run_id, *self._times(Outcome.OK))
            return DomainOutcome(
                domain, region, Status.REUSED, results=copied.results, fit_cache_id=copied.id
            )

        request = LlmRequest(
            model=self.settings.model,
            instructions=setup.instructions,
            user_input=content.model_input,
            response_model=self.model,
            reasoning_effort=self.settings.reasoning_effort,
            max_output_tokens=self.settings.max_output_tokens,
            service_tier=self.settings.service_tier,
        )
        if self.provider is None or self.budget is None:
            tokens = estimate_tokens(request.instructions + request.user_input)
            one = self.pricing.estimate(
                self.settings.model, tokens, self.settings.estimated_output_tokens
            )
            shared = estimate_tokens(request.instructions)
            expected = self.pricing.expected(
                self.settings.model, tokens, shared, self.settings.runs
            )
            return DomainOutcome(
                domain,
                region,
                Status.ESTIMATED,
                estimate_usd=one * self.settings.runs,
                expected_usd=expected,
            )
        asked = ask(
            self.provider,
            request,
            self.llm.response,
            setup.checker,
            content.page,
            self.settings,
            self.pricing,
            self.budget,
            sleep=self.sleep,
            on_run=lambda number, run: self._log_call(domain, number, run),
        )
        if asked.outcome is Outcome.API_ERROR:
            return DomainOutcome(domain, region, Status.LLM_API_ERROR, runs=asked.runs)
        if asked.consensus is None:
            outcome = self._failed(
                domain, region, setup, content.content_hash, LLM_ERROR, None, asked
            )
            if outcome.fit_cache_id is not None:
                self.store.link_llm_calls(self.run_id, domain, outcome.fit_cache_id)
            return outcome
        results = asked.consensus.fit_results()
        researched_at, expires_at = self._times(Outcome.OK)
        stored = self.store.add_fit(
            FitRecord(
                domain=domain,
                region=region,
                fit_version=setup.fit_version,
                content_hash=content.content_hash,
                status="ok",
                model=self.settings.model,
                results=results,
                answers=convert.answers_json(asked),
                served_models=convert.served_models(asked),
                run_id=self.run_id,
                researched_at=researched_at,
                expires_at=expires_at,
            )
        )
        if stored.id is not None:
            self.store.link_llm_calls(self.run_id, domain, stored.id)
        unanimous = all(vote.unanimous for vote in asked.consensus.fields.values())
        return DomainOutcome(
            domain,
            region,
            Status.OK,
            results=results,
            runs=asked.runs,
            unanimous=unanimous,
            fit_cache_id=stored.id,
        )

    def _log_call(self, domain: str, number: int, run: LlmRun) -> None:
        """Log one LLM call as soon as it is done, before the domain's result exists, so a run
        that dies keeps the cost of every finished call; the result's id is added later."""
        self.store.add_llm_calls(
            [convert.llm_call(run, number, self.run_id, None, domain, self.now())]
        )

    def _failed(
        self,
        domain: str,
        region: str,
        setup: _RegionSetup,
        content_hash: str | None,
        problem: str,
        detail: str | None,
        asked: Asked | None = None,
    ) -> DomainOutcome:
        """A failure is cached for a few days (live runs only), whatever its cause, as in the
        original."""
        runs = asked.runs if asked is not None else ()
        blocked_by = block_kind(problem, detail)
        if self.dry_run:
            return DomainOutcome(
                domain, region, Status.FAILED, problem=problem, blocked_by=blocked_by
            )
        researched_at, expires_at = self._times(Outcome.FAILED)
        stored = self.store.add_fit(
            FitRecord(
                domain=domain,
                region=region,
                fit_version=setup.fit_version,
                content_hash=content_hash,
                status="failed",
                model=self.settings.model,
                problem=problem,
                detail=detail,
                answers=convert.answers_json(asked) if asked is not None else None,
                served_models=convert.served_models(asked) if asked is not None else (),
                run_id=self.run_id,
                researched_at=researched_at,
                expires_at=expires_at,
            )
        )
        return DomainOutcome(
            domain,
            region,
            Status.FAILED,
            problem=problem,
            blocked_by=blocked_by,
            runs=runs,
            fit_cache_id=stored.id,
        )

    def _times(self, outcome: Outcome) -> tuple[datetime, datetime]:
        """Research and expiry times of a new ok or failed cache entry (API errors are never
        cached, so `cache_days` gives a number here)."""
        now = self.now()
        return now, now + timedelta(days=cache_days(outcome, self.rng) or 0)
