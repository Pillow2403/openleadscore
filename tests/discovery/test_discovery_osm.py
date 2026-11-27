"""The Overpass provider on a fictional server: parsing, cache, daily limit, errors."""

import json

import httpx
import pytest

from discovery_support import (
    AREA,
    Clock,
    FakeOverpass,
    answer,
    country_tags,
    element,
    provider,
    query_text,
    store,
)
from openleadscore.discovery.models import DiscoveredCompany, DiscoveryQuery, StoragePolicy
from openleadscore.discovery.osm import (
    ATTRIBUTION,
    DAILY_LIMIT,
    DEFAULT_ENDPOINT,
    LICENSE,
    OverpassError,
    overpass_query,
)

WIGS = {"wig_shop": ({"shop": "wigs"},)}


def search(server: FakeOverpass, types=WIGS, **kwargs) -> list[DiscoveredCompany]:  # type: ignore[no-untyped-def]
    db, clock = kwargs.pop("db", None) or store(), kwargs.pop("clock", None) or Clock()
    return list(provider(server, db, clock, **kwargs).search(DiscoveryQuery(AREA, types)))


def test_the_query_asks_for_area_names_and_tags_only() -> None:
    text = overpass_query(
        "US-RI", ({"shop": "wigs"}, {"shop": "hairdresser", "hairdresser": "barber"})
    )
    assert text == (
        '[out:json][timeout:90];area["ISO3166-2"="US-RI"]->.a;'
        'area["ISO3166-1"="US"]["admin_level"="2"]->.c;.a out tags;.c out tags;'
        '(nwr["shop"="wigs"](area.a);nwr["hairdresser"="barber"]["shop"="hairdresser"](area.a););'
        "out tags;"
    )


def test_nodes_ways_and_relations_become_places() -> None:
    server = FakeOverpass(
        {
            "wigs": answer(
                element("relation", 5, shop="wigs", name="Five", url="https://five.example"),
                element(
                    "node", 9, shop="wigs", name="Nine", website=" https://nine.example/ ",
                    contact__website="https://other.example", email="a@nine.example",
                    contact__phone="+1 401 555 0100", addr__housenumber="12",
                    addr__street="Main St", addr__city="Smalltown", addr__postcode="02900",
                ),
                element("way", 7, shop="wigs", contact__website="https://seven.example",
                        contact__email="b@seven.example", phone="+1 401 555 0101",
                        addr__city="Smalltown"),
                element("node", 3, shop="wigs", name="No website"),
                {"type": "node", "id": 4},  # no tags at all
                "not an element",  # skipped
            )
        }
    )  # fmt: skip
    places = search(server)
    assert [(p.element_type, p.element_id) for p in places] == [
        ("node", 3), ("node", 4), ("node", 9), ("way", 7), ("relation", 5),
    ]  # fmt: skip
    nine, seven, five = places[2], places[3], places[4]
    assert nine == DiscoveredCompany(
        "node", 9, "Nine", "https://nine.example/", "a@nine.example", "+1 401 555 0100",
        "12 Main St, Smalltown, 02900", "United States", "Zedland", ("wig_shop",), {"shop": "wigs"},
    )  # fmt: skip
    assert (seven.website, seven.email, seven.phone, seven.address) == (
        "https://seven.example", "b@seven.example", "+1 401 555 0101", "Smalltown",
    )  # fmt: skip
    assert (five.website, five.email, five.phone, five.address) == (
        "https://five.example", None, None, None,
    )  # fmt: skip
    assert places[0].website is None and places[1].matched_tags == {}
    (request,) = server.requests
    assert request.url == DEFAULT_ENDPOINT and request.method == "POST"
    assert query_text(request) == overpass_query(AREA, WIGS["wig_shop"])


def test_a_place_of_two_types_is_returned_once_with_both() -> None:
    both = element("node", 1, shop="wigs", name="Both")
    server = FakeOverpass(
        {"wigs": answer(both), "hairdresser": answer(both, element("node", 2, shop="hairdresser"))}
    )
    types = {"wig_shop": ({"shop": "wigs"},), "salon": ({"shop": "hairdresser"},)}
    places = search(server, types)
    assert [(p.element_id, p.types) for p in places] == [
        (1, ("wig_shop", "salon")),
        (2, ("salon",)),
    ]
    assert len(server.requests) == 2  # one query per type


@pytest.mark.parametrize(
    ("country", "name"),
    [
        (country_tags(name="Vereinigte Staaten"), "Vereinigte Staaten"),
        ({"type": "area", "id": 1, "tags": {}}, "US"),  # no country area: the code
    ],
)
def test_the_country_name(country: dict, name: str) -> None:  # type: ignore[type-arg]
    server = FakeOverpass({"wigs": answer(element("node", 1, shop="wigs"), country=country)})
    assert search(server)[0].country == name


def test_the_state_falls_back_to_the_area_code() -> None:
    data = answer(element("node", 1, shop="wigs"))
    data["elements"][0]["tags"] = {"ISO3166-2": AREA}
    assert search(FakeOverpass({"wigs": data}))[0].state == AREA


def test_an_area_osm_does_not_have_stops_the_search() -> None:
    server = FakeOverpass({"wigs": {"elements": [element("node", 1, shop="wigs")]}})
    with pytest.raises(OverpassError, match="unknown_area"):
        search(server)


def test_a_code_that_is_not_iso_3166_2_is_refused_before_any_query() -> None:
    server = FakeOverpass()
    with pytest.raises(ValueError, match="ISO 3166-2"):
        list(provider(server, store(), Clock()).search(DiscoveryQuery("Rhode Island", WIGS)))
    assert server.requests == []


def test_answers_are_cached_by_query_for_the_cache_days() -> None:
    db, clock = store(), Clock()
    server = FakeOverpass({"wigs": answer(element("node", 1, shop="wigs"))})
    first = provider(server, db, clock, cache_days=30)
    assert len(list(first.search(DiscoveryQuery(AREA, WIGS)))) == 1
    clock.advance(days=30)
    again = provider(server, db, clock, cache_days=30)
    assert len(list(again.search(DiscoveryQuery(AREA, WIGS)))) == 1
    assert (again.stats.sent, again.stats.cached, len(server.requests)) == (0, 1, 1)
    clock.advance(seconds=1)
    late = provider(server, db, clock, cache_days=30)
    list(late.search(DiscoveryQuery(AREA, WIGS)))
    assert (late.stats.sent, late.stats.cached, len(server.requests)) == (1, 0, 2)


def test_other_filters_are_not_answered_from_the_cache() -> None:
    db, clock = store(), Clock()
    server = FakeOverpass({"wigs": answer(), "hairdresser": answer()})
    list(provider(server, db, clock).search(DiscoveryQuery(AREA, WIGS)))
    salon = {"wig_shop": ({"shop": "hairdresser"},)}
    list(provider(server, db, clock).search(DiscoveryQuery(AREA, salon)))
    assert len(server.requests) == 2


def test_the_daily_limit_stops_before_sending() -> None:
    db, clock = store(), Clock()
    server = FakeOverpass({"wigs": answer()})
    for _ in range(DAILY_LIMIT):
        p = provider(server, db, clock, cache_days=0)
        list(p.search(DiscoveryQuery(AREA, WIGS)))
        clock.advance(seconds=1)
    with pytest.raises(OverpassError, match="daily_limit"):
        list(provider(server, db, clock, cache_days=0).search(DiscoveryQuery(AREA, WIGS)))
    assert len(server.requests) == DAILY_LIMIT
    other = provider(server, db, clock, cache_days=0, endpoint="https://own.example/api")
    list(other.search(DiscoveryQuery(AREA, WIGS)))  # counted per endpoint
    unlimited = provider(server, db, clock, cache_days=0, daily_limit=None)
    list(unlimited.search(DiscoveryQuery(AREA, WIGS)))  # an endpoint of one's own
    clock.advance(days=1)  # a new day (UTC)
    list(provider(server, db, clock, cache_days=0).search(DiscoveryQuery(AREA, WIGS)))
    assert len(server.requests) == DAILY_LIMIT + 3


def _raise(error: Exception):  # type: ignore[no-untyped-def]
    def respond(request: httpx.Request) -> httpx.Response:
        raise error

    return respond


@pytest.mark.parametrize(
    ("respond", "code"),
    [
        (lambda r: httpx.Response(429, text="Too Many Requests"), "http_429"),
        (lambda r: httpx.Response(504, text="Gateway Timeout"), "http_504"),
        (lambda r: httpx.Response(502, text="# 502 at capacity"), "http_502: server at capacity"),
        (lambda r: httpx.Response(400, text="parse error"), "http_400"),
        (_raise(httpx.ReadTimeout("slow")), "timeout"),
        (_raise(httpx.ConnectError("refused")), "connection_error"),
        (lambda r: httpx.Response(200, text="<html>busy</html>"), "invalid_response"),
        (lambda r: httpx.Response(200, json=[1]), "invalid_response"),
        (lambda r: httpx.Response(200, json={"remark": "x"}), "invalid_response"),
        (
            lambda r: httpx.Response(
                200, json={"elements": [], "remark": "runtime error: Query timed out"}
            ),
            "overpass_error",
        ),
    ],
)
def test_an_error_stops_the_search_without_a_retry(respond, code: str) -> None:  # type: ignore[no-untyped-def]
    db, clock = store(), Clock()
    server = FakeOverpass({"wigs": answer()}, respond=respond)
    types = {**WIGS, "salon": ({"shop": "hairdresser"},)}
    p = provider(server, db, clock, run_id=None)
    with pytest.raises(OverpassError, match=code):
        list(p.search(DiscoveryQuery(AREA, types)))
    assert len(server.requests) == 1 and p.stats.sent == 1  # nothing retried, nothing more sent
    assert db.discovery_query_count(DEFAULT_ENDPOINT, clock.now) == 1  # counted all the same
    assert db.cached_discovery("anything", clock.now) is None


def test_queries_are_logged_with_the_license() -> None:
    db, clock = store(), Clock()
    server = FakeOverpass({"wigs": answer(element("node", 1, shop="wigs"))})
    list(provider(server, db, clock).search(DiscoveryQuery(AREA, WIGS)))
    (row,) = db._query("SELECT * FROM discovery_queries", ())
    assert (row["provider"], row["area"], row["type"], row["status"], row["license"]) == (
        "osm_overpass", AREA, "wig_shop", "ok", LICENSE,
    )  # fmt: skip
    assert json.loads(row["response"]) == answer(element("node", 1, shop="wigs"))


def test_the_provider_declares_its_terms() -> None:
    p = provider(FakeOverpass(), store(), Clock())
    assert (p.name, p.license, p.storage_policy) == (
        "osm_overpass",
        LICENSE,
        StoragePolicy.STORE_ALL,
    )
    assert p.attribution == ATTRIBUTION == "© OpenStreetMap contributors, ODbL"
    assert "ODbL" in p.license_notes and "openstreetmap.org/copyright" in p.license_notes


def test_a_country_query_asks_for_the_country_only() -> None:
    assert overpass_query("US", ({"shop": "wigs"},)) == (
        '[out:json][timeout:90];area["ISO3166-1"="US"]["admin_level"="2"]->.a;.a out tags;'
        '(nwr["shop"="wigs"](area.a););out tags;'
    )


def test_in_a_country_the_state_is_the_place_s_own_addr_state() -> None:
    places = element("node", 1, shop="wigs", addr__state="NY"), element("node", 2, shop="wigs")
    data = {"elements": [country_tags(**{"name:en": "United States"}), *places]}
    server = FakeOverpass({"wigs": data})
    db, clock = store(), Clock()
    found = list(provider(server, db, clock).search(DiscoveryQuery("US", WIGS)))
    assert [(p.state, p.country) for p in found] == [
        ("NY", "United States"),
        (None, "United States"),
    ]
    assert query_text(server.requests[0]) == overpass_query("US", WIGS["wig_shop"])


def test_a_country_osm_does_not_have_stops_the_search() -> None:
    server = FakeOverpass({"wigs": {"elements": [element("node", 1, shop="wigs")]}})
    with pytest.raises(OverpassError, match="unknown_area"):
        list(provider(server, store(), Clock()).search(DiscoveryQuery("US", WIGS)))
