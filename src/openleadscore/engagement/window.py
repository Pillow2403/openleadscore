"""Which event types a lead performed inside the engagement window."""

from collections.abc import Collection, Iterable
from datetime import datetime, timedelta

from openleadscore.core import Event


def engaged_types(
    events: Iterable[Event],
    *,
    counted_types: Collection[str],
    as_of: datetime,
    window_days: int,
    count_undated: bool,
) -> frozenset[str]:
    """Event types (among `counted_types`) with at least one event in the window.

    The window runs from exactly `window_days` before `as_of` to `as_of`, both instants included.
    Events dated after `as_of` never count, so re-scoring a past date cannot see later events
    (rule change R-02). Undated events count only when `count_undated` is true.
    """
    start = as_of - timedelta(days=window_days)
    return frozenset(
        event.type
        for event in events
        if event.type in counted_types
        and (count_undated if event.occurred_at is None else start <= event.occurred_at <= as_of)
    )
