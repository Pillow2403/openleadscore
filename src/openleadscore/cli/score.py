"""`ols score`: score the domains of a file (ADR-0016), or the leads of a leads CSV with their
events (ADR-0018), from stored research and discovery data.

No fetch and no LLM call: a domain without a usable research is scored without fit values (its
`research` column says `none` or `failed`). The output (CSV or Excel, by the file's ending:
ADR-0019) goes to the gitignored `reports/raw/`.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from openleadscore.core.models import Event
from openleadscore.enrich.fit.llm.prompt import PromptError, load_prompt_files
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.llm.version import fit_version
from openleadscore.enrich.fit.research.domains import DomainsFileError, read_domains
from openleadscore.score.inputs import StoredLead, not_scored, source_lead, stored_lead
from openleadscore.score.report import Row, attributions, lead_output, used_fit_ids
from openleadscore.scoring import (
    RulesetError,
    load_ruleset,
    ruleset_dir,
    ruleset_version,
    score_lead,
)
from openleadscore.scoring.ruleset import Ruleset
from openleadscore.sinks.model import ScoreOutput
from openleadscore.sinks.registry import SinkError, sink_for
from openleadscore.sources.csv_source import (
    CsvEventSource,
    CsvLeadSource,
    CsvSourceError,
    load_mapping,
)
from openleadscore.sources.leads import PreparedLead, prepare
from openleadscore.store.base import Store
from openleadscore.store.migrate import SchemaNotCurrentError
from openleadscore.store.sqlite import PATH_ENV, SqliteStore, db_path


def _fail(message: str, code: int = 2) -> typer.Exit:
    typer.echo(message, err=True)
    return typer.Exit(code=code)


def _as_of(value: str | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as exc:
        raise _fail(f"--as-of {value!r} is not an ISO 8601 date or time") from exc
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class _Leads:
    leads: tuple[PreparedLead, ...]
    events: dict[str, tuple[Event, ...]]
    unknown_events: int
    """Events whose source id is not in the leads file (ignored)."""


def _read_leads(ruleset: Ruleset, leads: Path, events: Path | None, mapping: Path | None) -> _Leads:
    columns = load_mapping(mapping)
    prepared = tuple(prepare(lead, ruleset) for lead in CsvLeadSource(leads, columns.leads).leads())
    by_lead: dict[str, list[Event]] = {p.lead.source_id: [] for p in prepared}
    unknown = 0
    if events is not None:
        if ruleset.engagement is None:
            raise CsvSourceError(f"{events}: the ruleset has no engagement section to score events")
        source = CsvEventSource(events, tuple(ruleset.engagement.points), columns.events)
        for event in source.events():
            if event.lead_id in by_lead:
                by_lead[event.lead_id].append(event)
            else:
                unknown += 1
    return _Leads(prepared, {k: tuple(v) for k, v in by_lead.items()}, unknown)


def _lead_rows(
    store: Store,
    ruleset: Ruleset,
    versions: dict[str, str],
    data: _Leads,
    moment: datetime,
) -> list[Row]:
    rows = []
    for prepared in data.leads:
        events = data.events[prepared.lead.source_id]
        stored: StoredLead = source_lead(store, ruleset, versions, prepared, events, moment)
        domain = prepared.research_domain or ""
        rows.append(Row(stored, score_lead(stored.lead, ruleset, moment), domain, "scored"))
    return rows


def score(
    ruleset_path: Annotated[Path, typer.Option("--ruleset", help="Ruleset YAML file.")],
    out: Annotated[
        Path,
        typer.Option(help="File to write: .csv or .xlsx, e.g. reports/raw/<name>.xlsx."),
    ],
    domains_file: Annotated[
        Path | None,
        typer.Option("--domains-file", help="One domain per line, optionally ',country'."),
    ] = None,
    leads: Annotated[
        Path | None,
        typer.Option("--leads", help="Leads CSV (instead of --domains-file): one row per lead."),
    ] = None,
    events: Annotated[
        Path | None,
        typer.Option("--events", help="Events CSV of the leads: source_id, type, occurred_at."),
    ] = None,
    mapping: Annotated[
        Path | None,
        typer.Option("--mapping", help="YAML naming the columns of the leads and events files."),
    ] = None,
    as_of: Annotated[
        str | None, typer.Option("--as-of", help="Score as of this ISO time (default: now, UTC).")
    ] = None,
    db: Annotated[
        Path | None,
        typer.Option("--db", help=f"SQLite file (default: ${PATH_ENV}, else .ols/ols.sqlite)."),
    ] = None,
) -> None:
    """Score domains, or the leads of a leads CSV, from the stored research and discovery data
    (no fetch, no LLM call)."""
    moment = _as_of(as_of)
    try:
        sink = sink_for(out)
    except SinkError as exc:
        raise _fail(str(exc)) from exc
    if (domains_file is None) == (leads is None):
        raise _fail("give either --domains-file or --leads")
    if leads is None and (events is not None or mapping is not None):
        raise _fail("--events and --mapping need --leads")
    try:
        ruleset = load_ruleset(ruleset_path)
        domains = read_domains(domains_file.read_text(encoding="utf-8")) if domains_file else ()
        data = _read_leads(ruleset, leads, events, mapping) if leads else None
    except (RulesetError, DomainsFileError, CsvSourceError, OSError) as exc:
        raise _fail(str(exc)) from exc
    if ruleset.llm is None:
        raise _fail(f"{ruleset_path}: the ruleset has no llm section")
    settings = LlmSettings(service_tier=ruleset.llm.service_tier)
    try:
        prompt = load_prompt_files(ruleset_dir(ruleset_path), ruleset)
    except (PromptError, OSError) as exc:
        raise _fail(str(exc)) from exc
    versions = {
        region: fit_version(ruleset, region, prompt, settings.runs, settings.model)
        for region in ruleset.regions
    }
    try:
        store = SqliteStore.open_existing(db_path(db))
        store.require_current()
    except SchemaNotCurrentError as exc:
        raise _fail(f"{exc}; run `ols db migrate` first", code=1) from exc
    rows: list[Row] = []
    with store:
        if data is not None:
            rows = _lead_rows(store, ruleset, versions, data, moment)
        for item in domains:
            if reason := not_scored(item):
                rows.append(Row(None, None, item.domain, reason))
                continue
            stored = stored_lead(store, ruleset, versions, item, moment)
            rows.append(
                Row(stored, score_lead(stored.lead, ruleset, moment), item.domain, "scored")
            )
        cost = store.fit_llm_cost(used_fit_ids(rows))
    output = ScoreOutput(
        rows=tuple(lead_output(r) for r in rows),
        by_lead=data is not None,
        scored_at=datetime.now(UTC),
        as_of=moment,
        ruleset=str(ruleset_path),
        ruleset_version=ruleset_version(ruleset),
        fit_versions=versions,
        research_cost_usd=cost,
        attributions=attributions(rows),
    )
    sink.write(output, out)
    labels = Counter(r.score.label for r in rows if r.score is not None)
    research = Counter(r.stored.research for r in rows if r.stored is not None)
    flags = Counter(f for r in rows if r.score is not None for f in r.score.flags)
    unit = "leads" if data is not None else "domains"
    typer.echo(f"Scored {sum(labels.values())} of {len(rows)} {unit} as of {moment.isoformat()}")
    if data is not None and data.unknown_events:
        typer.echo(f"Ignored {data.unknown_events} events of source ids not in {leads}")
    typer.echo("Labels: " + (", ".join(f"{k} {n}" for k, n in labels.most_common()) or "none"))
    typer.echo("Research: " + (", ".join(f"{k} {n}" for k, n in research.most_common()) or "none"))
    typer.echo("Flags: " + (", ".join(f"{k} {n}" for k, n in flags.most_common()) or "none"))
    typer.echo(f"Details: {out}")
    for line in output.attributions:
        typer.echo(line)
