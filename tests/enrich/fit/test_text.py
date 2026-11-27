"""Quote checks: each normalization step, the minimum length, and page signals."""

import re

import pytest

from fit_support import ev, page
from openleadscore.enrich.fit.answers import PageSignal
from openleadscore.enrich.fit.text import (
    MIN_QUOTE_CHARS,
    first_found,
    found_quotes,
    matching_signal,
    normalize,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("We\u2019re open", "we're open"),  # right single quote
        ("\u2018Luxe\u2019 line", "'luxe' line"),  # left single quote
        ("\u201cBest\u201d wigs", '"best" wigs'),  # curly double quotes
        ("Hair\u00a0Studio", "hair studio"),  # no-break space
        ("WIGS And Toppers", "wigs and toppers"),  # lower case
        ("  wigs \n\t and   toppers  ", "wigs and toppers"),  # whitespace runs, trimmed
    ],
)
def test_each_normalization_step(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


@pytest.mark.parametrize(
    ("raw", "kept"),
    [
        ("custom\u2013made", "custom\u2013made"),  # en dash is not folded
        ("hand-tied", "hand-tied"),
        ("Perücken", "perücken"),  # accents kept
        ("café", "café"),  # no Unicode normalization (NFC would join the accent)
    ],
)
def test_nothing_else_is_normalized(raw: str, kept: str) -> None:
    assert normalize(raw) == kept


def test_a_quote_with_other_spacing_and_case_is_found() -> None:
    on = page("We CARRY   Jon Renau\u00a0wigs.")
    assert found_quotes([ev("we carry jon renau wigs")], on.corpus) == ["we carry jon renau wigs"]


def test_a_dash_variant_is_not_found() -> None:
    on = page("Custom-made toppers")
    assert found_quotes([ev("Custom\u2013made toppers")], on.corpus) == []


def test_quotes_shorter_than_the_minimum_never_count() -> None:
    on = page("ab abc")
    assert MIN_QUOTE_CHARS == 3
    assert found_quotes([ev("ab"), ev("abc")], on.corpus) == ["abc"]


def test_first_found_respects_order_and_pattern() -> None:
    on = page("We sell Aderans wigs. We sell toppers.")
    evidence = [ev("not on the page"), ev("We sell toppers."), ev("We sell Aderans wigs.")]
    assert first_found(evidence, on.corpus) == evidence[1]
    assert first_found(evidence, on.corpus, re.compile("aderans", re.I)) == evidence[2]
    assert first_found(evidence[:1], on.corpus) is None


def test_matching_signal_in_either_direction() -> None:
    logo = PageSignal(kind="image", url="https://shop.example.com/about", detail="alt: Member logo")
    assert matching_signal([ev("member logo")], [logo]) == logo
    assert matching_signal([ev("alt: member logo of our shop")], [logo]) == logo
    assert matching_signal([ev("unrelated words")], [logo]) is None
    assert matching_signal([ev("ab")], [logo]) is None


def test_an_empty_signal_detail_matches_any_quote() -> None:
    # Kept from the original system: "" is contained in every string.
    empty = PageSignal(kind="image", url="https://shop.example.com/", detail="")
    assert matching_signal([ev("anything at all")], [empty]) == empty
