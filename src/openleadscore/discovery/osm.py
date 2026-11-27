"""OpenStreetMap places through the Overpass API (BL-005, ADR-0015).

Usage policy of the public server (https://wiki.openstreetmap.org/wiki/Overpass_API): an honest
User-Agent; one query per area and business type, sent one after another, with a server-side
`[timeout]`; answers cached by query text for `cache_days` (0: no cache); at most `daily_limit`
queries a day (UTC) to one endpoint, counted in the store, answered or not. Any error (HTTP 429,
502 or 504, a timeout, a runtime error in the answer) stops the search at once: nothing is
retried.

The area is a state or other subdivision (ISO 3166-2, `US-RI`) or a whole country (ISO 3166-1
alpha-2, `US`). Each query also returns the tags of the area and of its country, which give the
country name and, for a subdivision, the state name of the places found; in a country query a
place's state is its own `addr:state` tag.
"""

import hashlib
import json
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx

from openleadscore import __version__
from openleadscore.core.errors import StopRunError
from openleadscore.discovery.models import (
    DiscoveredCompany,
    DiscoveryQuery,
    StoragePolicy,
)
from openleadscore.enrich.fit.fetch.http import PROJECT_URL
from openleadscore.store.records import DiscoveryQueryRecord

DEFAULT_ENDPOINT = "https://overpass-api.de/api/interpreter"
USER_AGENT = f"openleadscore/{__version__} (+{PROJECT_URL})"
QUERY_TIMEOUT_SECONDS = 90
"""Overpass `[timeout]`: the server gives up on a query after this long."""
HTTP_TIMEOUT = httpx.Timeout(QUERY_TIMEOUT_SECONDS + 30.0, connect=10.0)
DAILY_LIMIT = 100
"""Queries a day to the public server for regular use (the wiki: about 100 a day)."""
DEFAULT_CACHE_DAYS = 30
LICENSE = "ODbL-1.0"
ATTRIBUTION = "© OpenStreetMap contributors, ODbL"
AREA = re.compile(r"^[A-Z]{2}(-[A-Z0-9]{1,3})?$")
"""An ISO 3166-2 subdivision code such as `US-RI`, or an ISO 3166-1 alpha-2 country code such as
`US` for the whole country."""
STATE_KEY = "addr:state"
WEBSITE_KEYS = ("website", "contact:website", "url")
EMAIL_KEYS = ("email", "contact:email")
PHONE_KEYS = ("phone", "contact:phone")
ELEMENT_TYPES = ("node", "way", "relation")

Filters = tuple[Mapping[str, str], ...]


class OverpassError(StopRunError):
    """The endpoint refused or failed a query: the search stops, nothing is retried."""


class QueryLog(Protocol):
    """What the provider needs from the store: the daily counter and the cache."""

    def add_discovery_query(self, record: DiscoveryQueryRecord) -> None: ...

    def discovery_query_count(self, endpoint: str, since: datetime) -> int: ...

    def cached_discovery(self, query_hash: str, since: datetime) -> str | None: ...


def is_country(area: str) -> bool:
    return "-" not in area


def overpass_query(area: str, filters: Filters) -> str:
    """One Overpass QL query: the area's and its country's tags (a country: its own tags), then
    every node, way and relation in the area that has all the tags of one of `filters` (tags
    only, no geometry)."""
    country = area.split("-")[0]
    selectors = "".join(
        "nwr" + "".join(f'["{k}"="{v}"]' for k, v in sorted(f.items())) + "(area.a);"
        for f in filters
    )
    if is_country(area):
        return (
            f"[out:json][timeout:{QUERY_TIMEOUT_SECONDS}];"
            f'area["ISO3166-1"="{area}"]["admin_level"="2"]->.a;'
            ".a out tags;"
            f"({selectors});out tags;"
        )
    return (
        f"[out:json][timeout:{QUERY_TIMEOUT_SECONDS}];"
        f'area["ISO3166-2"="{area}"]->.a;'
        f'area["ISO3166-1"="{country}"]["admin_level"="2"]->.c;'
        ".a out tags;.c out tags;"
        f"({selectors});out tags;"
    )


def _first(tags: Mapping[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        if value := tags.get(key, "").strip():
            return value
    return None


def _address(tags: Mapping[str, str]) -> str | None:
    street = " ".join(p for p in (tags.get("addr:housenumber"), tags.get("addr:street")) if p)
    parts = [p for p in (street, tags.get("addr:city"), tags.get("addr:postcode")) if p]
    return ", ".join(parts) or None


def _matched(tags: Mapping[str, str], filters: Filters) -> dict[str, str]:
    """The tags of the first filter the element has (the server matched one of them)."""
    for f in filters:
        if all(tags.get(k) == v for k, v in f.items()):
            return dict(f)
    return {}


@dataclass
class SearchStats:
    """What one search did, for the summary."""

    sent: int = 0
    cached: int = 0
    by_type: dict[str, int] = field(default_factory=dict)


@dataclass
class OsmOverpassProvider:
    client: httpx.Client
    log: QueryLog
    endpoint: str = DEFAULT_ENDPOINT
    cache_days: int = DEFAULT_CACHE_DAYS
    daily_limit: int | None = DAILY_LIMIT
    """None for an endpoint of one's own (self-hosted or paid), which has no public limit."""
    run_id: str | None = None
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    stats: SearchStats = field(default_factory=SearchStats)

    name = "osm_overpass"
    license = LICENSE
    attribution = ATTRIBUTION
    storage_policy = StoragePolicy.STORE_ALL
    license_notes = (
        'OpenStreetMap data, ODbL 1.0: may be stored; credit "© OpenStreetMap contributors" '
        "and state that the data is available under the ODbL in every export "
        "(https://www.openstreetmap.org/copyright)."
    )

    def search(self, query: DiscoveryQuery) -> Iterator[DiscoveredCompany]:
        """Every place matching one of the types, once, ordered by element type and id."""
        if not AREA.match(query.area):
            raise ValueError(f"{query.area!r} is not an ISO 3166-2 code such as US-RI or a country")
        found: dict[tuple[str, int], DiscoveredCompany] = {}
        for type_name, filters in query.types.items():
            data = self._answer(query.area, type_name, overpass_query(query.area, filters))
            places = self._places(data, query.area, type_name, filters)
            self.stats.by_type[type_name] = len(places)
            for place in places:
                key = (place.element_type, place.element_id)
                if (seen := found.get(key)) is not None:
                    place = replace(
                        seen,
                        types=(*seen.types, type_name),
                        matched_tags={**seen.matched_tags, **place.matched_tags},
                    )
                found[key] = place
        order = sorted(found, key=lambda k: (ELEMENT_TYPES.index(k[0]), k[1]))
        yield from (found[k] for k in order)

    def _answer(self, area: str, type_name: str, text: str) -> dict[str, Any]:
        now = self.now()
        query_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        since = now - timedelta(days=self.cache_days)
        cached = self.log.cached_discovery(query_hash, since) if self.cache_days else None
        if cached is not None:
            self.stats.cached += 1
            return dict(json.loads(cached))
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if (
            self.daily_limit is not None
            and self.log.discovery_query_count(self.endpoint, day) >= self.daily_limit
        ):
            raise OverpassError(
                "daily_limit",
                f"{self.daily_limit} queries to {self.endpoint} today (UTC); try again tomorrow",
            )
        record = DiscoveryQueryRecord(
            self.run_id, self.name, self.endpoint, area, type_name, query_hash, text, "failed",
            self.license, now,
        )  # fmt: skip
        self.stats.sent += 1
        try:
            data = self._send(text)
        except OverpassError as exc:
            self.log.add_discovery_query(replace(record, error=str(exc)))
            raise
        self.log.add_discovery_query(replace(record, status="ok", response=json.dumps(data)))
        return data

    def _send(self, text: str) -> dict[str, Any]:
        try:
            response = self.client.post(self.endpoint, data={"data": text})
        except httpx.TimeoutException as exc:
            raise OverpassError("timeout", f"no answer from {self.endpoint}; not retried") from exc
        except httpx.HTTPError as exc:
            raise OverpassError("connection_error", f"{self.endpoint}: {exc}") from exc
        if response.status_code == 429:
            raise OverpassError("http_429", "too many requests; not retried, try again later")
        if response.status_code in (502, 504):
            raise OverpassError(
                f"http_{response.status_code}", "server at capacity; not retried, try again later"
            )
        if response.status_code != 200:
            raise OverpassError(f"http_{response.status_code}", response.text[:200])
        try:
            data = response.json()
        except ValueError as exc:
            raise OverpassError("invalid_response", "the answer is not JSON") from exc
        if not isinstance(data, dict) or not isinstance(data.get("elements"), list):
            raise OverpassError("invalid_response", "the answer has no elements")
        if "error" in str(data.get("remark", "")).lower():  # e.g. a query that timed out
            raise OverpassError("overpass_error", str(data["remark"])[:200])
        return data

    @staticmethod
    def _places(
        data: Mapping[str, Any], area: str, type_name: str, filters: Filters
    ) -> list[DiscoveredCompany]:
        elements = [e for e in data["elements"] if isinstance(e, dict)]
        areas = [e.get("tags", {}) for e in elements if e.get("type") == "area"]
        key = "ISO3166-1" if is_country(area) else "ISO3166-2"
        state = next((t for t in areas if t.get(key) == area), None)
        if state is None:
            raise OverpassError("unknown_area", f"OpenStreetMap has no area {area}")
        country: dict[str, str] = next((t for t in areas if "ISO3166-1" in t), {})
        country_name = country.get("name:en") or country.get("name") or area.split("-")[0]
        places = []
        for e in elements:
            if e.get("type") not in ELEMENT_TYPES:
                continue
            tags: dict[str, str] = e.get("tags", {})
            places.append(
                DiscoveredCompany(
                    element_type=e["type"],
                    element_id=int(e["id"]),
                    name=tags.get("name"),
                    website=_first(tags, WEBSITE_KEYS),
                    email=_first(tags, EMAIL_KEYS),
                    phone=_first(tags, PHONE_KEYS),
                    address=_address(tags),
                    country=country_name,
                    state=(
                        tags.get(STATE_KEY, "").strip() or None
                        if is_country(area)
                        else state.get("name:en") or state.get("name") or area
                    ),
                    types=(type_name,),
                    matched_tags=_matched(tags, filters),
                )
            )
        return places
