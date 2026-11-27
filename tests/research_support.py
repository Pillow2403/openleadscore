"""A fictional web and a fake OpenAI account for research tests. No request leaves the process;
every domain ends in .example."""

import json
import threading
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random
from typing import Any

import httpx
import httpx2

from fetch_support import FakeWeb, html
from llm_support import ANSWER, client, reply, usage_json
from openleadscore.enrich.fit.fetch.http import Fetcher
from openleadscore.enrich.fit.llm.budget import Budget
from openleadscore.enrich.fit.llm.calls import Pricing
from openleadscore.enrich.fit.llm.openai_provider import OpenAIProvider
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.research.run import ORDER_SEED, ResearchRun
from openleadscore.store.sqlite import SqliteStore
from support import WIG_PATH, wig

START = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
DOMAINS = ("alpha-wigs.example", "beta-hair.example", "gamma-studio.example")
SETTINGS = LlmSettings(max_retries=0)

HOME = """<html><head><title>{name}</title></head><body>
<nav><a href="/about">About us</a> <a href="/brands">Our brands</a></nav>
<main><h1>{name}</h1><p>We fit human hair wigs. Private fittings for clients with hair loss,
custom colour and cut, and aftercare for every piece we sell in our studio.</p></main>
</body></html>"""
ABOUT = """<html><body><main><h1>About</h1><p>Member of the AHLC since 2019. Our stylists
train every year and work with dermatologists in the city.</p></main></body></html>"""
BRANDS = """<html><body><main><h1>Brands</h1><p>Jon Renau wigs and toppers in stock, fitted
in the studio by appointment, with colour matching included.</p></main></body></html>"""


def site_routes(domain: str, name: str | None = None) -> dict[str, httpx.Response]:
    base = f"https://{domain}"
    return {
        f"{base}/": html(HOME.format(name=name or domain)),
        f"{base}/about": html(ABOUT),
        f"{base}/brands": html(BRANDS),
    }


def web(*domains: str) -> FakeWeb:
    routes: dict[str, Any] = {}
    for domain in domains:
        routes |= site_routes(domain)
    return FakeWeb(routes)


def answer_for(domain: str) -> dict[str, Any]:
    """ANSWER with evidence URLs on `domain`."""
    answer = deepcopy(ANSWER)
    text = json.dumps(answer).replace("shop.example", domain)
    loaded: dict[str, Any] = json.loads(text)
    return loaded


Scripted = httpx2.Response | Exception


@dataclass
class FakeOpenAI:
    """Answers every LLM request with `answer_for` the domain in the input, or with the next item
    of that domain's list in `scripts`, else of `script` (an httpx2 response, or an exception to
    raise). Safe for the workers of a parallel run; per-domain scripts do not depend on the order
    in which domains are researched."""

    script: list[Scripted] = field(default_factory=list)
    scripts: dict[str, list[Scripted]] = field(default_factory=dict)
    requests: list[httpx2.Request] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=lambda: usage_json(6000, 900, 0, 400))
    lock: threading.Lock = field(default_factory=threading.Lock)

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        with self.lock:
            self.requests.append(request)
            if body.get("input") == "Reply with OK.":
                return httpx2.Response(
                    200,
                    json=reply(text="OK", usage=usage_json(10, 2, 0, 0)),
                    headers={
                        "x-ratelimit-limit-requests": "500",
                        "x-ratelimit-limit-tokens": "1000",
                    },
                )
            domain = body["input"].split("\n", 1)[0].removeprefix("Domain being researched: ")
            queue = self.scripts.get(domain) or self.script
            item = queue.pop(0) if queue else None
        if isinstance(item, Exception):
            raise item
        if item is not None:
            return item
        return httpx2.Response(
            200, json=reply(text=json.dumps(answer_for(domain)), usage=self.usage)
        )

    @property
    def llm_calls(self) -> int:
        return sum(1 for r in self.requests if json.loads(r.content)["input"] != "Reply with OK.")

    def provider(self) -> OpenAIProvider:
        return OpenAIProvider(client(self.handle))


@dataclass
class Clock:
    """Wall time for the run: moves only when told to."""

    now: datetime = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, days: float) -> None:
        self.now += timedelta(days=days)


def research_order(domains: list[str] | tuple[str, ...]) -> list[str]:
    """The order in which a run starts researching `domains` (sorted, then the fixed shuffle)."""
    ordered = sorted(domains)
    Random(ORDER_SEED).shuffle(ordered)  # noqa: S311 - the run's fixed order
    return ordered


def migrated_store(path: Path | str = ":memory:") -> SqliteStore:
    store = SqliteStore(path)
    store.migrate()
    return store


def make_run(
    store: SqliteStore,
    fetcher: Fetcher,
    pricing: Pricing,
    clock: Clock,
    provider: OpenAIProvider | None = None,
    budget_usd: float | None = 1.0,
    **kwargs: Any,
) -> ResearchRun:
    return ResearchRun(
        wig(),
        WIG_PATH.parent,
        store,
        fetcher,
        SETTINGS,
        pricing,
        provider=provider,
        budget=Budget(budget_usd) if provider is not None and budget_usd is not None else None,
        now=clock,
        rng=Random(7),  # noqa: S311 - fixed seed for repeatable expiry dates
        sleep=lambda seconds: None,
        **{"workers": 1} | kwargs,
    )
