"""The page-scan settings of a ruleset, resolved for one region."""

from dataclasses import dataclass, field

from openleadscore.enrich.fit.fetch.link_words import ANY_LANGUAGE, GENERIC_LINK_WORDS, LINK_KINDS
from openleadscore.scoring.integrity import mention_patterns
from openleadscore.scoring.ruleset import Ruleset


@dataclass(frozen=True, slots=True)
class PageScan:
    """What to look for in the pages of one website. Empty settings find nothing."""

    link_words: dict[str, tuple[str, ...]] = field(default_factory=dict)
    mention_patterns: dict[str, str] = field(default_factory=dict)
    max_mentions: int = 0
    snippet_chars: int = 0
    association_domains: dict[str, str] = field(default_factory=dict)
    association_patterns: dict[str, str] = field(default_factory=dict)
    max_association_hits: int = 0


def page_scan(ruleset: Ruleset, region: str) -> PageScan:
    """Generic link words plus the ruleset's, for the languages of `region`; mentions and
    association signals as the ruleset declares them."""
    if region not in ruleset.regions:
        raise ValueError(f"region {region!r} is not declared in ruleset {ruleset.profile!r}")
    languages = ruleset.regions[region].languages
    config = ruleset.page_scan
    words = {
        kind: tuple(
            word
            for lang, kind_words in GENERIC_LINK_WORDS[kind]
            if lang == ANY_LANGUAGE or lang in languages
            for word in kind_words
        )
        + tuple(
            word
            for entry in config.link_words.get(kind, ())
            if entry.applies_to(languages)
            for word in entry.words
        )
        for kind in LINK_KINDS
    }
    mentions, associations = config.mentions, config.associations
    return PageScan(
        link_words=words,
        mention_patterns=mention_patterns(ruleset) or {},
        max_mentions=mentions.max_per_value if mentions else 0,
        snippet_chars=mentions.snippet_chars if mentions else 0,
        association_domains=dict(associations.domains) if associations else {},
        association_patterns=dict(associations.name_patterns) if associations else {},
        max_association_hits=associations.max_per_page if associations else 0,
    )
