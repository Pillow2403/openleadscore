from typing import Any

from openleadscore.scoring import Ruleset, ruleset_version
from support import wig, wig_data

# Pinned on purpose: a change here means scores may change. Record it in docs/rule_changes.md.
WIG_WHOLESALE_VERSION = "397a87efa135551bd2cfda794b52b26b4abed596646340806c74f4c837b27ad5"


def version_of(data: dict[str, Any]) -> str:
    return ruleset_version(Ruleset.model_validate(data))


def test_example_ruleset_version_is_pinned() -> None:
    assert ruleset_version(wig()) == WIG_WHOLESALE_VERSION


def test_version_is_a_sha256_hex_digest() -> None:
    version = ruleset_version(wig())
    assert len(version) == 64
    assert set(version) <= set("0123456789abcdef")


def test_spelling_out_defaults_does_not_change_the_version() -> None:
    data = wig_data()
    for rule in data["fit_rules"]:
        rule.setdefault("enabled", True)
    data["fit_fields"]["segment"]["enabled"] = True
    assert version_of(data) == WIG_WHOLESALE_VERSION


def test_key_order_does_not_change_the_version() -> None:
    data = wig_data()
    data["engagement"]["points"] = dict(reversed(data["engagement"]["points"].items()))
    assert version_of(data) == WIG_WHOLESALE_VERSION


def test_fit_stage_settings_do_not_change_the_version() -> None:
    # Questions, verifiers, keywords and regions shape fit values; they belong to fit_version.
    data = wig_data()
    data["description"] = "Another description."
    data["fit_fields"]["segment"]["question"] = "Which segment?"
    data["fit_fields"]["segment"]["verifiers"].pop()
    data["keywords"]["sale_words"] = [{"lang": "en", "pattern": r"\bsale\b"}]
    data["regions"]["EU"]["languages"] = ["en", "de"]
    assert version_of(data) == WIG_WHOLESALE_VERSION


def test_points_change_the_version() -> None:
    data = wig_data()
    data["fit_rules"][0]["points"]["wig_specialist"] = 30
    assert version_of(data) != WIG_WHOLESALE_VERSION


def test_declared_values_change_the_version() -> None:
    data = wig_data()
    brands = data["fit_fields"]["competitor_brands"]
    brands["values"].append("Another Brand")
    brands["verifiers"][-1]["quote_in_page"]["name_patterns"]["Another Brand"] = r"\banother\b"
    assert version_of(data) != WIG_WHOLESALE_VERSION


def test_label_order_changes_the_version() -> None:
    data = wig_data()
    hot, warm = data["labels"][2], data["labels"][3]
    data["labels"][2], data["labels"][3] = warm, hot
    assert version_of(data) != WIG_WHOLESALE_VERSION
