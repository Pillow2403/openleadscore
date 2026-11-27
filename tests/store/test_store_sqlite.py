import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from openleadscore.core.models import FitResult, FitStatus, Votes
from openleadscore.store.migrate import SchemaNotCurrentError
from openleadscore.store.records import (
    FetchCallRecord,
    FitRecord,
    LlmCallRecord,
    RunRecord,
    SnapshotRecord,
)
from openleadscore.store.sqlite import DEFAULT_PATH, PATH_ENV, SqliteStore, db_path
from research_support import migrated_store

NOW = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
RUN = RunRecord("run-1", "research", "live", "v-ruleset", NOW, params={"domains": 3})
RESULTS = (
    FitResult(
        field="business_type",
        status=FitStatus.OK,
        value="wig_specialist",
        evidence_urls={"wig_specialist": "https://alpha.example/"},
        votes=Votes(agree=3, runs=3),
    ),
    FitResult(field="competitor_brands", status=FitStatus.OK, value=("Brand A", "Brand B")),
    FitResult(field="segment", status=FitStatus.UNKNOWN),
)


def fit(**changes: object) -> FitRecord:
    values: dict[str, object] = {
        "domain": "alpha.example",
        "region": "US",
        "fit_version": "fv1",
        "content_hash": "h1",
        "status": "ok",
        "model": "model-a",
        "researched_at": NOW,
        "expires_at": NOW + timedelta(days=90),
        "results": RESULTS,
        "answers": {"runs": [None], "errors": ["x"], "rejections": []},
        "served_models": ("model-a-2026",),
        "run_id": "run-1",
    }
    return FitRecord(**(values | changes))  # type: ignore[arg-type]


def store_with_run() -> SqliteStore:
    store = migrated_store()
    store.start_run(RUN)
    return store


def test_db_path_prefers_the_argument_then_the_environment() -> None:
    assert db_path(Path("given.sqlite"), {PATH_ENV: "env.sqlite"}) == Path("given.sqlite")
    assert db_path(None, {PATH_ENV: "env.sqlite"}) == Path("env.sqlite")
    assert db_path(None, {}) == DEFAULT_PATH == Path(".ols/ols.sqlite")


def test_create_makes_the_folder_and_open_existing_needs_the_file(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "ols.sqlite"
    with pytest.raises(SchemaNotCurrentError, match="no database"):
        SqliteStore.open_existing(path)
    with SqliteStore.create(path) as store:
        store.migrate()
    with SqliteStore.open_existing(path) as store:
        store.require_current()


def test_a_new_database_is_not_current() -> None:
    with pytest.raises(SchemaNotCurrentError):
        SqliteStore(":memory:").require_current()


def test_runs_round_trip() -> None:
    store = store_with_run()
    assert store.get_run("run-1") == RUN
    store.finish_run(
        "run-1",
        "stopped",
        NOW + timedelta(minutes=5),
        note="budget",
        counts={"ok": 2},
        cost_usd=0.5,
    )
    finished = store.get_run("run-1")
    assert (finished.status, finished.note, finished.counts, finished.cost_usd) == (
        "stopped",
        "budget",
        {"ok": 2},
        0.5,
    )
    assert finished.finished_at == NOW + timedelta(minutes=5)
    with pytest.raises(KeyError):
        store.get_run("missing")


def test_fit_records_keep_history_oldest_first() -> None:
    store = store_with_run()
    later = store.add_fit(fit(researched_at=NOW + timedelta(days=1), content_hash="h2"))
    first = store.add_fit(fit())
    assert later.id is not None and first.id is not None
    assert store.fit_history("alpha.example") == (first, later)
    assert store.fit_history("other.example") == ()


def test_a_copy_points_to_its_source() -> None:
    store = store_with_run()
    source = store.add_fit(fit())
    copy = store.copy_fit(source, "run-1", NOW + timedelta(days=100), NOW + timedelta(days=190))
    assert (copy.reused_from, copy.results, copy.content_hash) == (source.id, RESULTS, "h1")
    assert copy.researched_at == NOW + timedelta(days=100)


def test_failed_records_need_a_problem() -> None:
    store = store_with_run()
    failed = store.add_fit(fit(status="failed", problem="timeout", results=(), answers=None))
    assert store.fit_history("alpha.example") == (failed,)
    with pytest.raises(sqlite3.IntegrityError):
        store.add_fit(fit(status="failed"))


def test_a_failed_write_is_rolled_back() -> None:
    store = store_with_run()
    with pytest.raises(sqlite3.IntegrityError):
        store.add_fit(fit(run_id="no-such-run"))
    assert store.fit_history("alpha.example") == ()


def test_llm_and_fetch_calls_round_trip() -> None:
    store = store_with_run()
    llm = LlmCallRecord(
        "run-1", None, "alpha.example", 1, "model-a", "model-a-2026", "default", 2,
        1000, 100, 0, 200, 50, 0.01, 0.0, 1500, "transient", "RateLimitError: x", NOW,
    )  # fmt: skip
    fetched = FetchCallRecord("run-1", "alpha.example", "https://alpha.example/", 200, 120, None)
    store.add_llm_calls([llm])
    store.add_fetch_calls([fetched])
    assert store.llm_calls("run-1") == (llm,)
    assert store.fetch_calls("run-1") == (fetched,)
    assert store.llm_calls("run-2") == ()


def test_snapshots_round_trip() -> None:
    store = store_with_run()
    full = SnapshotRecord(
        "run-1", "alpha.example", "US", NOW, None, "h1", "Domain being researched: alpha.example",
        (("https://alpha.example/", "We fit wigs."),), ("trafilatura",),
        [{"name": "Brand A", "url": "https://alpha.example/", "snippet": "Brand A wigs"}],
        [], {"corpus": "we fit wigs.", "signals": []}, None,
        {"shop_pages": ["https://alpha.example/shop"], "emails": [], "phones": []},
    )  # fmt: skip
    empty = SnapshotRecord("run-1", "alpha.example", "US", NOW + timedelta(days=1), "timeout")
    stored = store.add_snapshot(full)
    store.add_snapshot(empty)
    assert stored.id is not None
    first, second = store.snapshots("alpha.example")
    assert first == stored
    assert (second.problem, second.content_hash, second.page, second.texts) == (
        "timeout",
        None,
        None,
        (),
    )
    assert second.contacts is None


def test_runs_left_running_for_too_long_are_marked_abandoned() -> None:
    store = migrated_store()
    for run_id, hours in (("old", 7), ("recent", 5), ("done", 9)):
        store.start_run(RunRecord(run_id, "research", "live", "v", NOW - timedelta(hours=hours)))
    store.finish_run("done", "succeeded", NOW, note=None, counts={}, cost_usd=0.0)
    assert store.abandon_stale_runs(NOW - timedelta(hours=6), NOW) == 1
    old = store.get_run("old")
    assert (old.status, old.note, old.finished_at) == ("failed", "abandoned", NOW)
    assert store.get_run("recent").status == "running"
    assert store.get_run("done").status == "succeeded"
    assert store.abandon_stale_runs(NOW - timedelta(hours=6), NOW) == 0


def test_threads_can_share_the_store(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    store = SqliteStore.create(tmp_path / "ols.sqlite")
    store.migrate()
    store.start_run(RUN)

    def write(n: int) -> int:
        stored = store.add_fit(fit(domain=f"d{n}.example", run_id=RUN.run_id))
        call = FetchCallRecord(RUN.run_id, f"d{n}.example", "https://x/", 200, 1, None)
        store.add_fetch_calls([call])
        assert store.fit_history(f"d{n}.example") == (stored,)
        return stored.id or 0

    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(write, range(200)))
    assert len(set(ids)) == 200 and len(store.fetch_calls(RUN.run_id)) == 200
    store.close()


def logged_call(run_id: str, domain: str, call_no: int, cost: float) -> LlmCallRecord:
    return LlmCallRecord(
        run_id, None, domain, call_no, "model-a", None, None, 1,
        10, 0, 0, 5, 0, cost, 0.0, 10, None, None, NOW,
    )  # fmt: skip


def test_an_abandoned_run_gets_the_cost_of_its_logged_calls_and_the_counts_of_its_results() -> None:
    store = migrated_store()
    store.start_run(RunRecord("old", "research", "live", "v", NOW - timedelta(hours=7)))
    ok = store.add_fit(fit(run_id="old"))
    store.copy_fit(ok, "old", NOW, NOW + timedelta(days=80))
    store.add_fit(fit(run_id="old", domain="beta.example", status="failed", problem="dns"))
    costs = (0.002, 0.003, 0.0045, 0.0001)
    store.add_llm_calls(
        [logged_call("old", "alpha.example", n, cost) for n, cost in enumerate(costs, start=1)]
    )
    assert store.abandon_stale_runs(NOW - timedelta(hours=6), NOW) == 1
    old = store.get_run("old")
    assert old.cost_usd == pytest.approx(sum(costs))
    assert old.counts == {"failed": 1, "ok": 1, "reused": 1}
    assert store.run_llm_cost("old") == pytest.approx(sum(costs))
    assert store.run_llm_cost("no-such-run") == 0.0


def test_logged_calls_are_linked_to_the_result_stored_after_them() -> None:
    store = store_with_run()
    store.add_llm_calls(
        [
            logged_call("run-1", "alpha.example", 1, 0.001),
            logged_call("run-1", "beta.example", 1, 0.001),
        ]
    )
    stored = store.add_fit(fit())
    assert stored.id is not None
    store.link_llm_calls("run-1", "alpha.example", stored.id)
    linked = {c.domain: c.fit_cache_id for c in store.llm_calls("run-1")}
    assert linked == {"alpha.example": stored.id, "beta.example": None}


def test_the_cost_of_fit_records_is_the_cost_of_their_linked_calls() -> None:
    store = store_with_run()
    run_id = RUN.run_id
    store.add_llm_calls([logged_call(run_id, "alpha.example", 1, 0.002)])
    alpha = store.add_fit(fit(run_id=run_id))
    store.link_llm_calls(run_id, "alpha.example", alpha.id or 0)
    store.add_llm_calls([logged_call(run_id, "beta.example", n, 0.001) for n in (1, 2)])
    beta = store.add_fit(fit(run_id=run_id, domain="beta.example"))
    store.link_llm_calls(run_id, "beta.example", beta.id or 0)
    ids = [alpha.id or 0, beta.id or 0]
    assert store.fit_llm_cost(ids) == pytest.approx(0.004)
    assert store.fit_llm_cost([beta.id or 0, beta.id or 0]) == pytest.approx(0.002)  # once
    assert store.fit_llm_cost([]) == 0.0
    assert store.fit_llm_cost(list(range(10_000, 11_200))) == 0.0  # more ids than one query
