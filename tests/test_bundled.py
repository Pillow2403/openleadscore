"""The data that ships with openleadscore (BL-067): found in a source checkout and, under
`_data/`, in an installed wheel; every path the wheel maps exists."""

import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from openleadscore import bundled
from openleadscore.cli import app

ROOT = Path(__file__).resolve().parents[1]


def test_a_source_checkout_reads_the_repository() -> None:
    assert bundled.data_root() == ROOT
    assert bundled.quickstart_fixtures() == ROOT / "examples" / "quickstart"
    assert list(bundled.example_rulesets()) == [
        "specialty_coffee_wholesale",
        "wig_wholesale",
        "wig_wholesale_discovery",
    ]


def test_an_installed_wheel_reads_its_packaged_copy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    packaged = tmp_path / bundled.PACKAGED
    (packaged / "rulesets" / "examples" / "tea").mkdir(parents=True)
    (packaged / "rulesets" / "examples" / "tea" / "ruleset.yaml").write_text("x", "utf-8")
    monkeypatch.setattr(bundled, "files", lambda package: tmp_path)
    assert bundled.data_root() == packaged
    assert bundled.example_rulesets() == {
        "tea": packaged / "rulesets" / "examples" / "tea" / "ruleset.yaml"
    }


def test_every_path_the_wheel_maps_exists_and_keeps_the_repository_layout() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    mapped = config["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    for source, target in mapped.items():
        assert (ROOT / source).exists(), source
        assert target == f"openleadscore/{bundled.PACKAGED}/{source}"
    assert {"rulesets/examples", "examples/quickstart"} <= set(mapped)


def test_the_examples_command_lists_name_and_path() -> None:
    result = CliRunner().invoke(app, ["ruleset", "examples"])
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines[0].split("\t") == [
        "specialty_coffee_wholesale",
        str(ROOT / "rulesets/examples/specialty_coffee_wholesale/ruleset.yaml"),
    ]
    assert len(lines) == 3
