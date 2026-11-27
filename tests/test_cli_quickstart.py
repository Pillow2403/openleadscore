"""`ols quickstart` (BL-066): the whole pipeline on the fictional quickstart data, with the
network switched off, gives the expected labels; the fixtures serve `.example` domains only."""

import importlib.util
import json
import shutil
import socket
from pathlib import Path
from types import ModuleType

import httpx
import pytest
from typer.testing import CliRunner, Result

from openleadscore.cli import app
from openleadscore.enrich.fit.llm.provider import LlmRequest, LlmResponse, LlmResponseError
from openleadscore.quickstart.fixtures import (
    MODEL_SUFFIX,
    WARNING,
    FixtureError,
    FixtureProvider,
    FixtureWeb,
)
from openleadscore.store.sqlite import PATH_ENV

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples" / "quickstart"
CHECK = ROOT / "scripts" / "check_quickstart.py"


def load_check() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_quickstart", CHECK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = load_check()


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """No socket can connect and no name resolves; the working directory is empty."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the quickstart must not use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setenv(PATH_ENV, str(tmp_path / "default.sqlite"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(*args: str) -> Result:
    return CliRunner().invoke(app, ["quickstart", *args])


def test_the_quickstart_gives_the_expected_labels_offline(offline: Path) -> None:
    out = offline / "quickstart.xlsx"
    result = run("--out", str(out), "--fixtures", str(FIXTURES))
    assert result.exit_code == 0, result.output
    assert f"WARNING: {WARNING}." in result.stderr
    assert "Researched 10 fictional domains offline: 9 ok" in result.stdout
    assert "Labels: Hot 3, Cold 3, Warm 2, Needs Review 1, Excluded 1" in result.stdout
    assert check.main(["check", str(out)]) == 0
    assert not (offline / "default.sqlite").exists() and not (offline / ".ols").exists()


def test_the_quickstart_writes_csv_too_with_the_shipped_fixtures(offline: Path) -> None:
    out = offline / "quickstart.csv"
    result = run("--out", str(out))  # the default fixtures, whatever the working directory
    assert result.exit_code == 0, result.output
    assert "L-010," in out.read_text(encoding="utf-8")


def test_the_check_script_reports_every_difference(offline: Path) -> None:
    out = offline / "q.xlsx"
    assert run("--out", str(out), "--fixtures", str(FIXTURES)).exit_code == 0
    wanted = offline / "expected.csv"
    text = (FIXTURES / "expected.csv").read_text(encoding="utf-8")
    wanted.write_text(text.replace("L-002,Hot,65", "L-002,Warm,65") + "L-099,Cold,0\n", "utf-8")
    assert check.main(["check", str(out), str(wanted)]) == 1
    found = check.leads(out)
    assert check.problems(found, check.expected(wanted)) == [
        "L-002: expected ('Warm', 65), found ('Hot', 65)",
        "L-099: expected ('Cold', 0), found None",
    ]


def copy_fixtures(tmp_path: Path) -> Path:
    target = tmp_path / "qs"
    shutil.copytree(FIXTURES, target)
    manifest = target / "quickstart.yaml"
    ruleset = ROOT / "rulesets/examples/specialty_coffee_wholesale/ruleset.yaml"
    manifest.write_text(f"ruleset: {ruleset}\nas_of: 2026-11-15T00:00:00Z\n", encoding="utf-8")
    return target


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: (d / "sites" / "real-shop.com").mkdir(), "'real-shop.com' is not a .example"),
        (lambda d: (d / "answers" / "x.example.json").write_text("{}"), "must be a list"),
        (lambda d: (d / "quickstart.yaml").write_text("ruleset: r.yaml\n"), "as_of"),
        (lambda d: shutil.rmtree(d / "answers"), "no recorded answers directory"),
        (lambda d: shutil.rmtree(d / "sites"), "no fixture websites directory"),
        (
            lambda d: (d / "leads.csv").write_text(
                "source_id,company,country,website\nX-1,Real,US,real-shop.com\n"
            ),
            "serve .example domains only: ['real-shop.com']",
        ),
    ],
)
def test_bad_fixtures_stop_before_any_research(offline: Path, change: object, message: str) -> None:
    fixtures = copy_fixtures(offline)
    change(fixtures)  # type: ignore[operator]
    result = run("--out", str(offline / "q.xlsx"), "--fixtures", str(fixtures))
    assert result.exit_code == 2 and message in result.stderr
    assert not (offline / "q.xlsx").exists()


def test_an_unknown_output_type_and_a_ruleset_without_llm(offline: Path) -> None:
    bad = run("--out", str(offline / "q.pdf"), "--fixtures", str(FIXTURES))
    assert bad.exit_code == 2
    fixtures = copy_fixtures(offline)
    text = (ROOT / "rulesets/examples/specialty_coffee_wholesale/ruleset.yaml").read_text("utf-8")
    start, end = text.index("\nllm:"), text.index("\ngroups:")
    (fixtures / "no_llm.yaml").write_text(text[:start] + "\n" + text[end:], encoding="utf-8")
    (fixtures / "quickstart.yaml").write_text(
        "ruleset: no_llm.yaml\nas_of: 2026-11-15T00:00:00Z\n", encoding="utf-8"
    )
    result = run("--out", str(offline / "q.xlsx"), "--fixtures", str(fixtures))
    assert result.exit_code == 2 and "has no llm section" in result.stderr


def test_the_fixture_web_serves_its_pages_only() -> None:
    web = FixtureWeb(FIXTURES / "sites")

    def get(url: str) -> httpx.Response:
        return web.handle(httpx.Request("GET", url))

    assert get("https://lanternstreet.example/").status_code == 200
    assert get("https://lanternstreet.example/menu").status_code == 200
    for url in (
        "https://lanternstreet.example/robots.txt",
        "https://lanternstreet.example/a/b",
        "https://lanternstreet.example/missing",
        "https://example.com/",
    ):
        assert get(url).status_code == 404, url
    assert web.resolve("lanternstreet.example", 443)
    with pytest.raises(OSError, match="not a fixture domain"):
        web.resolve("example.com", 443)


def test_the_fixture_provider_answers_in_turn_and_names_itself(tmp_path: Path) -> None:
    from pydantic import BaseModel

    class Answer(BaseModel):
        n: int

    (tmp_path / "a.example.json").write_text(json.dumps([{"n": 1}, {"n": 2}]), "utf-8")
    provider = FixtureProvider(tmp_path)

    def ask(domain: str) -> LlmResponse:
        request = LlmRequest("m", "i", f"Domain being researched: {domain}\n", Answer, "low", 9)
        return provider.complete(request)

    replies = [ask("a.example") for _ in range(3)]
    assert [r.parsed for r in replies] == [Answer(n=1), Answer(n=2), Answer(n=1)]
    assert replies[0].served_model == "m" + MODEL_SUFFIX
    with pytest.raises(LlmResponseError, match=r"no recorded answer for b\.example"):
        ask("b.example")
    assert provider.probe("m", 5).served_model == "m" + MODEL_SUFFIX
    with pytest.raises(FixtureError, match=r"not a \.example domain"):
        (tmp_path / "real.com.json").write_text("[{}]", "utf-8")
        FixtureProvider(tmp_path)
