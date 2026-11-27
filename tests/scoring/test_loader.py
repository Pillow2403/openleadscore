from pathlib import Path

import pytest

from openleadscore.scoring import RulesetError, load_ruleset, parse_ruleset
from support import WIG_PATH


def test_loads_the_example_ruleset() -> None:
    ruleset = load_ruleset(WIG_PATH)
    assert ruleset.profile == "wig_wholesale"
    assert [rule.id for rule in ruleset.fit_rules] == [
        "F-TYPE",
        "F-BRAND",
        "F-ASSOC",
        "F-RATING",
        "F-SEGMENT",
    ]


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(RulesetError, match="cannot read file"):
        load_ruleset(tmp_path / "missing.yaml")


def test_yaml_syntax_error_reports_the_position() -> None:
    with pytest.raises(RulesetError, match=r"YAML error(.|\n)*line 2, column 14"):
        parse_ruleset("profile: x\ndescription: [a\n  b: c]\n")


def test_duplicate_keys_are_rejected() -> None:
    with pytest.raises(RulesetError, match="duplicate key 'profile'"):
        parse_ruleset("profile: a\nprofile: b\n")


def test_top_level_must_be_a_mapping() -> None:
    with pytest.raises(RulesetError, match="top level must be a mapping"):
        parse_ruleset("- profile: a\n")


def test_validation_errors_name_the_location_and_source(tmp_path: Path) -> None:
    text = WIG_PATH.read_text(encoding="utf-8").replace("window_days: 90", "window_days: -1")
    path = tmp_path / "broken.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RulesetError) as excinfo:
        load_ruleset(path)
    assert excinfo.value.source == str(path)
    assert excinfo.value.problems == ("engagement.window_days: Input should be greater than 0",)
    assert str(path) in str(excinfo.value)


def test_every_problem_is_listed() -> None:
    with pytest.raises(RulesetError) as excinfo:
        parse_ruleset("profile: x\n")
    missing = {p.split(":")[0] for p in excinfo.value.problems}
    assert {"description", "fit_fields", "fit_rules", "score", "labels"} <= missing


def test_cross_reference_problems_are_readable() -> None:
    text = WIG_PATH.read_text(encoding="utf-8").replace("field: segment\n", "field: segmnt\n")
    with pytest.raises(RulesetError) as excinfo:
        parse_ruleset(text)
    assert excinfo.value.problems == ("(ruleset): fit rule F-SEGMENT: unknown field 'segmnt'",)
