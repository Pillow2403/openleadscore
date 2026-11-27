"""What the store keeps. Times are timezone-aware UTC datetimes; JSON values are plain data."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import JsonValue

from openleadscore.core.models import FitResult

RunMode = Literal["dry_run", "live"]
RunStatus = Literal["running", "succeeded", "stopped", "failed"]
FitStatus = Literal["ok", "failed"]
LlmErrorKind = Literal["transient", "response", "no_answer"]


@dataclass(frozen=True, slots=True)
class RunRecord:
    """One run of a command. `counts` holds outcome counts, `params` the run's settings."""

    run_id: str
    command: str
    mode: RunMode
    ruleset_version: str
    started_at: datetime
    params: Mapping[str, JsonValue] = field(default_factory=dict)
    status: RunStatus = "running"
    finished_at: datetime | None = None
    note: str | None = None
    counts: Mapping[str, int] = field(default_factory=dict)
    cost_usd: float = 0.0


@dataclass(frozen=True, slots=True)
class FitRecord:
    """One fit research of a domain: the results, or why it failed. `answers` holds every run's
    parsed answer, errors and rejections (never raw website content). `id` is set once stored."""

    domain: str
    region: str
    fit_version: str
    content_hash: str | None
    status: FitStatus
    model: str
    researched_at: datetime
    expires_at: datetime
    results: tuple[FitResult, ...] = ()
    answers: JsonValue = None
    problem: str | None = None
    detail: str | None = None
    served_models: tuple[str, ...] = ()
    run_id: str | None = None
    reused_from: int | None = None
    id: int | None = None


@dataclass(frozen=True, slots=True)
class LlmCallRecord:
    """One planned LLM call after its retries."""

    run_id: str | None
    fit_cache_id: int | None
    domain: str
    call_no: int
    model: str
    served_model: str | None
    service_tier: str | None
    attempts: int
    input_tokens: int
    cached_tokens: int
    cache_write_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost_usd: float
    uncertain_cost_usd: float
    duration_ms: int
    error_kind: LlmErrorKind | None
    error: str | None
    called_at: datetime


@dataclass(frozen=True, slots=True)
class FetchCallRecord:
    """One HTTP request of a website fetch."""

    run_id: str | None
    domain: str
    url: str
    status: int | None
    duration_ms: int
    error: str | None


@dataclass(frozen=True, slots=True)
class SnapshotRecord:
    """What was downloaded for a domain and what the model was (or would be) sent: page texts,
    extraction methods, mentions, association signals and the quote-check page (BL-036)."""

    run_id: str | None
    domain: str
    region: str
    fetched_at: datetime
    problem: str | None = None
    content_hash: str | None = None
    model_input: str | None = None
    texts: tuple[tuple[str, str], ...] = ()
    methods: tuple[str, ...] = ()
    mentions: JsonValue = field(default_factory=list)
    associations: JsonValue = field(default_factory=list)
    page: JsonValue = None
    redirected_to: str | None = None
    contacts: JsonValue = None
    """Shop links, emails and phones of the pages, for readiness (ADR-0016)."""
    id: int | None = None


DiscoveryQueryStatus = Literal["ok", "failed"]


@dataclass(frozen=True, slots=True)
class DiscoveryQueryRecord:
    """One query sent to a discovery endpoint; `response` is the answer of an `ok` query."""

    run_id: str | None
    provider: str
    endpoint: str
    area: str
    type: str
    query_hash: str
    query: str
    status: DiscoveryQueryStatus
    license: str
    queried_at: datetime
    error: str | None = None
    response: str | None = None


@dataclass(frozen=True, slots=True)
class DiscoveredRecord:
    """One place found by a discovery run, with the domain it gives or why it gives none."""

    run_id: str | None
    provider: str
    element_type: str
    element_id: int
    domain: str | None
    skip_reason: str | None
    is_key: bool
    location_count: int
    license: str
    discovered_at: datetime
    name: str | None = None
    website: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    country: str | None = None
    state: str | None = None
    types: tuple[str, ...] = ()
    matched_tags: Mapping[str, str] = field(default_factory=dict)
