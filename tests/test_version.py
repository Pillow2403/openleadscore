import tomllib
from importlib.metadata import version
from pathlib import Path

import openleadscore

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_version_matches_installed_metadata() -> None:
    assert openleadscore.__version__ == version("openleadscore")


def test_version_matches_pyproject() -> None:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    assert openleadscore.__version__ == project["version"]
