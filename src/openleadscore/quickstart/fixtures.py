"""Fixture web and LLM for the offline quickstart (BL-066). Results are illustrative.

`FixtureWeb` serves fictional HTML files from a directory (`sites/<domain>/index.html` for `/`,
`sites/<domain>/<name>.html` for `/<name>`) to the real `Fetcher`, with a resolver that knows only
those domains and a clock that never waits. `FixtureProvider` answers each LLM request with the
next recorded answer of its domain (`answers/<domain>.json`, a list with one answer per run).
Both serve `.example` domains only (RFC 2606: they can never be real websites), and only
`ols quickstart` builds them: `ols research` and `ols score` have no way to use them.
"""

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from openleadscore.enrich.fit.fetch.http import Fetcher
from openleadscore.enrich.fit.fetch.limiter import HostLimiter
from openleadscore.enrich.fit.llm.provider import (
    LlmRequest,
    LlmResponse,
    LlmResponseError,
    ProbeResponse,
    Usage,
)

WARNING = "offline fixtures, results are illustrative"
FIXTURE_SUFFIX = ".example"
MODEL_SUFFIX = "-offline-fixture"
"""Added to the model name of every fixture answer, so a stored result shows where it came from."""


DOMAIN_PREFIX = "Domain being researched: "
"""The first line of every model input (`fetch/content.py`)."""


class FixtureError(ValueError):
    """The fixture directory is missing a file or names a domain that is not `.example`."""


def _fixture_domain(name: str) -> str:
    if not name.endswith(FIXTURE_SUFFIX):
        raise FixtureError(f"fixture domain {name!r} is not a {FIXTURE_SUFFIX} domain")
    return name


@dataclass
class _Clock:
    """Monotonic seconds that move only when `sleep` is called: per-host waits take no time."""

    now: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        with self.lock:
            self.now += seconds


@dataclass
class FixtureWeb:
    """The fictional websites in `sites/`."""

    root: Path
    clock: _Clock = field(default_factory=_Clock)

    def __post_init__(self) -> None:
        if not self.root.is_dir():
            raise FixtureError(f"{self.root}: no fixture websites directory")
        self.domains = frozenset(_fixture_domain(p.name) for p in self.root.iterdir() if p.is_dir())

    def handle(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host not in self.domains:
            return httpx.Response(404)
        path = request.url.path.strip("/")
        page = self.root / host / f"{path or 'index'}.html"
        if path == "robots.txt" or "/" in path or ".." in path or not page.is_file():
            return httpx.Response(404)
        return httpx.Response(
            200,
            content=page.read_bytes(),
            headers={"Content-Type": "text/html; charset=utf-8"},
        )

    def resolve(self, host: str, port: int) -> object:
        if host not in self.domains:
            raise OSError("not a fixture domain")
        return [("fixture", port)]

    def fetcher(self) -> Fetcher:
        return Fetcher(
            httpx.MockTransport(self.handle),
            limiter=HostLimiter(clock=self.clock),
            resolver=self.resolve,
            sleep=self.clock.sleep,
            clock=self.clock,
        )


@dataclass
class FixtureProvider:
    """Recorded LLM answers in `answers/`: each request gets the next answer of its domain."""

    root: Path
    _answers: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    _next: dict[str, int] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        if not self.root.is_dir():
            raise FixtureError(f"{self.root}: no recorded answers directory")
        for path in sorted(self.root.glob("*.json")):
            answers = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(answers, list) or not answers:
                raise FixtureError(f"{path}: must be a list of recorded answers, one per run")
            self._answers[_fixture_domain(path.stem)] = answers

    def complete(self, request: LlmRequest) -> LlmResponse:
        first = request.user_input.split("\n", 1)[0]
        domain = first.removeprefix(DOMAIN_PREFIX)
        with self._lock:
            answers = self._answers.get(domain)
            if answers is None:
                raise LlmResponseError("fixture_missing", f"no recorded answer for {domain}")
            number = self._next.get(domain, 0)
            self._next[domain] = number + 1
        answer = answers[number % len(answers)]
        return LlmResponse(
            parsed=request.response_model.model_validate(answer),
            served_model=request.model + MODEL_SUFFIX,
            service_tier=request.service_tier,
            usage=Usage(),
        )

    def probe(self, model: str, max_output_tokens: int) -> ProbeResponse:
        return ProbeResponse(model + MODEL_SUFFIX, None, Usage(), None, None)
