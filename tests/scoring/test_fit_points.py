"""Generic point styles beyond what the example ruleset uses."""

import pytest

from openleadscore.core import FitValue
from openleadscore.scoring import Ruleset, score_lead
from openleadscore.scoring.fit_points import rule_points
from openleadscore.scoring.ruleset import FieldType, FitField, FitRule, Threshold
from support import AS_OF, lead, ok, wig_data

COLORS = FitField(type=FieldType.MULTI_ENUM, question="Colors?", values=("red", "blue", "green"))
RATING = FitField(type=FieldType.NUMBER, source="test")


def points(rule: FitRule, spec: FitField, value: FitValue | None) -> int:
    item = rule_points(rule, spec, value)
    return 0 if item is None else item.points


@pytest.mark.parametrize(
    ("comparator", "value", "expected"),
    [
        ("gte", 4.0, 7),
        ("gte", 3.9, 0),
        ("lt", 3.9, 7),
        ("lt", 4.0, 0),
        ("lte", 4.0, 7),
        ("lte", 4.1, 0),
        ("gt", 4.0, 0),
        ("gt", 4.1, 7),
    ],
)
def test_threshold_comparators(comparator: str, value: float, expected: int) -> None:
    threshold = Threshold.model_validate({comparator: 4.0, "points": 7})
    rule = FitRule(id="F-R", field="rating", threshold_points=threshold)
    assert points(rule, RATING, value) == expected


def test_threshold_reason_shows_the_comparison() -> None:
    rule = FitRule(id="F-R", field="rating", threshold_points=Threshold(gte=4.0, points=7))
    item = rule_points(rule, RATING, 4.5)
    assert item is not None and item.reason == "rating 4.5 >= 4.0"


@pytest.mark.parametrize(
    ("colors", "expected"),
    [((), 1), (("red",), 2), (("red", "blue"), 9), (("red", "blue", "green"), 9)],
)
def test_count_points_exact_and_open_keys(colors: tuple[str, ...], expected: int) -> None:
    rule = FitRule(id="F-C", field="colors", count_points={"0": 1, "1": 2, "2+": 9})
    assert points(rule, COLORS, colors) == expected


def test_count_points_without_a_matching_key_give_nothing() -> None:
    rule = FitRule(id="F-C", field="colors", count_points={"2": 5})
    assert points(rule, COLORS, ("red",)) == 0


@pytest.mark.parametrize(
    ("colors", "expected"), [((), 0), (("purple",), 0), (("purple", "red"), 4)]
)
def test_any_points_need_a_declared_value(colors: tuple[str, ...], expected: int) -> None:
    rule = FitRule(id="F-A", field="colors", any_points=4)
    assert points(rule, COLORS, colors) == expected


def test_unknown_value_gives_nothing() -> None:
    rule = FitRule(id="F-A", field="colors", any_points=4)
    assert rule_points(rule, COLORS, None) is None


def test_value_of_the_wrong_kind_gives_nothing() -> None:
    rule = FitRule(id="F-R", field="rating", threshold_points=Threshold(gt=1, points=7))
    assert rule_points(rule, RATING, "high") is None


def test_rule_condition_controls_points() -> None:
    data = wig_data()
    segment_rule = next(r for r in data["fit_rules"] if r["id"] == "F-SEGMENT")
    segment_rule["when"] = {"field_not_in": {"business_type": ["other"]}}
    ruleset = Ruleset.model_validate(data)
    discount = ok("segment", "discount_budget")
    assert score_lead(lead(ok("business_type", "other"), discount), ruleset, AS_OF).fit == 0
    assert score_lead(lead(ok("business_type", "barbershop"), discount), ruleset, AS_OF).fit == -5
    assert score_lead(lead(discount), ruleset, AS_OF).fit == -15


def test_disabled_rule_gives_nothing() -> None:
    data = wig_data()
    next(r for r in data["fit_rules"] if r["id"] == "F-TYPE")["enabled"] = False
    ruleset = Ruleset.model_validate(data)
    assert score_lead(lead(ok("business_type", "wig_specialist")), ruleset, AS_OF).fit == 0


def test_fit_fields_not_in_the_ruleset_are_ignored() -> None:
    ruleset = Ruleset.model_validate(wig_data())
    assert score_lead(lead(ok("employee_count", 12.0)), ruleset, AS_OF).fit == 0
