import random
from datetime import UTC, datetime, timedelta

from openleadscore.enrich.fit.llm.cache import (
    CacheEntry,
    Lookup,
    Outcome,
    Status,
    before_fetch,
    cache_days,
    reusable,
)

NOW = datetime(2030, 1, 1, tzinfo=UTC)
V = "v1"


def entry(
    status: Status,
    version: str = V,
    days_ago: int = 1,
    expires_in: int = 10,
    digest: str | None = "h",
) -> CacheEntry:
    return CacheEntry(
        status, version, digest, NOW - timedelta(days=days_ago), NOW + timedelta(days=expires_in)
    )


def test_newest_usable_entry_is_used() -> None:
    older, newer = entry(Status.OK, days_ago=5), entry(Status.OK, days_ago=2)
    assert before_fetch([older, newer], V, NOW) == (Lookup.USE_CACHED, newer)


def test_expired_failed_or_other_version_entries_are_not_used() -> None:
    history = [
        entry(Status.OK, expires_in=0),
        entry(Status.OK, version="v0"),
        entry(Status.FAILED, expires_in=-1),
    ]
    assert before_fetch(history, V, NOW) == (Lookup.RESEARCH, None)


def test_unexpired_failure_of_any_version_skips_unless_retried() -> None:
    history = [entry(Status.FAILED, version="v0")]
    assert before_fetch(history, V, NOW) == (Lookup.SKIP_RECENT_FAILURE, None)
    assert before_fetch(history, V, NOW, retry_failed=True) == (Lookup.RESEARCH, None)


def test_unchanged_website_reuses_the_newest_ok_entry_even_expired() -> None:
    old = entry(Status.OK, days_ago=200, expires_in=-90, digest="h")
    assert reusable([old], V, "h") is old
    assert (
        reusable([old, entry(Status.OK, days_ago=100, expires_in=-1, digest="other")], V, "h")
        is None
    )
    assert reusable([entry(Status.FAILED), entry(Status.OK, version="v0")], V, "h") is None


def test_cache_days() -> None:
    rng = random.Random(1)  # noqa: S311 - expiry spread, not security
    days = [cache_days(Outcome.OK, rng) or 0 for _ in range(2000)]
    assert min(days) == 75 and max(days) == 105
    assert cache_days(Outcome.FAILED, rng) == 7
    assert cache_days(Outcome.API_ERROR, rng) is None
    same = random.Random(5)  # noqa: S311
    assert cache_days(Outcome.OK, random.Random(5)) == same.randint(75, 105)  # noqa: S311
