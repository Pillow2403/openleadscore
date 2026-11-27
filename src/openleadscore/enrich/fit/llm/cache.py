"""When a cached fit result is used, reused or replaced: pure decisions over a domain's history.

The store (BL-022) keeps every result as a new entry and applies these decisions.

1. Before fetching: the newest usable entry (status ok, same `fit_version`, not expired) is used.
   Otherwise an unexpired failure of any version means "skip, try again after it expires", unless
   failures are retried on request. Otherwise the website is researched.
2. After fetching: when the newest ok entry of this `fit_version`, expired or not, has the same
   `content_hash`, its result is copied with a new expiry and no model call is made.
3. After researching: ok results live a random 75 to 105 days, so that results made together do
   not all expire in the same week; failures 7 days; when every call failed with a transient
   error, nothing is cached. A run-stopping error caches nothing either.
"""

import random
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

OK_DAYS_MIN = 75
OK_DAYS_MAX = 105
FAILED_DAYS = 7


class Status(StrEnum):
    OK = "ok"
    FAILED = "failed"


class Outcome(StrEnum):
    """How researching one domain ended."""

    OK = "ok"
    FAILED = "failed"  # the website could not be used, or no call gave an answer
    API_ERROR = "llm_api_error"  # every call failed with a transient error


class Lookup(StrEnum):
    USE_CACHED = "use_cached"
    SKIP_RECENT_FAILURE = "skip_recent_failure"
    RESEARCH = "research"


@dataclass(frozen=True)
class CacheEntry:
    status: Status
    fit_version: str
    content_hash: str | None
    researched_at: datetime
    expires_at: datetime


def before_fetch(
    entries: Iterable[CacheEntry], fit_version: str, now: datetime, retry_failed: bool = False
) -> tuple[Lookup, CacheEntry | None]:
    """Step 1: the decision, and the entry to use when it is USE_CACHED."""
    history = list(entries)
    usable = [
        e
        for e in history
        if e.status is Status.OK and e.fit_version == fit_version and e.expires_at > now
    ]
    if usable:
        return Lookup.USE_CACHED, max(usable, key=lambda e: e.researched_at)
    if not retry_failed and any(e.status is Status.FAILED and e.expires_at > now for e in history):
        return Lookup.SKIP_RECENT_FAILURE, None
    return Lookup.RESEARCH, None


def reusable(
    entries: Iterable[CacheEntry], fit_version: str, content_hash: str
) -> CacheEntry | None:
    """Step 2: the entry to copy when the website did not change, else None."""
    ok = [e for e in entries if e.status is Status.OK and e.fit_version == fit_version]
    if not ok:
        return None
    latest = max(ok, key=lambda e: e.researched_at)
    return latest if latest.content_hash == content_hash else None


def cache_days(outcome: Outcome, rng: random.Random) -> int | None:
    """Step 3: days until a new entry expires; None means do not cache. A reused result counts
    as OK."""
    if outcome is Outcome.API_ERROR:
        return None
    if outcome is Outcome.FAILED:
        return FAILED_DAYS
    return rng.randint(OK_DAYS_MIN, OK_DAYS_MAX)
