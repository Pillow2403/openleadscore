import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from fetch_support import Clock, FakeWeb, html, raises, redirect
from openleadscore.core.errors import BlockedError, NotFoundError, TransientError
from openleadscore.enrich.fit.fetch import http
from openleadscore.enrich.fit.fetch.http import (
    MAX_PAGE_BYTES,
    ROBOTS_AGENT,
    USER_AGENT,
    Fetcher,
    Response,
    classify_error,
)
from openleadscore.enrich.fit.fetch.limiter import HostLimiter

HOME = "https://shop.example/"
ROBOTS = "https://shop.example/robots.txt"
PAGE = "<html><body><p>Wig studio</p></body></html>"


def test_honest_user_agent_on_every_request() -> None:
    web = FakeWeb({HOME: html(PAGE)})
    web.fetcher().fetch(HOME, "shop.example")
    agents = {request.headers["user-agent"] for request in web.requests}
    assert agents == {USER_AGENT}
    assert USER_AGENT.startswith(f"{ROBOTS_AGENT}/") and "github.com" in USER_AGENT
    assert "Mozilla" not in USER_AGENT


def test_page_is_fetched_after_robots_txt() -> None:
    web = FakeWeb({HOME: html(PAGE)})
    page = web.fetcher().fetch(HOME, "shop.example")
    assert web.urls == [ROBOTS, HOME]
    assert (page.status, page.final_url, page.problem, page.error) == (200, HOME, None, None)
    assert "Wig studio" in page.html and not page.other_domain


def test_robots_txt_disallow_blocks_the_page() -> None:
    robots = f"User-agent: {ROBOTS_AGENT}\nDisallow: /\n"
    web = FakeWeb({ROBOTS: httpx.Response(200, text=robots), HOME: html(PAGE)})
    page = web.fetcher().fetch(HOME, "shop.example")
    assert web.urls == [ROBOTS]
    assert (page.problem, page.detail) == ("robots_disallow", ROBOTS)
    assert isinstance(page.error, BlockedError)


def test_robots_txt_for_other_agents_does_not_block() -> None:
    robots = "User-agent: OtherBot\nDisallow: /\n"
    web = FakeWeb({ROBOTS: httpx.Response(200, text=robots), HOME: html(PAGE)})
    assert web.fetcher().fetch(HOME, "shop.example").problem is None


@pytest.mark.parametrize("status", [401, 403, 404, 410])
def test_robots_txt_4xx_allows_everything(status: int) -> None:
    web = FakeWeb({ROBOTS: httpx.Response(status), HOME: html(PAGE)})
    assert web.fetcher().fetch(HOME, "shop.example").problem is None


def test_robots_txt_5xx_is_unreachable() -> None:
    web = FakeWeb({ROBOTS: httpx.Response(503), HOME: html(PAGE)})
    fetcher = web.fetcher()
    page = fetcher.fetch(HOME, "shop.example")
    assert (page.problem, page.detail) == ("robots_unreachable", f"{ROBOTS} http_503")
    assert isinstance(page.error, TransientError)
    assert fetcher.robots(HOME).responded


def test_robots_txt_network_error_is_unreachable_without_answer() -> None:
    web = FakeWeb({ROBOTS: raises(httpx.ConnectError, "connection refused"), HOME: html(PAGE)})
    fetcher = web.fetcher()
    page = fetcher.fetch(HOME, "shop.example")
    assert (page.problem, page.detail) == ("robots_unreachable", f"{ROBOTS} connection_error")
    assert not fetcher.robots(HOME).responded


def test_robots_txt_redirect_loop_counts_as_an_answer() -> None:
    web = FakeWeb({ROBOTS: redirect(ROBOTS)})
    fetcher = web.fetcher()
    assert fetcher.fetch(HOME, "shop.example").problem == "robots_unreachable"
    assert fetcher.robots(HOME).responded


def test_robots_txt_is_read_once_per_host() -> None:
    web = FakeWeb({HOME: html(PAGE), HOME + "about": html(PAGE)})
    fetcher = web.fetcher()
    fetcher.fetch(HOME, "shop.example")
    fetcher.fetch(HOME + "about", "shop.example")
    assert web.urls.count(ROBOTS) == 1


def test_robots_txt_is_followed_through_redirects() -> None:
    target = "https://cdn.shop.example/robots.txt"
    robots = "User-agent: *\nDisallow: /private\n"
    web = FakeWeb(
        {ROBOTS: redirect(target), target: httpx.Response(200, text=robots), HOME: html(PAGE)}
    )
    fetcher = web.fetcher()
    assert fetcher.fetch(HOME + "private/x", "shop.example").problem == "robots_disallow"
    assert fetcher.fetch(HOME, "shop.example").problem is None


def test_unknown_host_is_not_requested() -> None:
    web = FakeWeb({HOME: html(PAGE)}, hosts=set())
    page = web.fetcher().fetch(HOME, "shop.example")
    assert web.requests == []
    assert page.problem == "dns" and isinstance(page.error, NotFoundError)


def test_dns_is_looked_up_once_per_host() -> None:
    looked_up: list[str] = []
    web = FakeWeb({HOME: html(PAGE)})

    def resolver(host: str, port: int) -> object:
        looked_up.append(host)
        return [("fictional", port)]

    fetcher = web.fetcher()
    fetcher.resolver = resolver
    fetcher.fetch(HOME, "shop.example")
    fetcher.fetch(HOME, "shop.example")
    assert looked_up == ["shop.example"]


def test_redirects_are_followed_by_hand() -> None:
    web = FakeWeb(
        {
            HOME: redirect("/en/", 302),
            HOME + "en/": redirect("https://www.shop.example/en/", 308),
            "https://www.shop.example/en/": html(PAGE),
        }
    )
    page = web.fetcher().fetch(HOME, "shop.example")
    assert page.final_url == "https://www.shop.example/en/"
    assert page.status == 200 and not page.other_domain


def test_redirect_to_another_domain_is_marked() -> None:
    web = FakeWeb(
        {HOME: redirect("https://newshop.example/"), "https://newshop.example/": html(PAGE)}
    )
    page = web.fetcher().fetch(HOME, "shop.example")
    assert page.other_domain and page.final_url == "https://newshop.example/"


def test_too_many_redirects() -> None:
    routes = {f"{HOME}{i}": redirect(f"{HOME}{i + 1}") for i in range(10)}
    web = FakeWeb(dict(routes))
    page = web.fetcher().fetch(f"{HOME}0", "shop.example")
    assert (page.problem, page.detail) == ("too_many_redirects", f"{HOME}0 too_many_redirects")
    assert web.urls.count(ROBOTS) == 1 and len(web.urls) == 1 + 6


def test_redirect_without_location_is_an_http_problem() -> None:
    web = FakeWeb({HOME: httpx.Response(301)})
    page = web.fetcher().fetch(HOME, "shop.example")
    assert (page.status, page.problem, page.detail) == (301, "http_301", f"{HOME} http_301")


def test_body_is_cut_at_the_size_cap() -> None:
    body = "<p>" + "w" * (MAX_PAGE_BYTES + 100_000) + "</p>"
    web = FakeWeb({HOME: html(body)})
    page = web.fetcher().fetch(HOME, "shop.example")
    assert len(page.html) == MAX_PAGE_BYTES
    assert page.problem is None


def test_read_timeout() -> None:
    web = FakeWeb({HOME: raises(httpx.ReadTimeout)})
    fetcher = web.fetcher()
    page = fetcher.fetch(HOME, "shop.example")
    assert (page.problem, page.detail) == ("timeout", f"{HOME} timeout")
    assert isinstance(page.error, TransientError)
    assert fetcher.calls[-1].error == "timeout" and fetcher.calls[-1].status is None


def test_total_deadline_against_trickling_servers() -> None:
    body = b"x" * (3 * 65_536)
    web = FakeWeb({HOME: httpx.Response(200, content=body)}, clock=Clock(tick=11.0))
    assert web.fetcher().fetch(HOME, "shop.example").problem == "timeout"


def test_non_html_page_has_no_html() -> None:
    web = FakeWeb(
        {HOME: httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})}
    )
    page = web.fetcher().fetch(HOME, "shop.example")
    assert page.status == 200 and page.html == ""


def test_missing_charset_is_detected_not_latin_1() -> None:
    body = "<p>Perücke</p>".encode()
    web = FakeWeb({HOME: httpx.Response(200, content=body, headers={"content-type": "text/html"})})
    assert web.fetcher().fetch(HOME, "shop.example").html == "<p>Perücke</p>"


def test_blocked_page_is_typed() -> None:
    web = FakeWeb({HOME: html("<p>Access denied</p>", status=403)})
    page = web.fetcher().fetch(HOME, "shop.example")
    assert page.problem == "blocked" and isinstance(page.error, BlockedError)


def test_one_request_per_second_per_host_including_robots() -> None:
    web = FakeWeb({HOME: html(PAGE), HOME + "a": html(PAGE), "https://other.example/": html(PAGE)})
    fetcher = web.fetcher()
    fetcher.fetch(HOME, "shop.example")
    fetcher.fetch(HOME + "a", "shop.example")
    fetcher.fetch("https://other.example/", "other.example")
    assert web.clock.slept == [1.0, 1.0, 1.0]


def test_limiter_is_shared_between_fetchers() -> None:
    web = FakeWeb({HOME: html(PAGE)})
    limiter = HostLimiter(clock=web.clock)
    first, second = web.fetcher(), web.fetcher()
    first.limiter = second.limiter = limiter
    first.fetch(HOME, "shop.example")
    second.fetch(HOME, "shop.example")
    assert web.clock.slept == [1.0, 1.0, 1.0]


def test_spawned_fetchers_share_client_limiter_dns_and_robots_but_not_calls() -> None:
    other = "https://shop.example/a"
    web = FakeWeb({HOME: html(PAGE), other: html(PAGE)})
    looked_up: list[str] = []

    def resolve(host: str, port: int) -> object:
        looked_up.append(host)
        return web.resolve(host, port)

    root = web.fetcher()
    root.resolver = resolve
    first, second = root.spawn(), root.spawn()
    assert first.client is root.client and first.limiter is root.limiter
    first.fetch(HOME, "shop.example")
    second.fetch(other, "shop.example")
    assert web.urls == [ROBOTS, HOME, other] and looked_up == ["shop.example"]
    assert [c.url for c in first.calls] == [ROBOTS, HOME]
    assert [c.url for c in second.calls] == [other] and root.calls == []
    assert web.clock.slept == [1.0, 1.0]


def test_calls_are_recorded() -> None:
    web = FakeWeb({HOME: html(PAGE)})
    fetcher = web.fetcher()
    fetcher.fetch(HOME, "shop.example")
    assert [(c.url, c.status, c.error) for c in fetcher.calls] == [
        (ROBOTS, 404, None),
        (HOME, 200, None),
    ]


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (httpx.ConnectTimeout("t"), "timeout"),
        (
            httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"),
            "ssl_error",
        ),
        (httpx.ConnectError("[Errno 8] nodename nor servname provided"), "dns"),
        (httpx.ConnectError("[Errno 61] Connection refused"), "connection_error"),
        (httpx.ReadError("reset"), "connection_error"),
        (httpx.RemoteProtocolError("bad"), "connection_error"),
        (httpx.UnsupportedProtocol("ftp"), "other_error"),
        (httpx.InvalidURL("bad"), "other_error"),
    ],
)
def test_classify_error(error: Exception, code: str) -> None:
    assert classify_error(error) == code


def test_redirect_location_only_for_redirect_statuses() -> None:
    headers = httpx.Headers({"location": "/x"})
    assert Response(302, headers, b"").location == "/x"
    assert Response(200, headers, b"").location is None
    assert Response(301, httpx.Headers({"location": ""}), b"").location is None


def test_default_fetcher_can_be_built_and_closed() -> None:
    fetcher = Fetcher()
    assert fetcher.client.headers["user-agent"] == USER_AGENT
    fetcher.close()
    assert fetcher.client.is_closed


def test_homepage_tries_variants_after_network_errors() -> None:
    web = FakeWeb(
        {
            "https://shop.example/robots.txt": raises(httpx.ConnectError, "refused"),
            "https://www.shop.example/": raises(httpx.ConnectError, "refused"),
            "http://shop.example/": html(PAGE),
        }
    )
    page = web.fetcher().homepage("shop.example")
    assert page.url == "http://shop.example/" and page.status == 200


def test_homepage_stops_at_an_http_answer() -> None:
    web = FakeWeb({HOME: httpx.Response(500)})
    page = web.fetcher().homepage("shop.example")
    assert page.url == HOME and page.problem == "http_500"
    assert "https://www.shop.example/" not in web.urls


def test_homepage_stops_at_robots_disallow() -> None:
    web = FakeWeb({ROBOTS: httpx.Response(200, text="User-agent: *\nDisallow: /\n")})
    page = web.fetcher().homepage("shop.example")
    assert page.problem == "robots_disallow" and len(web.urls) == 1


def test_homepage_stops_when_robots_txt_answers_5xx() -> None:
    web = FakeWeb({ROBOTS: httpx.Response(502)})
    page = web.fetcher().homepage("shop.example")
    assert page.problem == "robots_unreachable" and web.urls == [ROBOTS]


def test_homepage_unknown_domain_tries_every_variant() -> None:
    web = FakeWeb(hosts=set())
    page = web.fetcher().homepage("shop.example")
    assert page.url == "http://shop.example/" and page.problem == "dns"


def test_a_redirect_to_a_challenge_page_is_blocked_with_its_reason() -> None:
    challenge = f"{HOME}on/demandware.store/Sites-X-Site/default/PX-Show?url=x"
    web = FakeWeb({HOME: redirect(challenge), challenge: html("<p>Wig studio</p>")})
    page = web.fetcher().fetch(HOME, "shop.example")
    assert isinstance(page.error, BlockedError)
    assert page.detail == f"{challenge} http_200 anti_bot perimeterx: url 'px-show'"


def test_hung_lookups_never_delay_the_lookups_of_other_hosts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R-12: more dead domains than the original system's 8 DNS threads, looked up at once, then a
    live one. Each dead lookup hangs (as getaddrinfo does for about 30 seconds) and gets False when
    its own time limit ends; the live host still resolves."""
    monkeypatch.setattr(http, "DNS_TIMEOUT_SECONDS", 0.2)
    release = threading.Event()

    def resolver(host: str, port: int) -> object:
        if host.startswith("dead"):
            release.wait(10)
            return [("fictional", port)]
        if host == "gone.example":
            raise OSError("[Errno 8] nodename nor servname provided, or not known")
        return [("fictional", port)]

    fetcher = FakeWeb({}).fetcher()
    fetcher.resolver = resolver
    try:
        dead = [f"dead{n}.example" for n in range(10)]
        with ThreadPoolExecutor(len(dead)) as pool:
            assert list(pool.map(fetcher.resolves, dead)) == [False] * len(dead)
        started = time.monotonic()
        assert fetcher.resolves("live.example") is True
        assert time.monotonic() - started < 0.2
        assert fetcher.resolves("gone.example") is False
    finally:
        release.set()
