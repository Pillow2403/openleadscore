"""A mixed fictional world for parallel research tests: hundreds of `.example` domains whose
outcomes depend only on the domain, never on the order in which they are researched."""

import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from random import Random
from typing import Any

import httpx
import httpx2

from fetch_support import FakeWeb, html, raises, redirect
from llm_support import PRICING, reply, usage_json
from openleadscore.enrich.fit.fetch.http import Fetcher
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.enrich.fit.research.run import RunSummary
from research_support import Clock, FakeOpenAI, make_run, migrated_store, site_routes

KINDS = (
    "ok",
    "llm_one_transient",
    "llm_refusal",
    "fetch_timeout",
    "dns",
    "blocked",
    "near_empty",
    "anti_bot",
    "redirect",
    "cached",
    "recent_failure",
    "reused",
    "competitor",
    "redirect_competitor",
    "redirect_platform",
    "platform",
    "personal_email",
)
COMPETITORS = ("hairclub.com", "bosley.com", "aderans.com", "jonrenau.com")
"""Names from the ruleset's competitor list: such domains are never fetched, and the redirect
targets below are served by the fake web, so nothing reaches the network."""
MAX_API_ERROR_DOMAINS = 4
"""Fewer than the streak that stops a run, so any finishing order gives the same outcomes."""


@dataclass
class World:
    domains: list[str]
    kinds: dict[str, str]
    web: FakeWeb
    scripts: dict[str, list[httpx2.Response | Exception]]
    jitter: Random
    clock: Clock = field(default_factory=Clock)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def leads(self) -> list[DomainInput]:
        return [DomainInput(d, "United States") for d in self.domains]

    def ai(self) -> FakeOpenAI:
        return FakeOpenAI(scripts={d: list(s) for d, s in self.scripts.items()})

    def slow_handle(self, request: httpx.Request) -> httpx.Response:
        """The fake web with a random delay of up to 1 ms, so domains finish in varied orders."""
        with self.lock:
            delay = self.jitter.random() / 1000
        time.sleep(delay)
        return self.web.handle(request)


def _error() -> httpx2.Response:
    return httpx2.Response(500, json={})


def _refusal() -> httpx2.Response:
    return httpx2.Response(200, json=reply(refusal=True, usage=usage_json()))


def build_world(seed: int, size: int = 300) -> World:
    rng = Random(seed)  # noqa: S311 - a repeatable fictional world
    kinds: dict[str, str] = {}
    for n in range(size):
        kind = rng.choice(KINDS)
        name = f"d{n:03d}-{rng.randrange(10**6):06d}"
        suffix = {
            "competitor": rng.choice(COMPETITORS),
            "platform": "facebook.com",
            "personal_email": "rr.com",  # an internet provider: its subdomains are personal too
        }.get(kind, "example")
        kinds[f"{name}.{suffix}"] = kind
    domains = list(kinds)
    researched = [d for d in domains if d.endswith(".example")]
    for domain in rng.sample(researched, MAX_API_ERROR_DOMAINS):
        kinds[domain] = "llm_api_error"
    routes: dict[str, Any] = {}
    dead: set[str] = set()
    scripts: dict[str, list[httpx2.Response | Exception]] = {}
    for domain, kind in kinds.items():
        home = f"https://{domain}/"
        routes |= site_routes(domain)
        if kind == "fetch_timeout":
            for variant in (home, f"https://www.{domain}/", f"http://{domain}/"):
                routes[variant] = raises(httpx.ReadTimeout)
        elif kind == "dns":
            dead.add(domain)
        elif kind == "blocked":
            routes[home] = html("<p>Access denied</p>", status=403)
        elif kind == "near_empty":
            routes[home] = html("<p>Hi</p>")
        elif kind == "anti_bot":
            routes[home] = html("<p>Access to this page has been denied.</p>")
        elif kind == "redirect":
            target = f"new-{domain}"
            routes[home] = redirect(f"https://{target}/")
            routes |= site_routes(target, name=domain)
        elif kind == "redirect_competitor":
            target = f"https://www.{rng.choice(COMPETITORS)}/"
            routes[home] = redirect(target)
            routes[target] = html("<p>Our own wig brand</p>")
        elif kind == "redirect_platform":
            target = f"https://m.facebook.com/{domain}"
            routes[home] = redirect(target)
            routes[target] = html("<p>A page on a social network</p>")
        elif kind == "llm_one_transient":
            scripts[domain] = [_error()]
        elif kind == "llm_refusal":
            scripts[domain] = [_refusal()] * 3
        elif kind == "llm_api_error":
            scripts[domain] = [_error()] * 3
    web = FakeWeb(routes)
    web.hosts = {h for d in domains for h in (d, f"www.{d}", f"new-{d}") if d not in dead}
    web.hosts |= {f"www.{c}" for c in COMPETITORS} | {"m.facebook.com"}
    return World(domains, kinds, web, scripts, Random(seed + 1))  # noqa: S311


def prepared_store(world: World, path: Path) -> None:
    """A database where `cached` domains have a fresh result, `recent_failure` domains a fresh
    failure and `reused` domains an expired result of the same website (sequential runs)."""
    store = migrated_store(path)
    reused = [DomainInput(d, "US") for d, k in world.kinds.items() if k == "reused"]
    make_run(store, world.web.fetcher(), PRICING, world.clock, world.ai().provider()).run(reused)
    world.clock.advance(200)
    cached = [DomainInput(d, "US") for d, k in world.kinds.items() if k == "cached"]
    make_run(store, world.web.fetcher(), PRICING, world.clock, world.ai().provider()).run(cached)
    failing = [d for d, k in world.kinds.items() if k == "recent_failure"]
    saved = {d: world.web.routes[f"https://{d}/"] for d in failing}
    for domain in failing:
        world.web.routes[f"https://{domain}/"] = html("<p>Hi</p>")
    make_run(store, world.web.fetcher(), PRICING, world.clock, world.ai().provider()).run(
        [DomainInput(d, "US") for d in failing]
    )
    world.web.routes |= {f"https://{d}/": r for d, r in saved.items()}
    world.web.requests.clear()
    store.close()


def research(
    world: World, db: Path, workers: int, budget_usd: float = 100.0, **kwargs: Any
) -> RunSummary:
    """One live run of the whole world on a copy of the prepared database at `db`."""
    copy = db.with_name(f"{db.stem}-{workers}-{time.monotonic_ns()}.sqlite")
    shutil.copy(db, copy)
    store = migrated_store(copy)
    fetcher = Fetcher(
        httpx.MockTransport(world.slow_handle),
        resolver=world.web.resolve,
        sleep=world.web.clock.sleep,
        clock=world.web.clock,
    )
    run = make_run(
        store,
        fetcher,
        PRICING,
        world.clock,
        world.ai().provider(),
        budget_usd=budget_usd,
        workers=workers,
        **kwargs,
    )
    try:
        return run.run(world.leads())
    finally:
        fetcher.close()
        store.close()


Key = tuple[object, ...]


def per_domain(summary: RunSummary) -> dict[str, Key]:
    """What must not depend on the number of workers: status, problem, every fit value with its
    votes, the calls and their cost."""
    return {
        o.domain: (
            o.status,
            o.problem,
            o.blocked_by,
            tuple((r.field, r.status, r.value, r.votes) for r in o.results),
            len(o.runs),
            round(o.cost_usd, 12),
            o.unanimous,
        )
        for o in summary.outcomes
    }


def differences(one: RunSummary, many: RunSummary) -> list[str]:
    """Every difference between a run with one worker and one with several (empty: equal)."""
    found = [
        f"{domain}: {a} != {b}"
        for domain, a, b in (
            (d, per_domain(one).get(d), per_domain(many).get(d))
            for d in sorted(set(per_domain(one)) | set(per_domain(many)))
        )
        if a != b
    ]
    if [o.domain for o in one.outcomes] != [o.domain for o in many.outcomes]:
        found.append("outcome order differs")
    if (one.status, one.note, one.pending) != (many.status, many.note, many.pending):
        found.append(f"run: {(one.status, one.note)} != {(many.status, many.note)}")
    if round(one.spent_usd, 9) != round(many.spent_usd, 9):
        found.append(f"spent {one.spent_usd} != {many.spent_usd}")
    return found
