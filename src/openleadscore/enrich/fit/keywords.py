"""Keyword patterns of a ruleset, combined for the languages of one region."""

import re
from collections.abc import Collection, Mapping, Sequence

from openleadscore.enrich.fit.config import KeywordEntry

NEVER = "(?!)"
"""A pattern that matches nothing: used when a keyword set has no entry for the region."""


def keyword_pattern(entries: Sequence[KeywordEntry], languages: Collection[str]) -> re.Pattern[str]:
    """One pattern matching any entry for `languages`, in the order the ruleset lists them."""
    chosen = [f"(?:{entry.pattern})" for entry in entries if entry.applies_to(languages)]
    return re.compile("|".join(chosen) or NEVER)


def compile_keywords(
    keywords: Mapping[str, Sequence[KeywordEntry]], languages: Collection[str]
) -> dict[str, re.Pattern[str]]:
    """Every keyword set of a ruleset, compiled for `languages`."""
    return {name: keyword_pattern(entries, languages) for name, entries in keywords.items()}
