"""A discovery run: every place stored with its domain, key, count and license; failures."""

from collections.abc import Iterator

import httpx
import pytest

from discovery_support import AREA, Clock, FakeOverpass, answer, element, provider, store
from openleadscore.discovery.models import DiscoveredCompany, DiscoveryQuery, StoragePolicy
from openleadscore.discovery.osm import LICENSE, OverpassError
from openleadscore.discovery.run import run_discovery

WIGS = {"wig_shop": ({"shop": "wigs"},)}


def test_every_place_is_stored_and_the_run_recorded() -> None:
    db, clock = store(), Clock()
    server = FakeOverpass(
        {
            "wigs": answer(
                element("node", 8, shop="wigs", name="B", website="https://chain.example/b"),
                element("node", 4, shop="wigs", name="A", website="https://chain.example/a",
                        email="a@chain.example"),
                element("way", 6, shop="wigs", website="https://facebook.com/c"),
                element("node", 9, shop="wigs"),
            )
        }
    )  # fmt: skip
    p = provider(server, db, clock, run_id="r1")
    places = run_discovery(
        db, p, DiscoveryQuery(AREA, WIGS), run_id="r1", ruleset_version="v1", now=clock
    )
    stored = db.discovered("r1")
    assert [(r.element_type, r.element_id, r.domain, r.skip_reason, r.is_key, r.location_count)
            for r in stored] == [
        ("node", 4, "chain.example", None, True, 2),
        ("node", 8, "chain.example", None, False, 2),
        ("way", 6, None, "platform", False, 0),
        ("node", 9, None, "no_website", False, 0),
    ]  # fmt: skip
    first = stored[0]
    assert (first.provider, first.license, first.discovered_at, first.run_id) == (
        "osm_overpass", LICENSE, clock.now, "r1",
    )  # fmt: skip
    assert (first.name, first.email, first.country, first.state) == (
        "A", "a@chain.example", "United States", "Zedland",
    )  # fmt: skip
    assert (first.types, first.matched_tags) == (("wig_shop",), {"shop": "wigs"})
    assert len(places) == 4
    run = db.get_run("r1")
    assert (run.command, run.mode, run.status, run.ruleset_version) == (
        "discover", "live", "succeeded", "v1",
    )  # fmt: skip
    assert run.params == {"provider": "osm_overpass", "area": AREA, "types": ["wig_shop"]}
    assert run.counts == {
        "places": 4, "domains": 1, "skipped_no_website": 1, "skipped_platform": 1,
    }  # fmt: skip


def test_a_stopped_search_fails_the_run_and_stores_no_place() -> None:
    db, clock = store(), Clock()
    server = FakeOverpass(respond=lambda r: httpx.Response(429))
    p = provider(server, db, clock, run_id="r2")
    with pytest.raises(OverpassError, match="http_429"):
        run_discovery(
            db, p, DiscoveryQuery(AREA, WIGS), run_id="r2", ruleset_version="v", now=clock
        )
    run = db.get_run("r2")
    assert run.status == "failed" and run.note is not None and run.note.startswith("http_429")
    assert db.discovered("r2") == ()


class IdsOnly:
    name = "ids"
    license = "x"
    license_notes = "ids only"
    attribution = "x"
    storage_policy = StoragePolicy.IDS_ONLY

    def search(self, query: DiscoveryQuery) -> Iterator[DiscoveredCompany]:
        raise AssertionError("never searched: the run refuses the provider first")


def test_a_provider_that_may_not_store_everything_is_refused() -> None:
    db = store()
    with pytest.raises(ValueError, match="ids_only"):
        run_discovery(
            db, IdsOnly(), DiscoveryQuery(AREA, WIGS), run_id="r3", ruleset_version="v", now=Clock()
        )
    with pytest.raises(KeyError):
        db.get_run("r3")
