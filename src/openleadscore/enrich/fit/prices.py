"""Prices written in a quote, in whole US dollars.

Quotes are normalized (lower case) before they reach a reader. A region of the ruleset chooses
the reader:

- `us_dollar`: `$1,200`, `$ 1200`, `1,200 usd`, `1200 dollars`. Only `,` separates thousands.
  Digits after a decimal point are not read (`$1,200.99` is 1200).
- `multi_currency`: a currency word from the ruleset before or after the amount (`€ 1.074`,
  `1 074,50 eur`, `chf 988.-`). US and European number formats. The amount is converted to USD at
  the ruleset's fixed rates.

Converted amounts are truncated to whole dollars, as in the original system.
"""

import re
from collections.abc import Callable, Mapping, Sequence

PriceReader = Callable[[str], list[int]]

_US_PRICE = re.compile(
    r"\$\s*(\d{1,3}(?:,\d{3})+|\d+)|(\d{1,3}(?:,\d{3})+|\d+)\s*(?:usd|dollars)\b"
)
_AMOUNT = r"\d{1,3}(?:[.,' ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_DECIMALS = re.compile(r"[.,](\d{1,2})$")


def us_dollar_prices(quote: str) -> list[int]:
    """Dollar amounts in `quote`."""
    return [int((before or after).replace(",", "")) for before, after in _US_PRICE.findall(quote)]


def parse_amount(text: str) -> float:
    """An amount in US or European format: 1,200.50; 1.200,50; 1 200; 1'200; 1.200; 12,50.

    One or two digits after the last `.` or `,` are decimals; three digits are thousands.
    """
    text = text.replace(" ", "").replace("'", "")
    decimals = _DECIMALS.search(text)
    whole = text[: decimals.start()] if decimals else text
    value = float(re.sub(r"[.,]", "", whole))
    return value + (float(f"0.{decimals.group(1)}") if decimals else 0.0)


class MultiCurrency:
    """Reads amounts in any currency of `words` and converts them with `usd_per_unit`."""

    def __init__(self, usd_per_unit: Mapping[str, float], words: Mapping[str, Sequence[str]]):
        self._patterns: list[tuple[float, re.Pattern[str]]] = []
        for currency, currency_words in words.items():
            word = "|".join(currency_words)
            before = rf"(?<![\w.])(?:{word})\s*({_AMOUNT})"
            after = rf"(?<![\d.,])({_AMOUNT})[,.\-\u2013\u2014]*\s*(?:{word})(?!\w)"
            rate = usd_per_unit[currency]
            self._patterns += [(rate, re.compile(before)), (rate, re.compile(after))]

    def __call__(self, quote: str) -> list[int]:
        return [
            int(parse_amount(amount) * rate)
            for rate, pattern in self._patterns
            for amount in pattern.findall(quote)
        ]
