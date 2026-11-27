"""The places of a domain in the newest discovery run that found it."""

from datetime import UTC, datetime, timedelta

from discovery_support import store
from openleadscore.store.records import DiscoveredRecord, RunRecord

AT = datetime(2026, 11, 24, 9, tzinfo=UTC)


def place(
    run_id: str, number: int, domain: str | None, at: datetime, count: int
) -> DiscoveredRecord:
    return DiscoveredRecord(
        run_id, "osm_overpass", "node", number, domain, None if domain else "no_website",
        number == 1, count if domain else 0, "ODbL-1.0", at,
    )  # fmt: skip


def test_the_newest_run_wins() -> None:
    db = store()
    for run_id in ("old", "new", "other"):
        db.start_run(RunRecord(run_id, "discover", "live", "v", AT))
    db.add_discovered(
        [place("old", 1, "chain.example", AT, 3), place("old", 2, "chain.example", AT, 3)]
    )
    later = AT + timedelta(days=1)
    db.add_discovered([place("new", 1, "chain.example", later, 1), place("new", 9, None, later, 0)])
    db.add_discovered([place("other", 1, "solo.example", later + timedelta(days=1), 1)])
    newest = db.discovered_places("chain.example")
    assert [(p.run_id, p.element_id, p.location_count) for p in newest] == [("new", 1, 1)]
    assert db.discovered_places("unknown.example") == ()
