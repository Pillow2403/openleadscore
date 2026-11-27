"""`ols leads domains`: the domains file of `ols research` from a leads CSV (ADR-0018).

Reads only the file: no store, fetch or LLM call. Leads whose research domain is excluded by the
ruleset, or who have none, are counted, not written.
"""

from collections import Counter
from pathlib import Path
from typing import Annotated

import typer

from openleadscore.scoring import RulesetError, load_ruleset
from openleadscore.sources.csv_source import CsvLeadSource, CsvSourceError, load_mapping
from openleadscore.sources.leads import domain_inputs, domains_file, prepare

leads_app = typer.Typer(help="Leads files.", no_args_is_help=True)


@leads_app.command("domains")
def domains(
    leads: Annotated[Path, typer.Option("--leads", help="Leads CSV.")],
    ruleset_path: Annotated[Path, typer.Option("--ruleset", help="Ruleset YAML file.")],
    out: Annotated[Path, typer.Option(help="Domains file to write, e.g. reports/raw/<x>.txt.")],
    mapping: Annotated[
        Path | None, typer.Option("--mapping", help="YAML naming the columns of the leads file.")
    ] = None,
) -> None:
    """Write the research domains of the leads, each once, as a domains file."""
    try:
        ruleset = load_ruleset(ruleset_path)
        source = CsvLeadSource(leads, load_mapping(mapping).leads)
        prepared = [prepare(lead, ruleset) for lead in source.leads()]
    except (RulesetError, CsvSourceError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    items = domain_inputs(prepared)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(domains_file(items), encoding="utf-8")
    skipped = Counter(
        f"excluded ({p.exclusion_reason})" if p.exclusion_reason else "no research domain"
        for p in prepared
        if p.exclusion_reason or p.research_domain is None
    )
    typer.echo(f"Leads: {len(prepared)}; domains written: {len(items)} to {out}")
    typer.echo(
        "Not researched: " + (", ".join(f"{k} {n}" for k, n in sorted(skipped.items())) or "none")
    )
