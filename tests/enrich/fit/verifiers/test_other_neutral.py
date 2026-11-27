"""R-39: business type other => segment neutral."""

import pytest

from fit_support import claim, outcome, page, run, wig_verifier


@pytest.mark.parametrize("value", ["luxury_medical", "discount_budget"])
def test_other_business_gets_neutral(value: str) -> None:
    step = run(
        wig_verifier("segment", "other_neutral"),
        claim(value, "q"),
        page("q"),
        {"business_type": "other"},
    )
    assert step is not None
    assert (step.claim.value, step.reason, step.claim.url) == ("neutral", "other_neutral", None)


@pytest.mark.parametrize("business_type", ["wig_specialist", "unknown"])
def test_other_business_types_keep_the_value(business_type: str) -> None:
    v = wig_verifier("segment", "other_neutral")
    assert (
        outcome(v, claim("luxury_medical", "q"), known={"business_type": business_type})
        == "luxury_medical"
    )


@pytest.mark.parametrize("value", ["neutral", "unknown"])
def test_neutral_and_unknown_are_left_alone(value: str) -> None:
    v = wig_verifier("segment", "other_neutral")
    assert run(v, claim(value), page("x"), {"business_type": "other"}) is None
