"""Is a downloaded page usable? Problem codes and the typed error each one maps to."""

from typing import Literal, NamedTuple

from openleadscore.core.errors import BlockedError, NotFoundError, PipelineError, TransientError
from openleadscore.enrich.fit.fetch.antibot import find_anti_bot

BlockKind = Literal["robots", "http", "anti_bot"]

BLOCKED_STATUSES = frozenset({202, 401, 403, 429})
"""HTTP statuses treated as "blocked": 403, 401, 429 (too many requests), 202 (anti-bot)."""

BLOCKED_PAGE_SIGNS = (
    "request rejected",
    "access denied",
    "attention required",
    "verify you are human",
    "checking your browser",
    "enable javascript and cookies",
    "please wait while your request is being verified",
)
PARKED_SIGNS = (
    "domain is for sale",
    "domain may be for sale",
    "buy this domain",
    "this domain is parked",
    "parked free",
    "hugedomains",
    "afternic",
    "sedo domain parking",
    "domain has expired",
)
HOSTING_DEFAULT_SIGNS = (
    "site is created successfully",
    "welcome to nginx",
    "apache2 ubuntu default page",
    "it works!",
    "default web site page",
    "website coming soon",
    "under construction",
)
SIGN_SCAN_CHARS = 200_000
"""Only the start of the page is searched for signs."""
SIGN_PAGE_MAX_CHARS = 20_000
"""A page with a sign counts as unusable only when it is short (a real shop may say "sale")."""

TRANSIENT_CODES = frozenset(
    {
        "timeout",
        "connection_error",
        "ssl_error",
        "too_many_redirects",
        "other_error",
        "robots_unreachable",
    }
)
BLOCKED_CODES = frozenset({"blocked", "robots_disallow"})


ANTI_BOT = "anti_bot"
"""Starts the reason of a page blocked by its content; see `block_kind`."""


class PageProblem(NamedTuple):
    """Why a page is unusable: a problem code, and for a 200 page blocked by its content, why."""

    code: str
    reason: str | None = None


def page_problem(status: int | None, html: str, url: str = "") -> PageProblem | None:
    """None when the page is usable. `url` is the final URL, searched for challenge paths."""
    if status in BLOCKED_STATUSES:
        return PageProblem("blocked")
    if status != 200:
        return PageProblem(f"http_{status}")
    text = html[:SIGN_SCAN_CHARS].lower()
    for name, signs in (
        ("blocked", BLOCKED_PAGE_SIGNS),
        ("parked", PARKED_SIGNS),
        ("hosting_default", HOSTING_DEFAULT_SIGNS),
    ):
        found = next((sign for sign in signs if sign in text), None)
        if found is not None and len(text) < SIGN_PAGE_MAX_CHARS:
            reason = f"{ANTI_BOT} generic: html {found!r}" if name == "blocked" else None
            return PageProblem(name, reason)
    if sign := find_anti_bot(url, text):
        return PageProblem("blocked", sign.reason)
    return None


def block_kind(code: str, detail: str | None) -> BlockKind | None:
    """How a website was blocked: robots.txt, an HTTP status, or an anti-bot page."""
    if code == "robots_disallow":
        return "robots"
    if code != "blocked":
        return None
    return "anti_bot" if f" {ANTI_BOT} " in f" {detail or ''}" else "http"


def fetch_error(code: str, detail: str | None = None) -> PipelineError:
    """The typed error for a problem code.

    Transient: timeouts, network and TLS errors, too many redirects, robots.txt unreachable,
    HTTP 5xx. Blocked: robots.txt disallows, blocked statuses or anti-bot pages. Everything else
    (unknown domain, other HTTP errors, parked or default hosting pages, nearly empty sites,
    redirects to another kind of site) is not found.
    """
    if code in TRANSIENT_CODES or (code.startswith("http_5") and len(code) == len("http_5xx")):
        return TransientError(code, detail)
    if code in BLOCKED_CODES:
        return BlockedError(code, detail)
    return NotFoundError(code, detail)
