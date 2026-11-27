"""The readiness section: validation, engagement XOR readiness, versions (ADR-0016)."""

from typing import Any

import pytest
from pydantic import ValidationError

from openleadscore.scoring import Ruleset, ruleset_version
from support import wig, wig_data, wig_discovery

WIG_VERSION = "397a87efa135551bd2cfda794b52b26b4abed596646340806c74f4c837b27ad5"
READINESS = {"signals": [{"id": "R-EMAIL", "type": "has_email", "points": 6}]}


def with_readiness(readiness: Any, engagement: bool = False) -> dict[str, Any]:
    data = wig_data()
    data.pop("discovery")
    if not engagement:
        data.pop("engagement")
    data["readiness"] = readiness
    return data


def test_engagement_or_readiness_but_not_both_or_neither() -> None:
    assert Ruleset.model_validate(with_readiness(READINESS)).readiness is not None
    with pytest.raises(ValidationError, match="either engagement or readiness"):
        Ruleset.model_validate(with_readiness(READINESS, engagement=True))
    neither = wig_data()
    neither.pop("engagement")
    with pytest.raises(ValidationError, match="either engagement or readiness"):
        Ruleset.model_validate(neither)


@pytest.mark.parametrize(
    ("readiness", "message"),
    [
        ({"signals": []}, "at least 1"),
        ({"signals": [{"id": "R-X", "type": "has_fax", "points": 1}]}, "unknown signal type"),
        ({"signals": [{"id": "R-X", "type": "location_count_gte", "points": 1}]}, "min"),
        (
            {"signals": [{"id": "R-X", "type": "has_email", "points": 1, "params": {"a": 1}}]},
            "Extra inputs",
        ),
        ({"signals": [{"id": "r-x", "type": "has_email", "points": 1}]}, "pattern"),
        (
            {"signals": [{"id": "R-X", "type": "has_email", "points": 1, "group": "Contact"}]},
            "pattern",
        ),
        ({"signals": [READINESS["signals"][0]] * 2}, "ids must be unique"),
        ({**READINESS, "flags": [{"flag": "x", "when_none_of": ["R-PHONE"]}]}, "unknown signals"),
        ({**READINESS, "flags": [{"flag": "x", "when_none_of": ["R-EMAIL"]}] * 2}, "flag names"),
        ({**READINESS, "flags": [{"flag": "x", "when_none_of": []}]}, "at least 1"),
        ({**READINESS, "max_points": 0}, "greater than 0"),
    ],
)
def test_invalid_readiness(readiness: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Ruleset.model_validate(with_readiness(readiness))


def test_wig_wholesale_keeps_its_version() -> None:
    assert ruleset_version(wig()) == WIG_VERSION


def test_readiness_is_part_of_the_version() -> None:
    base = Ruleset.model_validate(with_readiness(READINESS))
    more = Ruleset.model_validate(
        with_readiness({"signals": [{"id": "R-EMAIL", "type": "has_email", "points": 7}]})
    )
    assert ruleset_version(base) != ruleset_version(more)
    assert ruleset_version(wig_discovery()) not in (WIG_VERSION, ruleset_version(base))
