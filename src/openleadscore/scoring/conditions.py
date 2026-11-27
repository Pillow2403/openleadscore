"""Evaluation of `when` conditions in fit rules and labels."""

from collections.abc import Mapping
from dataclasses import dataclass

from openleadscore.core import FitValue
from openleadscore.scoring.ruleset import Condition, When


@dataclass(frozen=True, slots=True)
class ConditionContext:
    """What a condition can look at. `known` holds only verified values of enabled fields."""

    known: Mapping[str, FitValue]
    groups: Mapping[str, tuple[str, ...]]
    excluded: bool = False
    total: int | None = None


def holds(when: When, ctx: ConditionContext) -> bool:
    if when == "always":
        return True
    if when == "excluded":
        return ctx.excluded
    return _all_keys_hold(when, ctx)


def _all_keys_hold(condition: Condition, ctx: ConditionContext) -> bool:
    checks: list[bool] = []
    if condition.field_in is not None:
        checks += [_value_in(ctx, name, values) for name, values in condition.field_in.items()]
    if condition.field_not_in is not None:
        mapping = condition.field_not_in
        checks += [not _value_in(ctx, name, values) for name, values in mapping.items()]
    if condition.field_unknown is not None:
        checks.append(condition.field_unknown not in ctx.known)
    if condition.field_in_group is not None:
        mapping_groups = condition.field_in_group
        checks += [_value_in(ctx, name, ctx.groups[g]) for name, g in mapping_groups.items()]
    if condition.total_gte is not None:
        checks.append(ctx.total is not None and ctx.total >= condition.total_gte)
    return all(checks)


def _value_in(ctx: ConditionContext, name: str, values: tuple[str, ...]) -> bool:
    value = ctx.known.get(name)
    return isinstance(value, str) and value in values
