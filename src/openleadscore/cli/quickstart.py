"""`ols quickstart`: the whole pipeline on fictional data, offline and without a key (BL-066).

One command for a new user: it reads the quickstart fixtures (fictional leads, events, websites
and recorded LLM answers; `examples/quickstart/`, packaged with openleadscore), researches the
leads' domains with the fixture web and LLM into a temporary database (the default database is
never touched), and scores the leads to a CSV or Excel file with `ols score`. Every run prints
that the results are illustrative.
"""

import os
import random
import tempfile
from datetime import UTC
from pathlib import Path
from typing import Annotated

import typer
import yaml
from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from openleadscore.bundled import quickstart_fixtures
from openleadscore.cli.score import score
from openleadscore.enrich.fit.llm.budget import Budget
from openleadscore.enrich.fit.llm.calls import Pricing
from openleadscore.enrich.fit.llm.cost import load_prices
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.research.run import ResearchRun
from openleadscore.quickstart.fixtures import (
    FIXTURE_SUFFIX,
    WARNING,
    FixtureError,
    FixtureProvider,
    FixtureWeb,
)
from openleadscore.scoring import RulesetError, load_ruleset, ruleset_dir
from openleadscore.sinks.registry import SinkError, sink_for
from openleadscore.sources.csv_source import CsvLeadSource, CsvSourceError, load_mapping
from openleadscore.sources.leads import domain_inputs, prepare
from openleadscore.store.sqlite import SqliteStore

BUDGET_USD = 1.0
"""The run's budget: fixture answers cost nothing, but a research run always has a budget."""


class Manifest(BaseModel):
    """`quickstart.yaml`: the ruleset the answers were recorded for and the scoring time that
    makes the events' ages, and so the labels, the same on every run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ruleset: Path
    as_of: AwareDatetime


def _fail(message: str) -> typer.Exit:
    typer.echo(message, err=True)
    return typer.Exit(code=2)


def _manifest(fixtures: Path) -> Manifest:
    path = fixtures / "quickstart.yaml"
    try:
        return Manifest.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, ValidationError, yaml.YAMLError) as exc:
        raise _fail(f"{path}: {exc}") from exc


def quickstart(
    out: Annotated[
        Path, typer.Option(help="File to write: .xlsx (open it in a spreadsheet) or .csv.")
    ] = Path("quickstart.xlsx"),
    fixtures: Annotated[
        Path | None,
        typer.Option(
            help="The quickstart's fictional data and recorded answers (default: the copy "
            "that ships with openleadscore)."
        ),
    ] = None,
) -> None:
    """Run research and scoring on fictional leads, offline, with no key (results are
    illustrative)."""
    typer.echo(f"WARNING: {WARNING}.", err=True)
    fixtures = fixtures or quickstart_fixtures()
    try:
        sink_for(out)
    except SinkError as exc:
        raise _fail(str(exc)) from exc
    manifest = _manifest(fixtures)
    ruleset_path = Path(os.path.normpath(fixtures / manifest.ruleset))
    leads, events = fixtures / "leads.csv", fixtures / "events.csv"
    try:
        ruleset = load_ruleset(ruleset_path)
        source = CsvLeadSource(leads, load_mapping(None).leads)
        items = domain_inputs(prepare(lead, ruleset) for lead in source.leads())
        web, provider = FixtureWeb(fixtures / "sites"), FixtureProvider(fixtures / "answers")
    except (RulesetError, CsvSourceError, FixtureError, OSError) as exc:
        raise _fail(str(exc)) from exc
    if outside := [i.domain for i in items if not i.domain.endswith(FIXTURE_SUFFIX)]:
        raise _fail(f"{leads}: offline fixtures serve {FIXTURE_SUFFIX} domains only: {outside}")
    if ruleset.llm is None:
        raise _fail(f"{ruleset_path}: the ruleset has no llm section")
    settings = LlmSettings(service_tier=ruleset.llm.service_tier)
    pricing = Pricing(load_prices(), manifest.as_of.date(), settings.service_tier)
    with tempfile.TemporaryDirectory(prefix="ols-quickstart-") as tmp:
        db = Path(tmp) / "quickstart.sqlite"
        with SqliteStore.create(db) as store:
            store.migrate()
            fetcher = web.fetcher()
            try:
                summary = ResearchRun(
                    ruleset,
                    ruleset_dir(ruleset_path),
                    store,
                    fetcher,
                    settings,
                    pricing,
                    provider=provider,
                    budget=Budget(BUDGET_USD),
                    workers=1,
                    now=lambda: manifest.as_of,
                    rng=random.Random(0),  # noqa: S311 - a fixed order, not security
                ).run(items)
            finally:
                fetcher.close()
        done = sum(1 for o in summary.outcomes if o.status.value == "ok")
        typer.echo(f"Researched {len(items)} fictional domains offline: {done} ok")
        score(
            ruleset_path=ruleset_path,
            out=out,
            leads=leads,
            events=events,
            as_of=manifest.as_of.astimezone(UTC).isoformat(),
            db=db,
        )
    typer.echo(f"WARNING: {WARNING}. Open {out} to see the leads, the points and the evidence.")
