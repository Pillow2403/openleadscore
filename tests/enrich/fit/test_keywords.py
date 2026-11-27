"""Keyword sets are combined per region language, in ruleset order."""

from openleadscore.enrich.fit.config import KeywordEntry
from openleadscore.enrich.fit.keywords import NEVER, compile_keywords, keyword_pattern

ENTRIES = (
    KeywordEntry(lang="en", pattern=r"\bwigs?\b"),
    KeywordEntry(lang="de", pattern=r"\bperücken?\b"),
    KeywordEntry(lang=("fr", "it"), pattern=r"\bperruques?\b|\bparrucche\b"),
)


def test_only_the_region_languages_are_used() -> None:
    english = keyword_pattern(ENTRIES, ["en"])
    assert english.search("our wigs")
    assert not english.search("unsere perücken")


def test_an_entry_for_several_languages_applies_to_each() -> None:
    assert keyword_pattern(ENTRIES, ["it"]).search("parrucche")
    assert keyword_pattern(ENTRIES, ["fr"]).search("perruques")


def test_entries_keep_their_order() -> None:
    assert keyword_pattern(ENTRIES, ["en", "de"]).pattern == (r"(?:\bwigs?\b)|(?:\bperücken?\b)")


def test_a_set_without_entries_for_the_region_matches_nothing() -> None:
    pattern = keyword_pattern(ENTRIES, ["pl"])
    assert pattern.pattern == NEVER
    assert not pattern.search("")


def test_compile_keywords_compiles_every_set() -> None:
    compiled = compile_keywords({"wig_words": ENTRIES}, ["de"])
    assert compiled["wig_words"].search("perücke")
