"""Points of a single fit rule. Pure functions over verified values."""

import operator
from collections.abc import Callable

from openleadscore.core import BreakdownItem, FitValue
from openleadscore.scoring.ruleset import Comparator, FitField, FitRule, Threshold

_OPERATORS: dict[Comparator, Callable[[float, float], bool]] = {
    "gt": operator.gt,
    "gte": operator.ge,
    "lt": operator.lt,
    "lte": operator.le,
}
_SYMBOLS: dict[Comparator, str] = {"gt": ">", "gte": ">=", "lt": "<", "lte": "<="}


def rule_points(rule: FitRule, spec: FitField, value: FitValue | None) -> BreakdownItem | None:
    """Breakdown entry for `rule`, or None when the rule gives no points.

    `value` is None when the field is unknown; unknown values never give points.
    """
    if value is None:
        return None
    if rule.points is not None and isinstance(value, str):
        return _item(rule, rule.points.get(value, 0), f"{rule.field}={value}")
    if isinstance(value, tuple):
        declared = [v for v in value if v in (spec.values or ())]
        if rule.count_points is not None:
            reason = f"{rule.field}: {', '.join(declared)} ({len(declared)})"
            return _item(rule, _count_lookup(rule.count_points, len(declared)), reason)
        if rule.any_points is not None and declared:
            return _item(rule, rule.any_points, f"{rule.field}: {', '.join(declared)}")
        return None
    if rule.threshold_points is not None and isinstance(value, float):
        bound = rule.threshold_points
        passed, text = _compare(bound, value)
        return _item(rule, bound.points, f"{rule.field} {value} {text}") if passed else None
    return None


def _count_lookup(count_points: dict[str, int], count: int) -> int:
    if str(count) in count_points:
        return count_points[str(count)]
    open_ended = [(int(key[:-1]), pts) for key, pts in count_points.items() if key.endswith("+")]
    return next((pts for start, pts in open_ended if count >= start), 0)


def _compare(bound: Threshold, value: float) -> tuple[bool, str]:
    op, limit = bound.comparator()
    return _OPERATORS[op](value, limit), f"{_SYMBOLS[op]} {limit}"


def _item(rule: FitRule, points: int, reason: str) -> BreakdownItem | None:
    return BreakdownItem(rule_id=rule.id, points=points, reason=reason) if points else None
