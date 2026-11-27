"""`extends`: a ruleset built on another one (ADR-0016)."""

from pathlib import Path

import pytest

from openleadscore.enrich.fit.llm.prompt import load_prompt_files
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.llm.version import fit_version
from openleadscore.scoring import (
    Ruleset,
    RulesetError,
    load_ruleset,
    parse_ruleset,
    ruleset_dir,
    ruleset_version,
)
from support import DISCOVERY_PATH, WIG_PATH, wig, wig_discovery


def versions(path: Path) -> dict[str, str]:
    ruleset = load_ruleset(path)
    assert ruleset.llm is not None
    settings = LlmSettings(service_tier=ruleset.llm.service_tier)
    prompt = load_prompt_files(ruleset_dir(path), ruleset)
    return {
        r: fit_version(ruleset, r, prompt, settings.runs, settings.model) for r in ruleset.regions
    }


def test_the_discovery_profile_shares_the_fit_version_of_wig_wholesale() -> None:
    assert versions(DISCOVERY_PATH) == versions(WIG_PATH)
    assert ruleset_dir(DISCOVERY_PATH) == WIG_PATH.parent  # the guide of wig_wholesale
    assert wig_discovery().description == wig().description  # it opens the generated prompt


def test_given_sections_replace_inherited_ones_and_null_removes() -> None:
    child, base = wig_discovery(), wig()
    assert (child.profile, child.extends) == (
        "wig_wholesale_discovery",
        "../wig_wholesale/ruleset.yaml",
    )
    assert child.engagement is None and child.readiness is not None
    assert "no_contact_info" in base.exclusions and "no_contact_info" not in child.exclusions
    for section in (
        "fit_fields",
        "fit_rules",
        "groups",
        "score",
        "regions",
        "llm",
        "keywords",
        "page_scan",
        "domain_exclusions",
        "fit_exclusions",
        "discovery",
    ):
        assert getattr(child, section) == getattr(base, section), section  # fmt: skip
    thresholds = {r.label: getattr(r.when, "total_gte", None) for r in child.labels}
    assert thresholds["Warm"] == 35
    assert {r.label: getattr(r.when, "total_gte", None) for r in base.labels}["Warm"] == 40
    assert [r.label for r in child.labels] == [r.label for r in base.labels]
    assert [r for r in child.labels if r.label != "Warm"] == [
        r for r in base.labels if r.label != "Warm"
    ]  # R-15: only the Warm threshold differs
    assert ruleset_version(child) != ruleset_version(base)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_chain_and_an_overridden_llm(tmp_path: Path) -> None:
    middle = write(tmp_path / "a" / "middle.yaml", f"extends: {DISCOVERY_PATH}\nprofile: middle\n")
    leaf = write(tmp_path / "b" / "leaf.yaml", "extends: ../a/middle.yaml\nprofile: leaf\n")
    assert load_ruleset(leaf).readiness == wig_discovery().readiness
    assert ruleset_dir(leaf) == WIG_PATH.parent
    llm = wig().model_dump(mode="json")["llm"]
    own = write(tmp_path / "c" / "own.yaml", f"extends: {middle}\nprofile: own\nllm: {llm}\n")
    assert ruleset_dir(own) == own.parent  # its own prompt files


def test_a_cycle_is_an_error(tmp_path: Path) -> None:
    write(tmp_path / "a.yaml", "extends: b.yaml\nprofile: a\n")
    write(tmp_path / "b.yaml", "extends: a.yaml\nprofile: b\n")
    with pytest.raises(RulesetError, match="extends forms a cycle") as excinfo:
        load_ruleset(tmp_path / "a.yaml")
    assert "a.yaml -> " in str(excinfo.value) and str(excinfo.value).count("a.yaml") >= 2
    write(tmp_path / "self.yaml", "extends: self.yaml\nprofile: s\n")
    with pytest.raises(RulesetError, match="cycle"):
        load_ruleset(tmp_path / "self.yaml")


def test_a_missing_or_invalid_base_is_an_error(tmp_path: Path) -> None:
    missing = write(tmp_path / "x.yaml", "extends: nowhere.yaml\nprofile: x\n")
    with pytest.raises(RulesetError, match="cannot read file") as excinfo:
        load_ruleset(missing)
    assert "nowhere.yaml" in excinfo.value.source
    wrong = write(tmp_path / "y.yaml", "extends: [a, b]\nprofile: y\n")
    with pytest.raises(RulesetError, match="must be the path of a ruleset file"):
        load_ruleset(wrong)
    broken = write(tmp_path / "z.yaml", f"extends: {WIG_PATH}\nengagement: null\n")
    with pytest.raises(RulesetError, match="either engagement or readiness"):
        load_ruleset(broken)  # removed engagement and no readiness


def test_extends_needs_a_file() -> None:
    with pytest.raises(RulesetError, match="extends needs a ruleset file"):
        parse_ruleset(f"extends: {WIG_PATH}\nprofile: x\n")


def test_a_ruleset_without_extends_has_none() -> None:
    assert wig().extends is None
    assert isinstance(wig_discovery(), Ruleset)


WIG_FIT_VERSIONS = {
    "US": "3124ce2da00932f878399c919649318847bfd1007f3b0043eb44d3bb0ee06438",
    "EU": "b32fb447f792d4ea2bf0a5d9968586c8e9733f6518345e0265a7a8de19010d3a",
}
DISCOVERY_VERSION = "7af85113b4b9acb88cab8afbdb48f0f9ec79bb8a82f665f71166c6c1d99f0884"  # R-15


def test_fit_versions_and_the_discovery_ruleset_version_are_locked() -> None:
    assert versions(WIG_PATH) == WIG_FIT_VERSIONS  # since R-18; shared with discovery
    assert ruleset_version(wig_discovery()) == DISCOVERY_VERSION
