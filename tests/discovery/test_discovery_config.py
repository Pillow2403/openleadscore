"""The ruleset's discovery section."""

from pathlib import Path

import pytest
import yaml

from openleadscore.enrich.fit.llm.version import FIT_SECTIONS
from openleadscore.scoring import RulesetError, load_ruleset, parse_ruleset, ruleset_version

WIG = Path(__file__).parents[2] / "rulesets/examples/wig_wholesale/ruleset.yaml"


def with_discovery(discovery: object) -> str:
    data = yaml.safe_load(WIG.read_text(encoding="utf-8"))
    data["discovery"] = discovery
    return yaml.safe_dump(data)


def test_wig_wholesale_looks_for_documented_tags_only() -> None:
    ruleset = load_ruleset(WIG)
    assert {name: [f.tags for f in t.osm] for name, t in ruleset.discovery.items()} == {
        "wig_shop": [{"shop": "wigs"}],
        "hairdresser": [{"shop": "hairdresser"}],
        "hair_supply": [{"shop": "hairdresser_supply"}],
    }
    for t in ruleset.discovery.values():
        assert "wiki.openstreetmap.org/wiki/Tag:" in t.source and "taginfo" in t.source


def test_discovery_changes_neither_version() -> None:
    ruleset = load_ruleset(WIG)
    without = ruleset.model_copy(update={"discovery": {}})
    assert ruleset_version(ruleset) == ruleset_version(without)
    assert "discovery" not in FIT_SECTIONS


@pytest.mark.parametrize(
    ("discovery", "message"),
    [
        ({"Wig Shop": {"osm": [{"tags": {"shop": "wigs"}}], "source": "x"}}, "lower snake case"),
        ({"wig": {"osm": [{"tags": {"shop": 'wigs"];out;'}}], "source": "x"}}, "letters, digits"),
        ({"wig": {"osm": [{"tags": {"sh op": "wigs"}}], "source": "x"}}, "letters, digits"),
        ({"wig": {"osm": [], "source": "x"}}, "at least 1"),
        ({"wig": {"osm": [{"tags": {}}], "source": "x"}}, "at least 1"),
        ({"wig": {"osm": [{"tags": {"shop": "wigs"}}], "source": ""}}, "at least 1"),
        ({"wig": {"osm": [{"tags": {"shop": "wigs"}}]}}, "source"),
    ],
)
def test_invalid_discovery_sections(discovery: object, message: str) -> None:
    with pytest.raises(RulesetError, match=message):
        parse_ruleset(with_discovery(discovery), source=str(WIG))
