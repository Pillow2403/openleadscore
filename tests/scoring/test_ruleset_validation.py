"""Invalid rulesets are rejected with a message that names the problem."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from openleadscore.scoring import Ruleset
from support import wig_data

Data = dict[str, Any]


def rule(data: Data, rule_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(r for r in data["fit_rules"] if r["id"] == rule_id)
    return found


def label(data: Data, name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(r for r in data["labels"] if r["label"] == name)
    return found


def set_in(*path: str | int, value: object) -> Callable[[Data], None]:
    def change(data: Data) -> None:
        target: Any = data
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return change


def _two_point_styles(d: Data) -> None:
    rule(d, "F-ASSOC")["any_points"] = 5


def _no_point_style(d: Data) -> None:
    del rule(d, "F-ASSOC")["points"]


def _total_in_fit_rule(d: Data) -> None:
    rule(d, "F-SEGMENT")["when"] = {"total_gte": 10}


def _fit_rule_when_undeclared(d: Data) -> None:
    rule(d, "F-SEGMENT")["when"] = {"field_not_in": {"business_type": ["spa"]}}


def _excluded_not_first(d: Data) -> None:
    d["labels"].insert(1, d["labels"].pop(0))


def _no_excluded_label(d: Data) -> None:
    d["labels"].pop(0)


def _last_not_always(d: Data) -> None:
    d["labels"].pop()


def _unknown_group(d: Data) -> None:
    label(d, "Hot")["when"]["field_in_group"] = {"business_type": "beauty"}


def _group_member_undeclared(d: Data) -> None:
    d["groups"]["hair_industry"].append("spa")


def _duplicate_rule_id(d: Data) -> None:
    rule(d, "F-ASSOC")["id"] = "F-TYPE"


def _enabled_rule_disabled_field(d: Data) -> None:
    rule(d, "F-RATING")["enabled"] = True


CASES: list[tuple[str, Callable[[Data], None], str]] = [
    ("unknown field", set_in("fit_rules", 0, "field", value="kind"), "unknown field 'kind'"),
    (
        "points on multi_enum",
        lambda d: rule(d, "F-BRAND").update(points={"Aderans": 1}, count_points=None),
        "needs an enum field",
    ),
    (
        "count_points on enum",
        lambda d: rule(d, "F-TYPE").update(points=None, count_points={"1": 1}),
        "needs a multi_enum field",
    ),
    (
        "any_points on enum",
        lambda d: rule(d, "F-TYPE").update(points=None, any_points=1),
        "needs a multi_enum field",
    ),
    (
        "threshold on enum",
        lambda d: rule(d, "F-TYPE").update(points=None, threshold_points={"gt": 1, "points": 1}),
        "needs a number field",
    ),
    (
        "undeclared points value",
        lambda d: rule(d, "F-TYPE")["points"].update(spa=5),
        "undeclared values ['spa']",
    ),
    (
        "rule enabled, field disabled",
        _enabled_rule_disabled_field,
        "field 'google_rating' is disabled",
    ),
    ("duplicate rule id", _duplicate_rule_id, "'F-TYPE' is used twice"),
    ("two point styles", _two_point_styles, "exactly one of points"),
    ("no point style", _no_point_style, "exactly one of points"),
    (
        "bad count key",
        lambda d: rule(d, "F-BRAND").update(count_points={"one": 15}),
        "look like 'N' or 'N+'",
    ),
    (
        "two open count keys",
        lambda d: rule(d, "F-BRAND").update(count_points={"1+": 1, "2+": 2}),
        "at most one 'N+'",
    ),
    (
        "exact key above open key",
        lambda d: rule(d, "F-BRAND").update(count_points={"3": 1, "2+": 2}),
        "below the 'N+' key",
    ),
    (
        "two comparators",
        lambda d: rule(d, "F-RATING").update(threshold_points={"gt": 1, "lt": 2, "points": 1}),
        "exactly one of gt",
    ),
    ("total_gte in a fit rule", _total_in_fit_rule, "only allowed in labels"),
    ("fit rule condition undeclared value", _fit_rule_when_undeclared, "undeclared values ['spa']"),
    ("excluded not first", _excluded_not_first, "must be used once, by the first label"),
    ("exclusions without excluded label", _no_excluded_label, "no label uses 'when: excluded'"),
    ("last label not always", _last_not_always, "last label must use 'when: always'"),
    ("unknown group", _unknown_group, "unknown group 'beauty'"),
    ("group member undeclared", _group_member_undeclared, "undeclared values ['spa']"),
    ("empty group", set_in("groups", "hair_industry", value=[]), "is empty"),
    (
        "duplicate group member",
        lambda d: d["groups"]["hair_industry"].append("barbershop"),
        "duplicate members",
    ),
    ("duplicate exclusions", lambda d: d["exclusions"].append("test"), "exclusions must be unique"),
    (
        "field_unknown unknown field",
        lambda d: label(d, "Needs Review").update(when={"field_unknown": "kind"}),
        "unknown field 'kind'",
    ),
    (
        "field_in on non-enum",
        lambda d: label(d, "Warm")["when"].update(field_in={"competitor_brands": ["Aderans"]}),
        "must be an enum",
    ),
    (
        "field_in unknown field",
        lambda d: label(d, "Warm")["when"].update(field_in={"kind": ["x"]}),
        "unknown field 'kind'",
    ),
    ("empty condition", lambda d: label(d, "Warm").update(when={}), "at least one key"),
    (
        "number field with values",
        set_in("fit_fields", "google_rating", "values", value=["a"]),
        "take no 'values'",
    ),
    (
        "enum without values",
        set_in("fit_fields", "segment", "values", value=[]),
        "non-empty 'values'",
    ),
    (
        "duplicate values",
        set_in("fit_fields", "segment", "values", value=["a", "a"]),
        "must be unique",
    ),
    (
        "LLM field without question",
        lambda d: d["fit_fields"]["segment"].pop("question"),
        "need a 'question'",
    ),
    ("score min above max", set_in("score", value={"min": 10, "max": 0}), "must not exceed"),
    ("bad rule id", set_in("fit_rules", 0, "id", value="type"), "String should match pattern"),
    ("bad profile name", set_in("profile", value="Wig Wholesale"), "String should match pattern"),
    ("zero window", set_in("engagement", "window_days", value=0), "greater than 0"),
    ("unknown count mode", set_in("engagement", "count", value="every_event"), "once_per_type"),
    (
        "typo in a key",
        lambda d: d["engagement"].update(window_day=90),
        "Extra inputs are not permitted",
    ),
    ("no labels", set_in("labels", value=[]), "at least 1 item"),
    (
        "domain exclusion with an undeclared reason",
        set_in("domain_exclusions", 0, "reason", value="rival"),
        "domain exclusion 1: reason 'rival' is not one of the exclusions",
    ),
    (
        "domain exclusion with an upper-case domain",
        set_in("domain_exclusions", 0, "domains", value=["Aderans.com"]),
        "not lower-case domains: ['Aderans.com']",
    ),
    (
        "domain exclusion with a URL",
        set_in("domain_exclusions", 0, "domains", value=["https://aderans.com/"]),
        "not lower-case domains",
    ),
    (
        "domain exclusion listing a domain twice",
        set_in("domain_exclusions", 0, "domains", value=["aderans.com", "aderans.com"]),
        "domains must be unique",
    ),
    (
        "domain exclusion without domains",
        set_in("domain_exclusions", 0, "domains", value=[]),
        "at least 1 item",
    ),
    (
        "two domain exclusions listing the same domain",
        lambda d: d["domain_exclusions"].append({"reason": "test", "domains": ["bosley.com"]}),
        "domain exclusion 2: domains listed by an earlier rule ['bosley.com']",
    ),
    (
        "fit exclusion with an undeclared reason",
        set_in("fit_exclusions", 0, "reason", value="rival"),
        "fit exclusion 1: reason 'rival' is not one of the exclusions",
    ),
    (
        "fit exclusion on the total",
        set_in("fit_exclusions", 0, "when", value={"total_gte": 10}),
        "fit exclusion 1: 'total_gte' is only allowed in labels",
    ),
    (
        "fit exclusion with an undeclared value",
        set_in("fit_exclusions", 0, "when", value={"field_in": {"competitor_site": ["maybe"]}}),
        "fit exclusion 1: field_in: undeclared values ['maybe']",
    ),
]


@pytest.mark.parametrize(("change", "message"), [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_invalid_ruleset_is_rejected(change: Callable[[Data], None], message: str) -> None:
    data = wig_data()
    change(data)
    with pytest.raises(ValidationError) as excinfo:
        Ruleset.model_validate(data)
    assert message in str(excinfo.value)


def test_the_example_ruleset_is_valid() -> None:
    assert Ruleset.model_validate(wig_data()).profile == "wig_wholesale"
