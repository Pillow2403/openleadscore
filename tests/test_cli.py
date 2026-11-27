import re
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from openleadscore import __version__
from openleadscore.cli import app

runner = CliRunner()

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")


def plain(text: str) -> str:
    """Remove ANSI styling that Rich adds when it detects CI (e.g. GITHUB_ACTIONS)."""
    return ANSI_ESCAPE.sub("", text)


def test_version_flag_prints_version_and_exits_zero() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == f"ols {__version__}"


def test_no_arguments_shows_help() -> None:
    result = runner.invoke(app, [])
    output = plain(result.output)
    assert "Usage" in output
    assert "--version" in output


def test_installed_entry_point_reports_version() -> None:
    ols_script = Path(sys.executable).parent / "ols"
    ols = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [str(ols_script), "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ols.returncode == 0
    assert ols.stdout.strip() == f"ols {__version__}"
