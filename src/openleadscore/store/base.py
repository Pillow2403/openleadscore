"""The `Store` contract (ARCHITECTURE section 6). Implementations must pass the same tests and be
safe to call from the workers of a parallel research run."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from openleadscore.store.records import (
    DiscoveredRecord,
    DiscoveryQueryRecord,
    FetchCallRecord,
    FitRecord,
    LlmCallRecord,
    RunRecord,
    RunStatus,
    SnapshotRecord,
)


class Store(Protocol):
    def require_current(self) -> None:
        """Raise `SchemaNotCurrentError` while a migration is pending."""
        ...

    def start_run(self, run: RunRecord) -> None: ...

    def finish_run(
        self,
        run_id: str,
        status: RunStatus,
        finished_at: datetime,
        *,
        note: str | None,
        counts: Mapping[str, int],
        cost_usd: float,
    ) -> None: ...

    def abandon_stale_runs(self, started_before: datetime, finished_at: datetime) -> int:
        """Mark runs still `running` that started before `started_before` as failed, note
        "abandoned", with `cost_usd` the sum of their logged LLM calls and `counts` their fit
        records by kind (`ok`, `reused`, `failed`). Returns how many."""
        ...

    def get_run(self, run_id: str) -> RunRecord: ...

    def fit_history(self, domain: str) -> tuple[FitRecord, ...]:
        """Every fit record of `domain`, oldest first."""
        ...

    def add_fit(self, record: FitRecord) -> FitRecord:
        """Store a new record; returns it with its `id`."""
        ...

    def copy_fit(
        self, source: FitRecord, run_id: str | None, researched_at: datetime, expires_at: datetime
    ) -> FitRecord:
        """Store a copy of `source` with new times, marked `reused_from` the source."""
        ...

    def add_llm_calls(self, calls: Sequence[LlmCallRecord]) -> None: ...

    def link_llm_calls(self, run_id: str, domain: str, fit_cache_id: int) -> None:
        """Point the logged calls of `domain` in `run_id` that have no fit record yet to
        `fit_cache_id` (calls are logged as they happen, before the result is stored)."""
        ...

    def run_llm_cost(self, run_id: str) -> float:
        """Sum of `cost_usd` of every logged LLM call of `run_id`, preflight included."""
        ...

    def fit_llm_cost(self, fit_cache_ids: Sequence[int]) -> float:
        """Sum of `cost_usd` of the LLM calls that produced these fit records."""
        ...

    def llm_calls(self, run_id: str) -> tuple[LlmCallRecord, ...]: ...

    def add_fetch_calls(self, calls: Sequence[FetchCallRecord]) -> None: ...

    def fetch_calls(self, run_id: str) -> tuple[FetchCallRecord, ...]: ...

    def add_snapshot(self, snapshot: SnapshotRecord) -> SnapshotRecord: ...

    def snapshots(self, domain: str) -> tuple[SnapshotRecord, ...]:
        """Every snapshot of `domain`, oldest first."""
        ...

    def add_discovery_query(self, record: DiscoveryQueryRecord) -> None: ...

    def discovery_query_count(self, endpoint: str, since: datetime) -> int:
        """Queries sent to `endpoint` at or after `since`, answered or not."""
        ...

    def cached_discovery(self, query_hash: str, since: datetime) -> str | None:
        """The newest answer to the query with this hash received at or after `since`."""
        ...

    def add_discovered(self, records: Sequence[DiscoveredRecord]) -> None: ...

    def discovered(self, run_id: str) -> tuple[DiscoveredRecord, ...]:
        """The places of a discovery run, in the order they were stored."""
        ...

    def discovered_places(self, domain: str) -> tuple[DiscoveredRecord, ...]:
        """The places with this domain in the newest discovery run that found it."""
        ...
