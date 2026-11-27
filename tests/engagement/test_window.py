from openleadscore.core import Event
from openleadscore.engagement import engaged_types
from support import AS_OF, event


def hits(*events: Event, count_undated: bool = False, window_days: int = 30) -> frozenset[str]:
    return engaged_types(
        events,
        counted_types={"email_click", "catalog_download"},
        as_of=AS_OF,
        window_days=window_days,
        count_undated=count_undated,
    )


def test_inside_window_and_on_the_boundary() -> None:
    assert hits(event("email_click", 30)) == {"email_click"}


def test_outside_window() -> None:
    assert hits(event("email_click", 30.001)) == frozenset()


def test_window_ends_at_as_of_inclusive() -> None:
    assert hits(event("email_click", 0)) == {"email_click"}
    assert hits(event("email_click", -0.001)) == frozenset()


def test_types_not_counted_are_ignored() -> None:
    assert hits(event("webinar", 1)) == frozenset()


def test_undated_events_follow_the_flag() -> None:
    assert hits(event("catalog_download", None)) == frozenset()
    assert hits(event("catalog_download", None), count_undated=True) == {"catalog_download"}


def test_duplicates_collapse_to_one_type() -> None:
    assert hits(event("email_click", 1), event("email_click", 2)) == {"email_click"}
