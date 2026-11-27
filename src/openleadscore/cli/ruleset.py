"""`ols ruleset ...`: validate rulesets, print their version and the ruleset JSON Schema."""

from pathlib import Path
from typing import Annotated

import typer

from openleadscore.bundled import example_rulesets
from openleadscore.enrich.fit.llm.prompt import PromptError, load_prompt_files
from openleadscore.scoring import Ruleset, RulesetError, load_ruleset, ruleset_dir, ruleset_version
from openleadscore.scoring.json_schema import render_ruleset_json_schema

ruleset_app = typer.Typer(help="Work with ruleset files.", no_args_is_help=True)

RulesetPath = Annotated[Path, typer.Argument(help="Path to a ruleset YAML file.")]


def _load_or_exit(path: Path) -> Ruleset:
    try:
        return load_ruleset(path)
    except RulesetError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@ruleset_app.command()
def validate(path: RulesetPath) -> None:
    """Check a ruleset against the schema and its cross references."""
    ruleset = _load_or_exit(path)
    if ruleset.llm is not None:
        try:
            load_prompt_files(ruleset_dir(path), ruleset)
        except (PromptError, OSError) as exc:
            typer.echo(f"{path}: {exc}", err=True)
            raise typer.Exit(code=1) from exc
    parts = [f"{len(ruleset.fit_rules)} fit rules"]
    if ruleset.engagement is not None:
        parts.append(f"{len(ruleset.engagement.points)} engagement types")
    if ruleset.readiness is not None:
        parts.append(f"{len(ruleset.readiness.signals)} readiness signals")
    parts.append(f"{len(ruleset.labels)} labels")
    typer.echo(f"OK {path}: profile {ruleset.profile}, {', '.join(parts)}")


@ruleset_app.command()
def version(path: RulesetPath) -> None:
    """Print the ruleset_version (sha256 of the scoring and label sections)."""
    typer.echo(ruleset_version(_load_or_exit(path)))


@ruleset_app.command()
def schema() -> None:
    """Print the ruleset JSON Schema (the source of rulesets/schema.json)."""
    typer.echo(render_ruleset_json_schema(), nl=False)


@ruleset_app.command()
def examples() -> None:
    """List the example rulesets that ship with openleadscore: name and file path."""
    for name, path in example_rulesets().items():
        typer.echo(f"{name}\t{path}")
