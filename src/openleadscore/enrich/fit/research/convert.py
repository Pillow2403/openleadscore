"""Fetch, LLM and cache objects to and from store records."""

from dataclasses import asdict
from datetime import datetime

from pydantic import JsonValue

from openleadscore.enrich.fit.fetch.http import Call
from openleadscore.enrich.fit.fetch.site import SiteResult
from openleadscore.enrich.fit.llm.ask import Asked
from openleadscore.enrich.fit.llm.cache import CacheEntry, Status
from openleadscore.enrich.fit.llm.calls import NO_ANSWER, LlmRun, PreflightReport
from openleadscore.enrich.fit.llm.provider import Usage
from openleadscore.store.records import (
    FetchCallRecord,
    FitRecord,
    LlmCallRecord,
    LlmErrorKind,
    SnapshotRecord,
)

PREFLIGHT_DOMAIN = "(preflight)"
"""The `domain` of the preflight probe's call log record: not a domain name, so it never matches
one."""


def cache_entry(record: FitRecord) -> CacheEntry:
    return CacheEntry(
        status=Status(record.status),
        fit_version=record.fit_version,
        content_hash=record.content_hash,
        researched_at=record.researched_at,
        expires_at=record.expires_at,
    )


def snapshot(site: SiteResult, region: str, run_id: str, fetched_at: datetime) -> SnapshotRecord:
    """What was downloaded: everything the checks and the model input need, no raw HTML."""
    problem = site.problem.code if site.problem is not None else None
    content = site.content
    if content is None:
        return SnapshotRecord(run_id, site.domain, region, fetched_at, problem=problem)
    return SnapshotRecord(
        run_id=run_id,
        domain=site.domain,
        region=region,
        fetched_at=fetched_at,
        problem=problem,
        content_hash=content.content_hash,
        model_input=content.model_input,
        texts=content.texts,
        methods=content.methods,
        mentions=[asdict(m) for m in content.mentions],
        associations=[asdict(a) for a in content.associations],
        page=content.page.model_dump(mode="json"),
        redirected_to=content.redirected_to,
        contacts=asdict(site.contacts) if site.contacts is not None else None,
    )


def fetch_calls(calls: list[Call], run_id: str, domain: str) -> list[FetchCallRecord]:
    return [FetchCallRecord(run_id, domain, c.url, c.status, c.duration_ms, c.error) for c in calls]


def error_kind(run: LlmRun) -> LlmErrorKind | None:
    if run.error is None:
        return None
    if run.transient:
        return "transient"
    return "no_answer" if run.error == NO_ANSWER else "response"


def llm_call(
    run: LlmRun,
    number: int,
    run_id: str,
    fit_cache_id: int | None,
    domain: str,
    called_at: datetime,
) -> LlmCallRecord:
    """The log record of planned call `number` (from 1) of `domain`."""
    return LlmCallRecord(
        run_id=run_id,
        fit_cache_id=fit_cache_id,
        domain=domain,
        call_no=number,
        model=run.model,
        served_model=run.response.served_model if run.response is not None else None,
        service_tier=run.service_tier,
        attempts=run.attempts,
        input_tokens=run.usage.input_tokens,
        cached_tokens=run.usage.cached_tokens,
        cache_write_tokens=run.usage.cache_write_tokens,
        output_tokens=run.usage.output_tokens,
        reasoning_tokens=run.usage.reasoning_tokens,
        cost_usd=run.cost_usd,
        uncertain_cost_usd=run.uncertain_cost_usd,
        duration_ms=run.duration_ms,
        error_kind=error_kind(run),
        error=run.error,
        called_at=called_at,
    )


def preflight_call(
    report: PreflightReport, model: str, run_id: str, duration_ms: int, called_at: datetime
) -> LlmCallRecord:
    """The log record of the preflight probe: domain `PREFLIGHT_DOMAIN`, no fit result."""
    usage = report.usage or Usage()
    return LlmCallRecord(
        run_id=run_id,
        fit_cache_id=None,
        domain=PREFLIGHT_DOMAIN,
        call_no=1,
        model=model,
        served_model=report.served_model,
        service_tier=report.service_tier,
        attempts=1,
        input_tokens=usage.input_tokens,
        cached_tokens=usage.cached_tokens,
        cache_write_tokens=usage.cache_write_tokens,
        output_tokens=usage.output_tokens,
        reasoning_tokens=usage.reasoning_tokens,
        cost_usd=report.cost_usd,
        uncertain_cost_usd=0.0,
        duration_ms=duration_ms,
        error_kind=None,
        error=None,
        called_at=called_at,
    )


def answers_json(asked: Asked) -> JsonValue:
    """Every run's parsed answer and extras, its error, and the checks' rejections: enough to
    re-run the checks and the vote on a stored snapshot."""
    rejections: list[JsonValue] = []
    if asked.consensus is not None:
        rejections = [{"run": n, **asdict(r)} for n, r in asked.consensus.rejections]
    return {
        "runs": [
            {"answer": p.answer.model_dump(mode="json"), "extras": p.extras}
            if p is not None
            else None
            for p in asked.answers
        ],
        "errors": [run.error for run in asked.runs],
        "rejections": rejections,
    }


def served_models(asked: Asked) -> tuple[str, ...]:
    return tuple(
        run.response.served_model
        for run in asked.runs
        if run.response is not None and run.response.served_model
    )
