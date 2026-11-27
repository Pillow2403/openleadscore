"""R-52: a sale or promotion alone is not discount_budget."""

import pytest

from fit_support import claim, outcome, page, wig_verifier


def segment_after(*quotes: str) -> str:
    v = wig_verifier("segment", "reject_seasonal_sale")
    return outcome(v, claim("discount_budget", *quotes), page(*quotes))


@pytest.mark.parametrize(
    "quotes",
    [
        ("Black Friday sale: 20% off all wigs.",),
        ("Holiday deals this week.", "Use coupon WIG10."),
    ],
)
def test_sale_only_becomes_neutral(quotes: tuple[str, ...]) -> None:
    assert segment_after(*quotes) == "neutral"


@pytest.mark.parametrize(
    "quotes",
    [
        ("Clearance sale on every wig.",),  # budget word next to the sale
        ("Lowest prices in town.",),
        ("Holiday deals this week.", "Always the cheapest synthetic wigs."),
    ],
)
def test_clear_budget_positioning_stays(quotes: tuple[str, ...]) -> None:
    assert segment_after(*quotes) == "discount_budget"


def test_without_a_found_quote_the_value_stays() -> None:
    v = wig_verifier("segment", "reject_seasonal_sale")
    assert outcome(v, claim("discount_budget", "20% off"), page("other text")) == "discount_budget"
