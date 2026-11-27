"""Typer application behind the ``ols`` command."""

from typing import Annotated

import typer

from openleadscore import __version__
from openleadscore.cli.db import db_app
from openleadscore.cli.discover import discover
from openleadscore.cli.leads import leads_app
from openleadscore.cli.quickstart import quickstart
from openleadscore.cli.research import research
from openleadscore.cli.ruleset import ruleset_app
from openleadscore.cli.score import score

app = typer.Typer(
    name="ols",
    help="openleadscore: AI finds facts, code scores.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(ruleset_app, name="ruleset")
app.add_typer(db_app, name="db")
app.add_typer(leads_app, name="leads")
app.command()(research)
app.command()(discover)
app.command()(score)
app.command()(quickstart)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"ols {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Show the installed version and exit.",
            callback=_print_version,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Score B2B leads from declared rulesets."""
