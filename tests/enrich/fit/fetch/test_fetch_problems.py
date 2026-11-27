import pytest

from openleadscore.core.errors import BlockedError, NotFoundError, TransientError
from openleadscore.enrich.fit.fetch.problems import block_kind, fetch_error, page_problem

PAGE = "<html><body>Wig studio, open daily.</body></html>"


def code(status: int, html: str) -> str | None:
    found = page_problem(status, html)
    return found.code if found else None


@pytest.mark.parametrize("status", [202, 401, 403, 429])
def test_blocked_statuses(status: int) -> None:
    assert code(status, PAGE) == "blocked"


@pytest.mark.parametrize("status", [404, 500, 301])
def test_other_statuses(status: int) -> None:
    assert code(status, PAGE) == f"http_{status}"


def test_usable_page() -> None:
    assert code(200, PAGE) is None


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Checking your browser before accessing", "blocked"),
        ("This Domain Is For Sale", "parked"),
        ("Welcome to nginx!", "hosting_default"),
    ],
)
def test_short_pages_with_signs_are_unusable(text: str, problem: str) -> None:
    assert code(200, f"<p>{text}</p>") == problem


def test_long_page_with_a_sign_is_usable() -> None:
    assert code(200, "<p>under construction</p>" + "x" * 20_000) is None


def test_sign_beyond_the_scanned_start_is_ignored() -> None:
    assert code(200, "x" * 200_000 + "under construction") is None


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("timeout", TransientError),
        ("connection_error", TransientError),
        ("ssl_error", TransientError),
        ("too_many_redirects", TransientError),
        ("other_error", TransientError),
        ("robots_unreachable", TransientError),
        ("http_503", TransientError),
        ("blocked", BlockedError),
        ("robots_disallow", BlockedError),
        ("dns", NotFoundError),
        ("http_404", NotFoundError),
        ("http_5", NotFoundError),
        ("parked", NotFoundError),
        ("hosting_default", NotFoundError),
        ("near_empty", NotFoundError),
        ("redirect_to_platform", NotFoundError),
    ],
)
def test_fetch_error_types(code: str, kind: type) -> None:
    error = fetch_error(code, "detail")
    assert type(error) is kind
    assert (error.code, error.detail) == (code, "detail")


def test_a_blocked_page_sign_gives_its_reason() -> None:
    found = page_problem(200, "<p>Checking your browser before accessing</p>")
    assert found is not None
    assert found.reason == "anti_bot generic: html 'checking your browser'"


@pytest.mark.parametrize(
    ("problem", "detail", "kind"),
    [
        ("robots_disallow", "https://shop.example/robots.txt", "robots"),
        ("blocked", "https://shop.example/ http_403", "http"),
        ("blocked", None, "http"),
        (
            "blocked",
            "https://shop.example/ http_200 anti_bot cloudflare: html '_cf_chl_opt'",
            "anti_bot",
        ),
        ("near_empty", "shop.example", None),
    ],
)
def test_block_kind(problem: str, detail: str | None, kind: str | None) -> None:
    assert block_kind(problem, detail) == kind
