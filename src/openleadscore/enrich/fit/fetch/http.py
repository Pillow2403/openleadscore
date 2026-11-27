"""Polite page downloads over HTTP.

- An honest User-Agent naming the project and its repository; robots.txt is obeyed (RFC 9309).
  No browser imitation, no IP rotation, no way around a block.
- At most one request per second per host, redirects and robots.txt included. A parallel run
  gives each domain its own fetcher (`spawn`) that shares the HTTP client, the `HostLimiter` and
  the DNS and robots.txt caches with the others.
- DNS is looked up once per host, with a time limit (a dead domain can hang for 30 seconds).
  Each lookup has its own thread, so a hung lookup never delays the lookups of other hosts.
- Connect and read timeouts, a total deadline per URL (against servers that trickle bytes) and a
  size cap. Redirects are followed by hand, at most MAX_REDIRECTS. No JavaScript, no retries.
- Every request is recorded (`calls`) for the research log.

Tests inject an `httpx.MockTransport` and a fake resolver, clock and sleep: nothing goes on the
network.
"""

import copy
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

from openleadscore import __version__
from openleadscore.core.errors import PipelineError
from openleadscore.enrich.fit.fetch.decode import decode_body, is_html
from openleadscore.enrich.fit.fetch.limiter import HostLimiter
from openleadscore.enrich.fit.fetch.once import OnceCache
from openleadscore.enrich.fit.fetch.problems import fetch_error, page_problem
from openleadscore.enrich.fit.fetch.robots import Robots, parse_robots
from openleadscore.enrich.fit.fetch.urls import same_site

PROJECT_URL = "https://github.com/Pillow2403/openleadscore"
ROBOTS_AGENT = "openleadscore"
"""The name matched against `User-agent` lines in robots.txt."""
USER_AGENT = f"{ROBOTS_AGENT}/{__version__} (+{PROJECT_URL}; respects robots.txt)"
CONNECT_TIMEOUT_SECONDS = 10.0
READ_TIMEOUT_SECONDS = 20.0
URL_DEADLINE_SECONDS = 30.0
DNS_TIMEOUT_SECONDS = 5.0
MAX_PAGE_BYTES = 3_000_000
MAX_REDIRECTS = 5
CHUNK_BYTES = 65_536
_DNS_SIGNS = ("NameResolution", "nodename nor servname", "Name or service")

Resolver = Callable[[str, int], object]


class TooManyRedirectsError(Exception):
    """More than MAX_REDIRECTS redirects."""


class DeadlineError(Exception):
    """The download of one URL took longer than URL_DEADLINE_SECONDS in total."""


_REQUEST_ERRORS = (httpx.HTTPError, httpx.InvalidURL, TooManyRedirectsError, DeadlineError)


@dataclass(frozen=True, slots=True)
class Call:
    """One HTTP request, for the research log."""

    url: str
    status: int | None
    duration_ms: int
    error: str | None = None


@dataclass(frozen=True, slots=True)
class Response:
    """A downloaded response: status, headers and the body (cut to MAX_PAGE_BYTES)."""

    status: int
    headers: httpx.Headers
    content: bytes

    @property
    def location(self) -> str | None:
        """The redirect target, for a redirect status with a non-empty Location header."""
        if self.status in (301, 302, 303, 307, 308):
            return self.headers.get("location") or None
        return None


@dataclass(frozen=True, slots=True)
class FetchedPage:
    """The outcome of downloading one page. `problem` is set when the page cannot be used."""

    url: str
    final_url: str = ""
    status: int | None = None
    html: str = ""
    problem: str | None = None
    detail: str | None = None
    other_domain: bool = False

    @property
    def error(self) -> PipelineError | None:
        """The typed error for `problem`."""
        return fetch_error(self.problem, self.detail) if self.problem else None


def classify_error(exc: Exception) -> str:
    """A short problem code for a failed request."""
    if isinstance(exc, (httpx.TimeoutException, DeadlineError)):
        return "timeout"
    if isinstance(exc, TooManyRedirectsError):
        return "too_many_redirects"
    text = repr(exc)
    if isinstance(exc, httpx.ConnectError):
        if "SSL" in text or "CERTIFICATE" in text.upper():
            return "ssl_error"
        return "dns" if any(sign in text for sign in _DNS_SIGNS) else "connection_error"
    if isinstance(exc, (httpx.NetworkError, httpx.RemoteProtocolError)):
        return "connection_error"
    return "other_error"


class Fetcher:
    """Downloads pages for one research run. Per-host limits live in `limiter`."""

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        *,
        limiter: HostLimiter | None = None,
        resolver: Resolver = socket.getaddrinfo,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.client = httpx.Client(
            transport=transport,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*"},
            timeout=httpx.Timeout(READ_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS),
            follow_redirects=False,
        )
        self.limiter = limiter or HostLimiter(clock=clock)
        self.resolver = resolver
        self.sleep = sleep
        self.clock = clock
        self.calls: list[Call] = []
        self._dns: OnceCache[str, bool] = OnceCache()
        self._robots: OnceCache[str, Robots] = OnceCache()

    def spawn(self) -> "Fetcher":
        """A fetcher for one domain of a parallel run: the same HTTP client, limiter, DNS and
        robots.txt caches, and its own call log. Only the first fetcher is closed."""
        child = copy.copy(self)
        child.calls = []
        return child

    def close(self) -> None:
        self.client.close()

    def resolves(self, host: str) -> bool:
        """The host has a DNS entry (looked up once per host, within DNS_TIMEOUT_SECONDS)."""
        return self._dns.get(host, lambda: self._resolve(host))

    def _resolve(self, host: str) -> bool:
        """The lookup runs in a thread of its own, and the time limit starts with it. A lookup
        still hanging after the limit is left to finish in its daemon thread; its answer is not
        used. (The original system's shared pool of 8 threads let hung lookups of dead domains hold
        every thread, so the lookups queued behind them ran out of time: R-12.)"""
        answers: list[bool] = []

        def look_up() -> None:
            try:
                answers.append(bool(self.resolver(host, 443)))
            except OSError:
                answers.append(False)

        thread = threading.Thread(target=look_up, name=f"dns {host}", daemon=True)
        thread.start()
        thread.join(DNS_TIMEOUT_SECONDS)
        return bool(answers) and answers[0]

    def get(self, url: str) -> Response:
        """One GET without following redirects, rate-limited, with a deadline and a size cap."""
        if (wait := self.limiter.reserve(urlsplit(url).hostname or "")) > 0:
            self.sleep(wait)
        started = self.clock()
        try:
            response = self._download(url, started + URL_DEADLINE_SECONDS)
        except _REQUEST_ERRORS as exc:
            self.calls.append(Call(url, None, self._ms(started), classify_error(exc)))
            raise
        self.calls.append(Call(url, response.status, self._ms(started)))
        return response

    def _download(self, url: str, deadline: float) -> Response:
        chunks: list[bytes] = []
        size = 0
        with self.client.stream("GET", url) as response:
            for chunk in response.iter_bytes(CHUNK_BYTES):
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_PAGE_BYTES:
                    break
                if self.clock() > deadline:
                    raise DeadlineError(f"over {URL_DEADLINE_SECONDS}s total")
        content = b"".join(chunks)[:MAX_PAGE_BYTES]
        return Response(response.status_code, response.headers, content)

    def follow(self, url: str) -> tuple[Response, str]:
        """Follow redirects by hand: (last response, last URL)."""
        for _ in range(MAX_REDIRECTS + 1):
            response = self.get(url)
            if response.location is None:
                return response, url
            url = urljoin(url, response.location)
        raise TooManyRedirectsError(f"more than {MAX_REDIRECTS} redirects")

    def robots(self, url: str) -> Robots:
        """The robots.txt of the host of `url` (read once per scheme and host)."""
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        return self._robots.get(base, lambda: self.load_robots(f"{base}/robots.txt"))

    def load_robots(self, robots_url: str) -> Robots:
        """4xx: no robots.txt, everything allowed. 5xx or a network error: unreachable."""
        try:
            response, _ = self.follow(robots_url)
        except _REQUEST_ERRORS as exc:
            reason = classify_error(exc)
            responded = reason == "too_many_redirects"  # the server did answer, as with a 5xx
            return Robots(None, "robots_unreachable", f"{robots_url} {reason}", responded)
        if response.status >= 500:
            return Robots(None, "robots_unreachable", f"{robots_url} http_{response.status}")
        if response.status >= 400:
            return Robots()
        text = decode_body(response.content, response.headers.get("content-type"))
        return parse_robots(text, robots_url)

    def fetch(self, url: str, domain: str) -> FetchedPage:
        """One page of `domain`: DNS, robots.txt, redirects, then the usability check."""
        if not self.resolves(urlsplit(url).hostname or ""):
            return FetchedPage(url, problem="dns")
        try:
            robots = self.robots(url)
            if problem := robots.problem_for(url, ROBOTS_AGENT):
                return FetchedPage(url, problem=problem, detail=robots.detail)
            response, final = self.follow(url)
        except _REQUEST_ERRORS as exc:
            code = classify_error(exc)
            return FetchedPage(url, problem=code, detail=f"{url} {code}")
        content_type = response.headers.get("content-type")
        html = decode_body(response.content, content_type) if is_html(content_type) else ""
        found = page_problem(response.status, html, final)
        detail = f"{final} http_{response.status}"
        if found is not None and found.reason:
            detail += f" {found.reason}"
        return FetchedPage(
            url,
            final_url=final,
            status=response.status,
            html=html,
            problem=found.code if found else None,
            detail=detail if found else None,
            other_domain=not same_site(final, domain),
        )

    def homepage(self, domain: str) -> FetchedPage:
        """The home page: https://domain, then https://www.domain, then http://domain.

        Stops at the first variant with an HTTP answer (from the page or its robots.txt) or an
        explicit robots.txt disallow; network errors move on to the next variant.
        """
        *variants, last = (f"https://{domain}/", f"https://www.{domain}/", f"http://{domain}/")
        for url in variants:
            page = self.fetch(url, domain)
            if page.status is not None or page.problem == "robots_disallow":
                return page
            if page.problem == "robots_unreachable" and self.robots(url).responded:
                return page
        return self.fetch(last, domain)

    def _ms(self, started: float) -> int:
        return int((self.clock() - started) * 1000)
