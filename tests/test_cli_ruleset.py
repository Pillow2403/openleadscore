from pathlib import Path

from typer.testing import CliRunner

from openleadscore.cli import app
from openleadscore.scoring import load_ruleset, ruleset_version
from support import DISCOVERY_PATH, SCHEMA_PATH, WIG_PATH
from test_cli import plain

runner = CliRunner()


def test_validate_reports_ok() -> None:
    result = runner.invoke(app, ["ruleset", "validate", str(WIG_PATH)])
    assert result.exit_code == 0
    assert "OK" in result.stdout
    assert "profile wig_wholesale, 5 fit rules, 5 engagement types, 5 labels" in result.stdout


def test_validate_reports_problems_and_fails(tmp_path: Path) -> None:
    broken = tmp_path / "broken.yaml"
    broken.write_text(
        WIG_PATH.read_text(encoding="utf-8").replace("window_days: 90", "window_days: 0"),
        encoding="utf-8",
    )
    result = runner.invoke(app, ["ruleset", "validate", str(broken)])
    assert result.exit_code == 1
    assert "engagement.window_days: Input should be greater than 0" in result.stderr
    assert result.stdout == ""


def test_validate_missing_file_fails(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ruleset", "validate", str(tmp_path / "missing.yaml")])
    assert result.exit_code == 1
    assert "cannot read file" in result.stderr


def test_version_prints_the_ruleset_version() -> None:
    result = runner.invoke(app, ["ruleset", "version", str(WIG_PATH)])
    assert result.exit_code == 0
    assert result.stdout.strip() == ruleset_version(load_ruleset(WIG_PATH))


def test_schema_prints_the_committed_schema() -> None:
    result = runner.invoke(app, ["ruleset", "schema"])
    assert result.exit_code == 0
    assert result.stdout == SCHEMA_PATH.read_text(encoding="utf-8")


def test_ruleset_without_command_shows_help() -> None:
    result = runner.invoke(app, ["ruleset"])
    assert "validate" in plain(result.output)


def test_validate_a_readiness_ruleset() -> None:
    result = runner.invoke(app, ["ruleset", "validate", str(DISCOVERY_PATH)])
    assert result.exit_code == 0
    assert (
        "profile wig_wholesale_discovery, 5 fit rules, 4 readiness signals, 5 labels"
        in result.stdout
    )
