"""Quote checks: is a sentence quoted by the LLM really on the downloaded page?

Quotes and page text are compared after `normalize`, which does exactly this, in this order:

1. Curly single quotes (U+2018, U+2019) become `'`, curly double quotes (U+201C, U+201D) become
   `"`, and the no-break space (U+00A0) becomes a space.
2. Lower case (`str.lower`).
3. Every run of whitespace becomes one space; leading and trailing whitespace is removed.

Nothing else is changed: no Unicode normalization (NFC/NFKC), no folding of hyphens or dashes, no
accent removal. A quote shorter than `MIN_QUOTE_CHARS` after normalization never counts.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from openleadscore.enrich.fit.answers import Evidence, PageSignal

MIN_QUOTE_CHARS = 3
_FOLD = str.maketrans({0x2019: "'", 0x2018: "'", 0x201C: '"', 0x201D: '"', 0xA0: " "})


def normalize(text: str) -> str:
    """Text in the form used for every quote comparison (see the module docstring)."""
    return " ".join(text.translate(_FOLD).lower().split())


def on_page(quote: str, corpus: str) -> bool:
    """`quote` (already normalized) is long enough and appears in `corpus`."""
    return len(quote) >= MIN_QUOTE_CHARS and quote in corpus


def found_quotes(evidence: Iterable[Evidence], corpus: str) -> list[str]:
    """The normalized quotes of `evidence` that appear in `corpus`, in order."""
    quotes = (normalize(item.quote) for item in evidence)
    return [quote for quote in quotes if on_page(quote, corpus)]


def first_found(
    evidence: Iterable[Evidence], corpus: str, must_match: re.Pattern[str] | None = None
) -> Evidence | None:
    """The first evidence whose quote appears in `corpus` (and matches `must_match`, if given)."""
    for item in evidence:
        quote = normalize(item.quote)
        if on_page(quote, corpus) and (must_match is None or must_match.search(quote)):
            return item
    return None


def matching_signal(
    evidence: Iterable[Evidence], signals: Iterable[PageSignal]
) -> PageSignal | None:
    """The first signal whose normalized detail contains a quote, or is contained in one.

    An empty detail is contained in every quote, as in the original system.
    """
    details = [(signal, normalize(signal.detail)) for signal in signals]
    for item in evidence:
        quote = normalize(item.quote)
        if len(quote) < MIN_QUOTE_CHARS:
            continue
        for signal, detail in details:
            if quote in detail or detail in quote:
                return signal
    return None
