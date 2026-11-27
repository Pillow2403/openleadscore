"""`ols db ...`: migrate and inspect the local SQLite database."""

from pathlib import Path
from typing import Annotated

import typer

from openleadscore.store.migrate import MigrationError
from openleadscore.store.sqlite import PATH_ENV, SqliteStore, db_path

db_app = typer.Typer(help="Work with the local SQLite database.", no_args_is_help=True)

DbOption = Annotated[
    Path | None,
    typer.Option("--db", help=f"SQLite file (default: ${PATH_ENV}, else .ols/ols.sqlite)."),
]


@db_app.command()
def migrate(db: DbOption = None) -> None:
    """Apply pending migrations to the local SQLite database (created when missing)."""
    path = db_path(db)
    with SqliteStore.create(path) as store:
        try:
            names = store.migrate()
        except MigrationError as exc:
            typer.echo(f"Migration failed: {exc}", err=True)
            raise typer.Exit(code=1) from exc
    typer.echo(
        f"{path}: applied {len(names)} migration(s){': ' if names else ''}{', '.join(names)}"
    )


@db_app.command()
def status(db: DbOption = None) -> None:
    """List applied and pending migrations. Exit code 1 while one is pending."""
    path = db_path(db)
    if not path.exists():
        typer.echo(f"{path}: no database; run `ols db migrate`")
        raise typer.Exit(code=1)
    with SqliteStore(path) as store:
        try:
            current = store.migration_status()
        except MigrationError as exc:
            typer.echo(f"Migrations do not match the database: {exc}", err=True)
            raise typer.Exit(code=1) from exc
    pending = [m.name for m in current.pending]
    typer.echo(f"{path}: applied {', '.join(current.applied) or 'none'}")
    typer.echo(f"pending: {', '.join(pending) or 'none'}")
    if pending:
        raise typer.Exit(code=1)
