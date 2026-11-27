import pytest

from openleadscore.core import FitValue
from openleadscore.scoring.conditions import ConditionContext, holds
from openleadscore.scoring.ruleset import Condition

GROUPS = {"warm_colors": ("red", "orange")}


def ctx(
    known: dict[str, FitValue] | None = None, total: int | None = None, excluded: bool = False
) -> ConditionContext:
    return ConditionContext(known=known or {}, groups=GROUPS, excluded=excluded, total=total)


def test_always_and_excluded() -> None:
    assert holds("always", ctx())
    assert holds("excluded", ctx(excluded=True))
    assert not holds("excluded", ctx())


@pytest.mark.parametrize(
    ("known", "expected"), [({"color": "red"}, True), ({"color": "blue"}, False), ({}, False)]
)
def test_field_in(known: dict[str, FitValue], expected: bool) -> None:
    assert holds(Condition(field_in={"color": ("red",)}), ctx(known)) is expected


@pytest.mark.parametrize(
    ("known", "expected"), [({"color": "red"}, False), ({"color": "blue"}, True), ({}, True)]
)
def test_field_not_in_is_true_for_unknown_values(
    known: dict[str, FitValue], expected: bool
) -> None:
    assert holds(Condition(field_not_in={"color": ("red",)}), ctx(known)) is expected


def test_field_in_only_matches_single_values() -> None:
    assert not holds(Condition(field_in={"color": ("red",)}), ctx({"color": ("red",)}))


def test_field_unknown() -> None:
    assert holds(Condition(field_unknown="color"), ctx())
    assert not holds(Condition(field_unknown="color"), ctx({"color": "red"}))


def test_field_in_group() -> None:
    condition = Condition(field_in_group={"color": "warm_colors"})
    assert holds(condition, ctx({"color": "orange"}))
    assert not holds(condition, ctx({"color": "blue"}))


@pytest.mark.parametrize(
    ("total", "expected"), [(None, False), (49, False), (50, True), (51, True)]
)
def test_total_gte(total: int | None, expected: bool) -> None:
    assert holds(Condition(total_gte=50), ctx(total=total)) is expected


def test_all_keys_must_hold() -> None:
    condition = Condition(total_gte=50, field_in_group={"color": "warm_colors"})
    assert holds(condition, ctx({"color": "red"}, total=60))
    assert not holds(condition, ctx({"color": "blue"}, total=60))
    assert not holds(condition, ctx({"color": "red"}, total=40))
