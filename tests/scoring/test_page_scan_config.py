"""Ruleset validation of page-scan settings and region countries."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from openleadscore.scoring import Ruleset, ruleset_version
from support import wig_data

Data = dict[str, Any]
WIG_WHOLESALE_VERSION = "397a87efa135551bd2cfda794b52b26b4abed596646340806c74f4c837b27ad5"


def scan(d: Data) -> Data:
    found: Data = d["page_scan"]
    return found


CASES: list[tuple[str, Callable[[Data], None], str]] = [
    (
        "unknown page kind",
        lambda d: scan(d)["link_words"].update(blog=[{"lang": "*", "words": ["blog"]}]),
        "page_scan.link_words: unknown page kind 'blog'",
    ),
    (
        "upper-case link word",
        lambda d: scan(d)["link_words"]["shop"].append({"lang": "en", "words": ["Wigs"]}),
        "link words must be lower case and not blank: ['Wigs']",
    ),
    (
        "empty link words",
        lambda d: scan(d)["link_words"]["shop"].append({"lang": "en", "words": []}),
        "at least 1 item",
    ),
    (
        "mentions of a field without name patterns",
        lambda d: scan(d)["mentions"].update(field="business_type"),
        "page_scan.mentions: field 'business_type' needs a quote_in_page verifier",
    ),
    (
        "mentions of an unknown field",
        lambda d: scan(d)["mentions"].update(field="nope"),
        "page_scan.mentions: field 'nope'",
    ),
    (
        "zero mentions",
        lambda d: scan(d)["mentions"].update(max_per_value=0),
        "greater than 0",
    ),
    (
        "invalid association pattern",
        lambda d: scan(d)["associations"]["name_patterns"].update(Bad="(unclosed"),
        "invalid regular expression '(unclosed'",
    ),
    (
        "unknown page_scan key",
        lambda d: scan(d).update(images=True),
        "Extra inputs are not permitted",
    ),
    (
        "lower-case ISO code",
        lambda d: d["regions"]["EU"]["countries"].append("de"),
        "String should match pattern",
    ),
    (
        "country name with capitals",
        lambda d: d["regions"]["US"]["country_names"].append("America"),
        "country_names must be lower case without outer spaces: ['America']",
    ),
    (
        "country in two regions",
        lambda d: d["regions"]["US"].update(countries=["DE"]),
        "country 'DE' belongs to several regions: ['US', 'EU']",
    ),
]


@pytest.mark.parametrize(("change", "message"), [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_invalid_page_scan_config_is_rejected(change: Callable[[Data], None], message: str) -> None:
    data = wig_data()
    change(data)
    with pytest.raises(ValidationError) as excinfo:
        Ruleset.model_validate(data)
    assert message in str(excinfo.value)


def test_link_words_may_list_several_languages() -> None:
    data = wig_data()
    scan(data)["link_words"]["about"] = [{"lang": ["de", "nl"], "words": ["team"]}]
    assert Ruleset.model_validate(data).page_scan.link_words["about"][0].applies_to(["nl"])


def test_page_scan_and_countries_do_not_change_the_ruleset_version() -> None:
    # They shape the downloaded content and the region; the fit stage versions them.
    data = wig_data()
    del data["page_scan"]
    data["regions"]["US"].pop("country_names")
    data["regions"]["EU"]["countries"] = ["DE"]
    assert ruleset_version(Ruleset.model_validate(data)) == WIG_WHOLESALE_VERSION
