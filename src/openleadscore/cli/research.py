"""`ols research`: fit research of the domains in a file (BL-037).

The OpenAI key is read from the `OPENAI_API_KEY` environment variable (only its presence is
checked; it is never printed). Live runs need `--budget-usd`; `--dry-run` fetches, stores
snapshots and estimates the cost without any LLM call. A SIGTERM stops the run like Ctrl-C, so it
is recorded as failed.
"""

import os
import random
import signal
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType
from typing import Annotated

import typer

from openleadscore.enrich.fit.fetch.http import Fetcher
from openleadscore.enrich.fit.llm.budget import Budget
from openleadscore.enrich.fit.llm.calls import Pricing
from openleadscore.enrich.fit.llm.cost import load_prices
from openleadscore.enrich.fit.llm.openai_provider import OpenAIProvider, create_client
from openleadscore.enrich.fit.llm.prompt import PromptError, load_prompt_files
from openleadscore.enrich.fit.llm.provider import LLMProvider
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.research.domains import DomainsFileError, read_domains
from openleadscore.enrich.fit.research.report import summary_text, write_csv
from openleadscore.enrich.fit.research.run import (
    DEFAULT_TIME_LIMIT_MINUTES,
    DEFAULT_WORKERS,
    ResearchRun,
    Status,
)
from openleadscore.scoring import RulesetError, load_ruleset, ruleset_dir
from openleadscore.store.migrate import MigrationError, SchemaNotCurrentError
from openleadscore.store.sqlite import PATH_ENV, SqliteStore, db_path

KEY_ENV = "OPENAI_API_KEY"
AUTO = "auto"
DEFAULT_REPORTS = Path("reports") / "raw"


def make_fetcher() -> Fetcher:
    return Fetcher()


def make_provider(api_key: str, settings: LlmSettings) -> LLMProvider:
    return OpenAIProvider(create_client(api_key, settings.timeout_seconds))


def exit_on_sigterm(signum: int, frame: FrameType | None) -> None:
    """Turn a SIGTERM into SystemExit, so the run is recorded as failed (as in the original)."""
    raise SystemExit(f"received signal {signum}, stopping the run")


def _fail(message: str, code: int = 2) -> typer.Exit:
    typer.echo(message, err=True)
    return typer.Exit(code=code)


def research(
    domains_file: Annotated[
        Path, typer.Option("--domains-file", help="One domain per line, optionally ',country'.")
    ],
    ruleset_path: Annotated[Path, typer.Option("--ruleset", help="Ruleset YAML file.")],
    region: Annotated[
        str, typer.Option(help="'auto' (from each line's country) or a region of the ruleset.")
    ] = AUTO,
    budget_usd: Annotated[
        float | None, typer.Option("--budget-usd", help="Spending cap; required unless dry run.")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Fetch and estimate only: no LLM call.")
    ] = False,
    retry_failed: Annotated[
        bool, typer.Option("--retry-failed", help="Research domains with a recent failure again.")
    ] = False,
    db: Annotated[
        Path | None,
        typer.Option("--db", help=f"SQLite file (default: ${PATH_ENV}, else .ols/ols.sqlite)."),
    ] = None,
    reports_dir: Annotated[
        Path, typer.Option(help="Folder for the detailed CSV (keep it gitignored).")
    ] = DEFAULT_REPORTS,
    workers: Annotated[
        int, typer.Option(help="Domains researched at once (each host still 1 request/second).")
    ] = DEFAULT_WORKERS,
    time_limit: Annotated[
        float,
        typer.Option("--time-limit", help="Minutes after which no new domain starts."),
    ] = DEFAULT_TIME_LIMIT_MINUTES,
    limit: Annotated[
        int | None,
        typer.Option(help="At most this many domains to research (a fixed random sample)."),
    ] = None,
) -> None:
    """Research the fit of the domains in a file, using the cache first."""
    if not dry_run and budget_usd is None:
        raise _fail("--budget-usd is required unless --dry-run is given")
    if budget_usd is not None and budget_usd <= 0:
        raise _fail("--budget-usd must be above 0")
    if workers < 1 or time_limit <= 0 or (limit is not None and limit < 1):
        raise _fail("--workers and --limit must be at least 1, --time-limit above 0")
    try:
        ruleset = load_ruleset(ruleset_path)
        domains = read_domains(domains_file.read_text(encoding="utf-8"))
        if ruleset.llm is not None:
            load_prompt_files(ruleset_dir(ruleset_path), ruleset)  # its problems, before any call
    except (RulesetError, DomainsFileError, PromptError, OSError) as exc:
        raise _fail(str(exc)) from exc
    if ruleset.llm is None:
        raise _fail(f"{ruleset_path}: the ruleset has no llm section")
    if region != AUTO and region not in ruleset.regions:
        raise _fail(f"unknown region {region!r}; the ruleset has {', '.join(ruleset.regions)}")
    settings = LlmSettings(service_tier=ruleset.llm.service_tier)
    provider: LLMProvider | None = None
    if not dry_run:
        api_key = os.environ.get(KEY_ENV)
        if not api_key:
            raise _fail(f"{KEY_ENV} is not set")
        provider = make_provider(api_key, settings)
    pricing = Pricing(load_prices(), datetime.now(UTC).date(), settings.service_tier)
    try:
        store = SqliteStore.open_existing(db_path(db))
    except SchemaNotCurrentError as exc:
        raise _fail(f"{exc}; run `ols db migrate` first", code=1) from exc
    fetcher = make_fetcher()
    signal.signal(signal.SIGTERM, exit_on_sigterm)
    with store:
        try:
            run = ResearchRun(
                ruleset,
                ruleset_dir(ruleset_path),
                store,
                fetcher,
                settings,
                pricing,
                provider=provider,
                budget=Budget(budget_usd) if provider is not None and budget_usd else None,
                region=None if region == AUTO else region,
                retry_failed=retry_failed,
                workers=workers,
                time_limit_minutes=time_limit,
                limit=limit,
                rng=random.SystemRandom(),
            )
            summary = run.run(domains)
        except (SchemaNotCurrentError, MigrationError) as exc:
            raise _fail(f"{exc}; run `ols db migrate` first", code=1) from exc
        finally:
            fetcher.close()
    fields = [name for name, field in ruleset.fit_fields.items() if field.enabled]
    csv_path = reports_dir / f"research-{summary.run_id}.csv"
    write_csv(csv_path, summary, fields)
    typer.echo(summary_text(summary, fields, csv_path))
    if summary.status == "failed" or any(o.status is Status.ERROR for o in summary.outcomes):
        raise typer.Exit(code=1)
