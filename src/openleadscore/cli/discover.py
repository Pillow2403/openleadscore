"""`ols discover`: find places of the ruleset's business types in one area (BL-005, ADR-0015).

Writes the domains file given by `--out` (the input of `ols research`) and a CSV of every place
next to it (same name, `.csv`); with `--call-list`, also a CSV of the places to call instead of
research (no website, or a platform page). All belong in the gitignored `reports/raw/`. The
OpenStreetMap attribution is printed and written in the CSVs. Nothing is retried: on HTTP 429,
502 or 504, a timeout or the daily query limit the command stops and says so.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import httpx
import typer

from openleadscore.core.errors import StopRunError
from openleadscore.discovery import osm
from openleadscore.discovery.models import DiscoveryQuery
from openleadscore.discovery.report import (
    summary_text,
    write_call_list,
    write_csv,
    write_domains,
)
from openleadscore.discovery.run import run_discovery
from openleadscore.scoring import RulesetError, load_ruleset, ruleset_version
from openleadscore.store.migrate import SchemaNotCurrentError
from openleadscore.store.sqlite import PATH_ENV, SqliteStore, db_path


def make_client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": osm.USER_AGENT}, timeout=osm.HTTP_TIMEOUT)


def _fail(message: str, code: int = 2) -> typer.Exit:
    typer.echo(message, err=True)
    return typer.Exit(code=code)


def discover(
    ruleset_path: Annotated[Path, typer.Option("--ruleset", help="Ruleset YAML file.")],
    area: Annotated[
        str,
        typer.Option(help="ISO 3166-2 code of the area (US-RI), or a country code (US)."),
    ],
    out: Annotated[
        Path, typer.Option(help="Domains file to write, e.g. reports/raw/<name>.txt (gitignored).")
    ],
    types: Annotated[
        str | None,
        typer.Option(help="Comma-separated business types of the ruleset (default: all)."),
    ] = None,
    endpoint: Annotated[str, typer.Option(help="Overpass API endpoint.")] = osm.DEFAULT_ENDPOINT,
    own_endpoint: Annotated[
        bool,
        typer.Option(
            "--own-endpoint",
            help="The endpoint is your own (self-hosted or paid): no daily query limit.",
        ),
    ] = False,
    cache_days: Annotated[
        int, typer.Option(help="Reuse an answer to the same query for this many days.")
    ] = osm.DEFAULT_CACHE_DAYS,
    call_list: Annotated[
        Path | None,
        typer.Option(
            "--call-list",
            help="Also write the places without a website or with a platform page, with their "
            "contacts, to this CSV (gitignored reports/raw/).",
        ),
    ] = None,
    db: Annotated[
        Path | None,
        typer.Option("--db", help=f"SQLite file (default: ${PATH_ENV}, else .ols/ols.sqlite)."),
    ] = None,
) -> None:
    """Find places of the ruleset's business types in OpenStreetMap and write their domains."""
    try:
        ruleset = load_ruleset(ruleset_path)
    except (RulesetError, OSError) as exc:
        raise _fail(str(exc)) from exc
    if not ruleset.discovery:
        raise _fail(f"{ruleset_path}: the ruleset has no discovery section")
    chosen = [t.strip() for t in types.split(",")] if types else list(ruleset.discovery)
    unknown = [t for t in chosen if t not in ruleset.discovery]
    if unknown:
        raise _fail(f"unknown types {unknown}; the ruleset has {', '.join(ruleset.discovery)}")
    if not osm.AREA.match(area):
        raise _fail(
            f"{area!r} is not an ISO 3166-2 code such as US-RI or a country code such as US"
        )
    if cache_days < 0:
        raise _fail("--cache-days must be 0 or more")
    query = DiscoveryQuery(
        area, {t: tuple(f.tags for f in ruleset.discovery[t].osm) for t in chosen}
    )
    try:
        store = SqliteStore.open_existing(db_path(db))
        store.require_current()
    except SchemaNotCurrentError as exc:
        raise _fail(f"{exc}; run `ols db migrate` first", code=1) from exc
    run_id = uuid.uuid4().hex
    with store, make_client() as client:
        provider = osm.OsmOverpassProvider(
            client,
            store,
            endpoint=endpoint,
            cache_days=cache_days,
            daily_limit=None if own_endpoint else osm.DAILY_LIMIT,
            run_id=run_id,
        )
        typer.echo(provider.license_notes)
        try:
            places = run_discovery(
                store,
                provider,
                query,
                run_id=run_id,
                ruleset_version=ruleset_version(ruleset),
                now=lambda: datetime.now(UTC),
            )
        except StopRunError as exc:
            sent = provider.stats.sent
            raise _fail(f"Discovery stopped after {sent} queries: {exc}", code=1) from exc
    details = out.with_suffix(".csv")
    write_domains(out, places)
    write_csv(details, places, provider.attribution)
    if call_list is not None:
        calls = write_call_list(call_list, places, provider.attribution)
        typer.echo(
            f"Call list ({calls} places without a website or with a platform page): {call_list}"
        )
    heading = f"Discovery run {run_id} ({provider.name}, {area}, {endpoint}): succeeded"
    typer.echo(
        summary_text(
            places,
            provider.stats,
            heading=heading,
            files=(out, details),
            attribution=provider.attribution,
        )
    )
