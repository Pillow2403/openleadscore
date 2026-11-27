"""A fictional Overpass server for discovery tests: no request leaves the process."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx

from openleadscore.discovery.osm import OsmOverpassProvider
from openleadscore.store.sqlite import SqliteStore

AREA = "US-ZZ"  # a fictional subdivision code
START = datetime(2026, 11, 24, 9, 0, tzinfo=UTC)


def area_tags(code: str = AREA, name: str = "Zedland") -> dict[str, Any]:
    return {"type": "area", "id": 3600000001, "tags": {"ISO3166-2": code, "name": name}}


def country_tags(**tags: str) -> dict[str, Any]:
    return {"type": "area", "id": 3600000002, "tags": {"ISO3166-1": "US", **tags}}


def element(kind: str, number: int, **tags: str) -> dict[str, Any]:
    return {"type": kind, "id": number, "tags": {k.replace("__", ":"): v for k, v in tags.items()}}


def answer(*elements: object, country: dict[str, Any] | None = None) -> dict[str, Any]:
    head = [area_tags(), country or country_tags(**{"name:en": "United States"})]
    return {"version": 0.6, "elements": [*head, *elements]}


@dataclass
class Clock:
    now: datetime = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


@dataclass
class FakeOverpass:
    """Answers by the shop value in the query; records every request."""

    answers: dict[str, Any] = field(default_factory=dict)
    respond: Callable[[httpx.Request], httpx.Response] | None = None
    requests: list[httpx.Request] = field(default_factory=list)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.respond is not None:
            return self.respond(request)
        text = query_text(request)
        shop = next(v for v in self.answers if f'["shop"="{v}"]' in text)
        return httpx.Response(200, json=self.answers[shop])

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handle))


def query_text(request: httpx.Request) -> str:
    return parse_qs(request.content.decode())["data"][0]


def store(path: Path | str = ":memory:") -> SqliteStore:
    s = SqliteStore(path)
    s.migrate()
    return s


def provider(
    server: FakeOverpass, db: SqliteStore, clock: Clock, **kwargs: Any
) -> OsmOverpassProvider:
    return OsmOverpassProvider(server.client(), db, now=clock, **kwargs)
