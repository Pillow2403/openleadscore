"""A fictional web for fetch tests: no request leaves the process."""

from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

from openleadscore.enrich.fit.fetch.http import Fetcher

Route = httpx.Response | Callable[[httpx.Request], httpx.Response]


def html(body: str, status: int = 200, charset: str = "utf-8") -> httpx.Response:
    return httpx.Response(
        status,
        content=body.encode(charset),
        headers={"content-type": f"text/html; charset={charset}"},
    )


def redirect(location: str, status: int = 301) -> httpx.Response:
    return httpx.Response(status, headers={"location": location})


def raises(error: type[httpx.TransportError], message: str = "boom") -> Route:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error(message, request=request)

    return handler


@dataclass
class Clock:
    """Monotonic time that only moves when slept on, or by `tick` per reading."""

    now: float = 1000.0
    tick: float = 0.0
    slept: list[float] = field(default_factory=list)

    def __call__(self) -> float:
        self.now += self.tick
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@dataclass
class FakeWeb:
    """URL -> response. A missing robots.txt answers 404; any other missing URL answers 404."""

    routes: dict[str, Route] = field(default_factory=dict)
    hosts: set[str] | None = None
    """Hosts that resolve; None means every host."""
    requests: list[httpx.Request] = field(default_factory=list)
    clock: Clock = field(default_factory=Clock)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        route = self.routes.get(str(request.url))
        if route is None:
            return httpx.Response(404)
        return route(request) if callable(route) else route

    def resolve(self, host: str, port: int) -> object:
        if self.hosts is not None and host not in self.hosts:
            raise OSError("nodename nor servname provided")
        return [("fictional", port)]

    def fetcher(self) -> Fetcher:
        return Fetcher(
            httpx.MockTransport(self.handle),
            resolver=self.resolve,
            sleep=self.clock.sleep,
            clock=self.clock,
        )

    @property
    def urls(self) -> list[str]:
        return [str(request.url) for request in self.requests]
