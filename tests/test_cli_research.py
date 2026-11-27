import csv
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from openleadscore.cli import app
from openleadscore.cli import research as research_cli
from openleadscore.enrich.fit.llm.provider import LLMProvider
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.store.sqlite import SqliteStore
from research_support import DOMAINS, FakeOpenAI, web
from support import WIG_PATH

runner = CliRunner()


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, FakeOpenAI]:
    """A migrated database, a domains file, a fictional web and a fake OpenAI account."""
    db = tmp_path / "ols.sqlite"
    assert runner.invoke(app, ["db", "migrate", "--db", str(db)]).exit_code == 0
    (tmp_path / "domains.txt").write_text(
        "\n".join(f"{d},United States" for d in DOMAINS), encoding="utf-8"
    )
    site, ai = web(*DOMAINS), FakeOpenAI()
    monkeypatch.setattr(research_cli, "make_fetcher", site.fetcher)

    def provider(api_key: str, settings: LlmSettings) -> LLMProvider:
        assert api_key == "sk-test-not-a-key"
        return ai.provider()

    monkeypatch.setattr(research_cli, "make_provider", provider)
    monkeypatch.setenv(research_cli.KEY_ENV, "sk-test-not-a-key")
    return tmp_path, ai


def args(folder: Path, *extra: str) -> list[str]:
    return [
        "research",
        "--domains-file", str(folder / "domains.txt"),
        "--ruleset", str(WIG_PATH),
        "--db", str(folder / "ols.sqlite"),
        "--reports-dir", str(folder / "raw"),
        *extra,
    ]  # fmt: skip


def test_live_run_then_cache_and_csv(setup: tuple[Path, FakeOpenAI]) -> None:
    folder, ai = setup
    first = runner.invoke(app, args(folder, "--budget-usd", "0.5"))
    assert first.exit_code == 0, first.output
    assert "New LLM research: 3 domains, 9 calls; ok 3" in first.stdout
    assert "sk-test" not in first.output
    second = runner.invoke(app, args(folder, "--budget-usd", "0.5"))
    assert second.exit_code == 0 and "Cache: 3 used" in second.stdout
    assert ai.llm_calls == 9
    bodies = [json.loads(r.content) for r in ai.requests]
    research = [b for b in bodies if b["input"] != "Reply with OK."]
    assert len(research) == 9 and {b.get("service_tier") for b in research} == {"default"}
    # The preflight probe sends no tier, as in the original.
    assert all("service_tier" not in b for b in bodies if b["input"] == "Reply with OK.")
    reports = list((folder / "raw").glob("research-*.csv"))
    assert len(reports) == 2
    rows = list(csv.DictReader(reports[0].open(encoding="utf-8")))
    assert {r["domain"] for r in rows} == set(DOMAINS)


def test_dry_run_needs_no_key_and_makes_no_llm_call(
    setup: tuple[Path, FakeOpenAI], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, ai = setup
    monkeypatch.delenv(research_cli.KEY_ENV)
    result = runner.invoke(app, args(folder, "--dry-run", "--region", "US"))
    assert result.exit_code == 0, result.output
    assert "Estimated LLM cost for 3 domains" in result.stdout and ai.requests == []
    with SqliteStore(folder / "ols.sqlite") as store:
        assert len(store.snapshots(DOMAINS[0])) == 1 and store.fit_history(DOMAINS[0]) == ()


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ((), "--budget-usd is required unless --dry-run is given"),
        (("--budget-usd", "0"), "--budget-usd must be above 0"),
        (("--dry-run", "--region", "APAC"), "unknown region 'APAC'; the ruleset has US, EU"),
    ],
)
def test_bad_options_are_refused(
    setup: tuple[Path, FakeOpenAI], extra: tuple[str, ...], message: str
) -> None:
    folder, _ = setup
    result = runner.invoke(app, args(folder, *extra))
    assert result.exit_code == 2 and message in result.stderr


def test_a_live_run_needs_the_key_variable(
    setup: tuple[Path, FakeOpenAI], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, _ = setup
    monkeypatch.delenv(research_cli.KEY_ENV)
    result = runner.invoke(app, args(folder, "--budget-usd", "0.5"))
    assert result.exit_code == 2 and "OPENAI_API_KEY is not set" in result.stderr


def test_bad_files_are_refused(setup: tuple[Path, FakeOpenAI]) -> None:
    folder, _ = setup
    (folder / "domains.txt").write_text("not a domain\n", encoding="utf-8")
    result = runner.invoke(app, args(folder, "--dry-run"))
    assert result.exit_code == 2 and "line 1" in result.stderr
    no_llm = folder / "no_llm.yaml"
    text = WIG_PATH.read_text(encoding="utf-8")
    no_llm.write_text(text[: text.index("llm:")] + text[text.index("groups:") :], encoding="utf-8")
    (folder / "domains.txt").write_text(f"{DOMAINS[0]},us\n", encoding="utf-8")
    result = runner.invoke(app, [*args(folder, "--dry-run"), "--ruleset", str(no_llm)])
    assert result.exit_code == 2 and "the ruleset has no llm section" in result.stderr


def test_a_missing_or_old_database_asks_for_migrate(setup: tuple[Path, FakeOpenAI]) -> None:
    folder, _ = setup
    missing = runner.invoke(app, [*args(folder, "--dry-run"), "--db", str(folder / "none.db")])
    assert missing.exit_code == 1 and "run `ols db migrate` first" in missing.stderr
    SqliteStore(folder / "empty.db").close()
    old = runner.invoke(app, [*args(folder, "--dry-run"), "--db", str(folder / "empty.db")])
    assert old.exit_code == 1 and "3 pending migration(s)" in old.stderr


def test_a_failed_run_exits_1(
    setup: tuple[Path, FakeOpenAI], monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx2

    folder, _ = setup
    refusing = FakeOpenAI(
        script=[
            httpx2.Response(429, json={"error": {"message": "x", "code": "insufficient_quota"}})
        ]
    )
    monkeypatch.setattr(research_cli, "make_provider", lambda key, settings: refusing.provider())
    result = runner.invoke(app, args(folder, "--budget-usd", "0.5"))
    assert result.exit_code == 1 and "Stopped: quota_exhausted" in result.stdout


def test_make_helpers_build_real_clients() -> None:
    fetcher = research_cli.make_fetcher()
    fetcher.close()
    assert research_cli.make_provider("sk-test-not-a-key", LlmSettings()) is not None


def test_parallel_options_reach_the_run_and_sigterm_stops_it(
    setup: tuple[Path, FakeOpenAI], monkeypatch: pytest.MonkeyPatch
) -> None:
    import signal

    folder, _ = setup
    previous = signal.getsignal(signal.SIGTERM)
    try:
        extra = ("--dry-run", "--workers", "2", "--time-limit", "5", "--limit", "1")
        result = runner.invoke(app, args(folder, *extra))
        assert signal.getsignal(signal.SIGTERM) is research_cli.exit_on_sigterm
    finally:
        signal.signal(signal.SIGTERM, previous)
    assert result.exit_code == 0, result.output
    assert "Domains: 3; done 1; not done 2" in result.stdout
    with SqliteStore(folder / "ols.sqlite") as store:
        run_id = next((folder / "raw").glob("research-*.csv")).stem.removeprefix("research-")
        params = store.get_run(run_id).params
    assert (params["workers"], params["time_limit_minutes"], params["limit"]) == (2, 5.0, 1)
    with pytest.raises(SystemExit, match="received signal 15"):
        research_cli.exit_on_sigterm(signal.SIGTERM, None)


@pytest.mark.parametrize("extra", [("--workers", "0"), ("--time-limit", "0"), ("--limit", "0")])
def test_bad_parallel_options_are_refused(
    setup: tuple[Path, FakeOpenAI], extra: tuple[str, str]
) -> None:
    folder, _ = setup
    result = runner.invoke(app, args(folder, "--dry-run", *extra))
    assert result.exit_code == 2 and "--workers and --limit must be at least 1" in result.stderr


def test_an_unexpected_domain_error_exits_1(
    setup: tuple[Path, FakeOpenAI], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, _ = setup

    def broken(self: object, domain: str) -> object:
        raise RuntimeError("disk full")

    from openleadscore.enrich.fit.fetch.http import Fetcher

    monkeypatch.setattr(Fetcher, "homepage", broken)
    result = runner.invoke(app, args(folder, "--dry-run"))
    assert result.exit_code == 1
    assert "Unexpected errors (not cached, the domain stays to do): 3" in result.stdout
