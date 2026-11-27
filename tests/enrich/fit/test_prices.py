"""Price readers: US dollar format and the multi-currency reader with fixed rates."""

import pytest

from fit_support import tools
from openleadscore.enrich.fit.prices import parse_amount, us_dollar_prices


@pytest.mark.parametrize(
    ("quote", "prices"),
    [
        ("human hair wigs from $1,200", [1200]),
        ("from $ 1200 per unit", [1200]),
        ("from $1,200.99", [1200]),  # cents are not read
        ("1,500 usd and 2000 dollars", [1500, 2000]),
        ("$1,199 and $12,000", [1199, 12000]),
        ("usd 1500", []),  # a code before the amount is not read in the US format
        ("1.200 $", []),
        ("1200 dollarsign", []),
        ("no price here", []),
    ],
)
def test_us_dollar_prices(quote: str, prices: list[int]) -> None:
    assert us_dollar_prices(quote) == prices


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("1,200.50", 1200.5),
        ("1.200,50", 1200.5),
        ("1 200", 1200.0),
        ("1'200", 1200.0),
        ("1.200", 1200.0),
        ("12,50", 12.5),
        ("988", 988.0),
    ],
)
def test_parse_amount(text: str, amount: float) -> None:
    assert parse_amount(text) == amount


@pytest.mark.parametrize(
    ("quote", "usd"),
    [
        ("perücken ab 1.074 €", 1199),  # 1074 EUR is just below 1200 USD
        ("perücken ab 1.075 €", 1200),
        ("€1.075,00", 1200),
        ("eur 1 076", 1202),
        ("1076 euros", 1202),
        ("£896", 1200),
        ("chf 988.-", 1200),
        ("11 792 kr", 1200),  # "kr" alone is read as SEK
        ("8.027 dkk", 1199),  # truncated, not rounded
        ("8.028 dkk", 1200),
        ("4 731 zł", 1200),
        ("26 158 kč", 1200),
        ("$1,200", 1200),
        ("us$ 1.200", 1200),
    ],
)
def test_multi_currency_converts_to_whole_usd(quote: str, usd: int) -> None:
    assert max(tools("EU").prices(quote)) == usd


def test_multi_currency_needs_a_currency_word() -> None:
    assert tools("EU").prices("ab 1.500 stück") == []
