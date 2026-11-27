import pytest

from openleadscore.enrich.fit.fetch.link_words import LINK_KINDS
from openleadscore.enrich.fit.page_scan import page_scan
from openleadscore.scoring import Ruleset
from support import wig, wig_data


def test_kinds_in_classification_order() -> None:
    assert tuple(page_scan(wig(), "US").link_words) == LINK_KINDS


def test_eu_adds_language_words_to_the_us_words() -> None:
    us, eu = page_scan(wig(), "US").link_words, page_scan(wig(), "EU").link_words
    for kind in LINK_KINDS:
        assert set(us[kind]) < set(eu[kind])
    assert "wig" in us["shop"] and "perruques" not in us["shop"] and "perruques" in eu["shop"]


def test_mentions_use_the_brand_name_patterns() -> None:
    scan = page_scan(wig(), "US")
    assert list(scan.mention_patterns) == ["Aderans", "Ellen Wille", "Jon Renau"]
    assert (scan.max_mentions, scan.snippet_chars) == (5, 120)
    assert scan.association_domains["ahlc.org"] == "American Hair Loss Council"
    assert scan.max_association_hits == 5


def test_without_page_scan_settings_only_generic_words() -> None:
    data = wig_data()
    del data["page_scan"]
    scan = page_scan(Ruleset.model_validate(data), "US")
    assert "wig" not in scan.link_words["shop"] and "shop" in scan.link_words["shop"]
    assert scan.mention_patterns == {} and scan.association_domains == {}
    assert scan.max_mentions == 0 and scan.max_association_hits == 0


def test_unknown_region() -> None:
    with pytest.raises(ValueError, match="region 'XX' is not declared"):
        page_scan(wig(), "XX")
