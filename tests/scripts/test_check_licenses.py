import importlib.util
import io
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

PATH = Path(__file__).resolve().parents[2] / "scripts" / "check_licenses.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_licenses", PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lic = load()


@pytest.mark.parametrize(
    "name",
    [
        "MIT",
        "MIT License",
        "BSD-3-Clause",
        "BSD License",
        "Apache-2.0",
        "Apache Software License",
        "ISC License (ISCL)",
        "PSF-2.0",
        "Python Software Foundation License",
        "Mozilla Public License 2.0 (MPL 2.0)",
        "MPL-2.0",
        "LGPL-2.1-only",
        "GNU Lesser General Public License v2 (LGPLv2)",
        "Apache-2.0 OR BSD-2-Clause",
        "Apache-2.0 AND CNRI-Python",
        "MIT License; BSD License",
    ],
)
def test_allowed(name: str) -> None:
    assert lic.allowed(name)


@pytest.mark.parametrize(
    "name",
    [
        "GPL-3.0-or-later",
        "GNU General Public License v3 (GPLv3)",
        "AGPL-3.0",
        "GNU Affero General Public License v3",
        "UNKNOWN",
        "",
        "Proprietary",
        "Apache-2.0 AND GPL-3.0",
        "MIT License; GPLv2",
        "GPL-2.0 OR GPL-3.0",
    ],
)
def test_rejected(name: str) -> None:
    assert not lic.allowed(name)


def test_or_needs_one_allowed_choice() -> None:
    assert lic.allowed("GPL-3.0 OR MIT")


def run(packages: list[dict[str, str]], monkeypatch: pytest.MonkeyPatch) -> int:
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(packages)))
    code: int = lic.main()
    return code


def test_main_passes_and_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ok = [{"Name": "a", "Version": "1", "License": "MIT"}]
    assert run(ok, monkeypatch) == 0
    assert "all dependency licenses are allowed" in capsys.readouterr().out
    bad = [
        *ok,
        {"Name": "b", "Version": "2", "License": "GPL-3.0"},
        {"Name": "c", "Version": "3", "License": ""},
    ]
    assert run(bad, monkeypatch) == 1
    assert capsys.readouterr().out.splitlines() == [
        "license not allowed: b 2: GPL-3.0",
        "license not allowed: c 3: UNKNOWN",
    ]
