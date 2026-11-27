"""Answered values must be declared in the ruleset."""

from openleadscore.enrich.fit.allowed import allowed_item, allowed_value
from support import wig


def test_enum_answers_allow_declared_values_and_unknown() -> None:
    spec = wig().fit_fields["business_type"]
    assert allowed_value(spec, "wig_specialist")
    assert allowed_value(spec, "unknown")
    assert not allowed_value(spec, "nail_salon")


def test_multi_enum_items_must_be_declared() -> None:
    spec = wig().fit_fields["competitor_brands"]
    assert allowed_item(spec, "Ellen Wille")
    assert not allowed_item(spec, "Rene of Paris")  # another brand of a competitor's group
    assert not allowed_item(spec, "unknown")
