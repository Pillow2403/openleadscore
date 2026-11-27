"""The SQLite store: one local file, created by `ols db migrate` (default `.ols/ols.sqlite`).

One connection, shared by the workers of a parallel research run under a lock: every read and
every write transaction holds it, so statements of different threads never interleave (ADR-0014).
"""

import json
import os
import sqlite3
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import astuple, fields, replace
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Self, cast

from pydantic import TypeAdapter

from openleadscore.core.models import FitResult
from openleadscore.store import migrate
from openleadscore.store.migrate import Migration, MigrationStatus, SchemaNotCurrentError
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

DEFAULT_PATH = Path(".ols") / "ols.sqlite"
PATH_ENV = "OLS_DB_PATH"
_RESULTS = TypeAdapter(tuple[FitResult, ...])
_LLM_COLUMNS = tuple(f.name for f in fields(LlmCallRecord))
_FETCH_COLUMNS = tuple(f.name for f in fields(FetchCallRecord))
_QUERY_COLUMNS = tuple(f.name for f in fields(DiscoveryQueryRecord))
_DISCOVERED_COLUMNS = tuple(f.name for f in fields(DiscoveredRecord))


def db_path(given: Path | None = None, environ: Mapping[str, str] = os.environ) -> Path:
    """The database file: `given`, else the `OLS_DB_PATH` variable, else `.ols/ols.sqlite`."""
    if given is not None:
        return given
    return Path(environ[PATH_ENV]) if environ.get(PATH_ENV) else DEFAULT_PATH


def _time(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


_SQL_BATCH = 500
"""At most this many values in one `IN (...)` list (SQLite allows 999 parameters by default)."""


class SqliteStore:
    """`Store` on one SQLite file. Writes are transactions; foreign keys are enforced. Safe for
    threads: one statement or transaction at a time."""

    def __init__(self, path: Path | str, migrations: tuple[Migration, ...] | None = None) -> None:
        self.path = path
        self.migrations = migrate.available() if migrations is None else migrations
        self._conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._lock = threading.RLock()

    @classmethod
    def open_existing(cls, path: Path, migrations: tuple[Migration, ...] | None = None) -> Self:
        """Open a database that must already exist (a run never creates one)."""
        if not path.exists():
            raise SchemaNotCurrentError("schema_not_current", f"no database at {path}")
        return cls(path, migrations)

    @classmethod
    def create(cls, path: Path, migrations: tuple[Migration, ...] | None = None) -> Self:
        """Open `path`, creating its directory and file when missing."""
        path.parent.mkdir(parents=True, exist_ok=True)
        return cls(path, migrations)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    # ---------- migrations ----------

    def migration_status(self) -> MigrationStatus:
        with self._lock:
            return migrate.status(self._conn, self.migrations)

    def migrate(self) -> tuple[str, ...]:
        with self._lock:
            return migrate.apply(self._conn, self.migrations)

    def require_current(self) -> None:
        with self._lock:
            migrate.require_current(self._conn, self.migrations)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    def _query(self, sql: str, params: tuple[Any, ...]) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    # ---------- runs ----------

    def start_run(self, run: RunRecord) -> None:
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO runs (run_id, command, mode, params, ruleset_version, started_at,"
                " status, counts, cost_usd) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run.run_id,
                    run.command,
                    run.mode,
                    _json(run.params),
                    run.ruleset_version,
                    _time(run.started_at),
                    run.status,
                    _json(run.counts),
                    run.cost_usd,
                ),
            )

    def finish_run(
        self,
        run_id: str,
        status: RunStatus,
        finished_at: datetime,
        *,
        note: str | None,
        counts: Mapping[str, int],
        cost_usd: float,
    ) -> None:
        with self._transaction() as conn:
            conn.execute(
                "UPDATE runs SET status = ?, finished_at = ?, note = ?, counts = ?, cost_usd = ?"
                " WHERE run_id = ?",
                (status, _time(finished_at), note, _json(counts), cost_usd, run_id),
            )

    def abandon_stale_runs(self, started_before: datetime, finished_at: datetime) -> int:
        """Mark runs still `running` that started before `started_before` as failed, note
        "abandoned" (a crashed or killed run), with the cost of their logged LLM calls and the
        counts of their fit records (`ok`, `reused`, `failed`). Returns how many."""
        with self._transaction() as conn:
            rows = conn.execute("SELECT run_id, started_at FROM runs WHERE status = 'running'")
            stale = [
                row["run_id"]
                for row in rows.fetchall()
                if _parse_time(row["started_at"]) < started_before
            ]
            for run_id in stale:
                conn.execute(
                    "UPDATE runs SET status = 'failed', finished_at = ?, note = 'abandoned',"
                    " counts = ?, cost_usd = ? WHERE run_id = ?",
                    (
                        _time(finished_at),
                        _json(self._fit_counts(conn, run_id)),
                        self._llm_cost(conn, run_id),
                        run_id,
                    ),
                )
        return len(stale)

    @staticmethod
    def _fit_counts(conn: sqlite3.Connection, run_id: str) -> dict[str, int]:
        rows = conn.execute(
            "SELECT CASE WHEN status = 'ok' AND reused_from IS NOT NULL THEN 'reused'"
            " ELSE status END AS kind, count(*) AS n FROM fit_cache WHERE run_id = ?"
            " GROUP BY kind ORDER BY kind",
            (run_id,),
        )
        return {row["kind"]: row["n"] for row in rows.fetchall()}

    @staticmethod
    def _llm_cost(conn: sqlite3.Connection, run_id: str) -> float:
        row = conn.execute(
            "SELECT coalesce(sum(cost_usd), 0.0) AS cost FROM llm_calls WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        return float(row["cost"])

    def run_llm_cost(self, run_id: str) -> float:
        rows = self._query(
            "SELECT coalesce(sum(cost_usd), 0.0) AS cost FROM llm_calls WHERE run_id = ?",
            (run_id,),
        )
        return float(rows[0]["cost"])

    def get_run(self, run_id: str) -> RunRecord:
        rows = self._query("SELECT * FROM runs WHERE run_id = ?", (run_id,))
        if not rows:
            raise KeyError(run_id)
        row = rows[0]
        return RunRecord(
            run_id=row["run_id"],
            command=row["command"],
            mode=row["mode"],
            ruleset_version=row["ruleset_version"],
            started_at=_parse_time(row["started_at"]),
            params=json.loads(row["params"]),
            status=row["status"],
            finished_at=_parse_time(row["finished_at"]) if row["finished_at"] else None,
            note=row["note"],
            counts=json.loads(row["counts"]),
            cost_usd=row["cost_usd"],
        )

    # ---------- fit cache ----------

    def fit_history(self, domain: str) -> tuple[FitRecord, ...]:
        rows = self._query(
            "SELECT * FROM fit_cache WHERE domain = ? ORDER BY researched_at, id", (domain,)
        )
        return tuple(self._fit(row) for row in rows)

    def add_fit(self, record: FitRecord) -> FitRecord:
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO fit_cache (domain, region, fit_version, content_hash, status,"
                " problem, detail, results, answers, model, served_models, run_id, reused_from,"
                " researched_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.domain,
                    record.region,
                    record.fit_version,
                    record.content_hash,
                    record.status,
                    record.problem,
                    record.detail,
                    _RESULTS.dump_json(record.results).decode("utf-8"),
                    _json(record.answers) if record.answers is not None else None,
                    record.model,
                    _json(list(record.served_models)),
                    record.run_id,
                    record.reused_from,
                    _time(record.researched_at),
                    _time(record.expires_at),
                ),
            )
        return replace(record, id=cursor.lastrowid)

    def copy_fit(
        self, source: FitRecord, run_id: str | None, researched_at: datetime, expires_at: datetime
    ) -> FitRecord:
        copy = replace(
            source,
            id=None,
            run_id=run_id,
            reused_from=source.id,
            researched_at=researched_at,
            expires_at=expires_at,
        )
        return self.add_fit(copy)

    @staticmethod
    def _fit(row: sqlite3.Row) -> FitRecord:
        return FitRecord(
            id=row["id"],
            domain=row["domain"],
            region=row["region"],
            fit_version=row["fit_version"],
            content_hash=row["content_hash"],
            status=row["status"],
            problem=row["problem"],
            detail=row["detail"],
            results=_RESULTS.validate_json(row["results"]),
            answers=json.loads(row["answers"]) if row["answers"] is not None else None,
            model=row["model"],
            served_models=tuple(json.loads(row["served_models"])),
            run_id=row["run_id"],
            reused_from=row["reused_from"],
            researched_at=_parse_time(row["researched_at"]),
            expires_at=_parse_time(row["expires_at"]),
        )

    # ---------- call logs ----------

    def add_llm_calls(self, calls: Sequence[LlmCallRecord]) -> None:
        self._insert_many("llm_calls", _LLM_COLUMNS, [self._row(c) for c in calls])

    def link_llm_calls(self, run_id: str, domain: str, fit_cache_id: int) -> None:
        with self._transaction() as conn:
            conn.execute(
                "UPDATE llm_calls SET fit_cache_id = ?"
                " WHERE run_id = ? AND domain = ? AND fit_cache_id IS NULL",
                (fit_cache_id, run_id, domain),
            )

    def fit_llm_cost(self, fit_cache_ids: Sequence[int]) -> float:
        total = 0.0
        ids = list(dict.fromkeys(fit_cache_ids))
        for start in range(0, len(ids), _SQL_BATCH):
            batch = ids[start : start + _SQL_BATCH]
            marks = ",".join("?" * len(batch))
            sql = f"SELECT coalesce(sum(cost_usd), 0.0) AS cost FROM llm_calls WHERE fit_cache_id IN ({marks})"  # noqa: S608, E501
            rows = self._query(sql, tuple(batch))
            total += float(rows[0]["cost"])
        return total

    def llm_calls(self, run_id: str) -> tuple[LlmCallRecord, ...]:
        rows = self._select("llm_calls", _LLM_COLUMNS, run_id)
        return tuple(
            LlmCallRecord(**{**dict(row), "called_at": _parse_time(row["called_at"])})
            for row in rows
        )

    def add_fetch_calls(self, calls: Sequence[FetchCallRecord]) -> None:
        self._insert_many("fetch_calls", _FETCH_COLUMNS, [astuple(c) for c in calls])

    def fetch_calls(self, run_id: str) -> tuple[FetchCallRecord, ...]:
        rows = self._select("fetch_calls", _FETCH_COLUMNS, run_id)
        return tuple(FetchCallRecord(**dict(row)) for row in rows)

    @staticmethod
    def _row(call: LlmCallRecord) -> tuple[Any, ...]:
        return tuple(
            _time(value) if isinstance(value, datetime) else value for value in astuple(call)
        )

    def _insert_many(
        self, table: str, columns: tuple[str, ...], rows: Sequence[tuple[Any, ...]]
    ) -> None:
        # Table and column names are constants of this module; values are bound parameters.
        marks = ", ".join("?" * len(columns))
        sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})"  # noqa: S608
        with self._transaction() as conn:
            conn.executemany(sql, rows)

    def _select(self, table: str, columns: tuple[str, ...], run_id: str) -> list[sqlite3.Row]:
        sql = f"SELECT {', '.join(columns)} FROM {table} WHERE run_id = ? ORDER BY id"  # noqa: S608
        return self._query(sql, (run_id,))

    # ---------- snapshots ----------

    def add_snapshot(self, snapshot: SnapshotRecord) -> SnapshotRecord:
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO page_snapshots (run_id, domain, region, fetched_at, problem,"
                " content_hash, model_input, texts, methods, mentions, associations, page,"
                " redirected_to, contacts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    snapshot.run_id,
                    snapshot.domain,
                    snapshot.region,
                    _time(snapshot.fetched_at),
                    snapshot.problem,
                    snapshot.content_hash,
                    snapshot.model_input,
                    _json([list(t) for t in snapshot.texts]),
                    _json(list(snapshot.methods)),
                    _json(snapshot.mentions),
                    _json(snapshot.associations),
                    _json(snapshot.page) if snapshot.page is not None else None,
                    snapshot.redirected_to,
                    _json(snapshot.contacts) if snapshot.contacts is not None else None,
                ),
            )
        return replace(snapshot, id=cursor.lastrowid)

    def snapshots(self, domain: str) -> tuple[SnapshotRecord, ...]:
        rows = self._query(
            "SELECT * FROM page_snapshots WHERE domain = ? ORDER BY fetched_at, id", (domain,)
        )
        return tuple(
            SnapshotRecord(
                id=row["id"],
                run_id=row["run_id"],
                domain=row["domain"],
                region=row["region"],
                fetched_at=_parse_time(row["fetched_at"]),
                problem=row["problem"],
                content_hash=row["content_hash"],
                model_input=row["model_input"],
                texts=tuple(cast(tuple[str, str], tuple(t)) for t in json.loads(row["texts"])),
                methods=tuple(json.loads(row["methods"])),
                mentions=json.loads(row["mentions"]),
                associations=json.loads(row["associations"]),
                page=json.loads(row["page"]) if row["page"] is not None else None,
                redirected_to=row["redirected_to"],
                contacts=json.loads(row["contacts"]) if row["contacts"] is not None else None,
            )
            for row in rows
        )

    # ---------- discovery ----------

    def add_discovery_query(self, record: DiscoveryQueryRecord) -> None:
        row = tuple(_time(v) if isinstance(v, datetime) else v for v in astuple(record))
        self._insert_many("discovery_queries", _QUERY_COLUMNS, [row])

    def discovery_query_count(self, endpoint: str, since: datetime) -> int:
        rows = self._query(
            "SELECT queried_at FROM discovery_queries WHERE endpoint = ?", (endpoint,)
        )
        return sum(1 for row in rows if _parse_time(row["queried_at"]) >= since)

    def cached_discovery(self, query_hash: str, since: datetime) -> str | None:
        rows = self._query(
            "SELECT queried_at, response FROM discovery_queries"
            " WHERE query_hash = ? AND status = 'ok' ORDER BY id DESC",
            (query_hash,),
        )
        fresh = (row["response"] for row in rows if _parse_time(row["queried_at"]) >= since)
        return next(fresh, None)

    def add_discovered(self, records: Sequence[DiscoveredRecord]) -> None:
        rows = [
            (
                *(
                    _time(v) if isinstance(v, datetime) else v
                    for v in astuple(r)[: _DISCOVERED_COLUMNS.index("types")]
                ),
                _json(list(r.types)),
                _json(dict(r.matched_tags)),
            )
            for r in records
        ]
        self._insert_many("discovered_companies", _DISCOVERED_COLUMNS, rows)

    def discovered(self, run_id: str) -> tuple[DiscoveredRecord, ...]:
        return self._discovered(self._select("discovered_companies", _DISCOVERED_COLUMNS, run_id))

    def discovered_places(self, domain: str) -> tuple[DiscoveredRecord, ...]:
        newest = self._query(
            "SELECT run_id FROM discovered_companies WHERE domain = ?"
            " ORDER BY discovered_at DESC, id DESC LIMIT 1",
            (domain,),
        )
        if not newest:
            return ()
        rows = self._query(
            f"SELECT {', '.join(_DISCOVERED_COLUMNS)} FROM discovered_companies"  # noqa: S608
            " WHERE domain = ? AND run_id IS ? ORDER BY id",
            (domain, newest[0]["run_id"]),
        )
        return self._discovered(rows)

    @staticmethod
    def _discovered(rows: list[sqlite3.Row]) -> tuple[DiscoveredRecord, ...]:
        return tuple(
            DiscoveredRecord(
                **{
                    **dict(row),
                    "is_key": bool(row["is_key"]),
                    "discovered_at": _parse_time(row["discovered_at"]),
                    "types": tuple(json.loads(row["types"])),
                    "matched_tags": json.loads(row["matched_tags"]),
                }
            )
            for row in rows
        )
