"""R-51: known business type without a positioning sign => neutral."""

from fit_support import claim, page, run, wig_verifier


def test_unknown_becomes_neutral_when_business_type_is_known() -> None:
    step = run(
        wig_verifier("segment", "default_when_known"),
        claim("unknown"),
        page("x"),
        {"business_type": "barbershop"},
    )
    assert step is not None
    assert (step.claim.value, step.reason) == ("neutral", "no_signal")


def test_unknown_stays_when_business_type_is_unknown() -> None:
    v = wig_verifier("segment", "default_when_known")
    assert run(v, claim("unknown"), page("x"), {"business_type": "unknown"}) is None
    assert run(v, claim("unknown"), page("x"), {}) is None


def test_known_values_are_left_alone() -> None:
    v = wig_verifier("segment", "default_when_known")
    assert run(v, claim("luxury_medical", "q"), page("q"), {"business_type": "barbershop"}) is None


def test_after_vote() -> None:
    v = wig_verifier("segment", "default_when_known")
    assert v.after_vote("unknown", {"business_type": "barbershop"}) == "neutral"
    assert v.after_vote("unknown", {"business_type": "unknown"}) is None
    assert v.after_vote("discount_budget", {"business_type": "barbershop"}) is None
