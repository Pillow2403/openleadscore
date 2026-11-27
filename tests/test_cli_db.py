from pathlib import Path

import pytest
from typer.testing import CliRunner

from openleadscore.cli import app
from openleadscore.store.migrate import Migration
from openleadscore.store.sqlite import PATH_ENV, SqliteStore

runner = CliRunner()


def test_migrate_creates_the_database_then_status_is_current(tmp_path: Path) -> None:
    path = tmp_path / ".ols" / "ols.sqlite"
    missing = runner.invoke(app, ["db", "status", "--db", str(path)])
    assert missing.exit_code == 1 and "no database; run `ols db migrate`" in missing.stdout
    first = runner.invoke(app, ["db", "migrate", "--db", str(path)])
    assert (
        first.exit_code == 0
        and "applied 3 migration(s): 0001_init.sql, 0002_discovery.sql, 0003_snapshot_contacts.sql"
        in first.stdout
    )
    again = runner.invoke(app, ["db", "migrate", "--db", str(path)])
    assert again.exit_code == 0 and again.stdout.endswith("applied 0 migration(s)\n")
    status = runner.invoke(app, ["db", "status", "--db", str(path)])
    assert status.exit_code == 0 and "applied 0001" in status.stdout
    assert "pending: none" in status.stdout


def test_the_path_comes_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "env.sqlite"
    monkeypatch.setenv(PATH_ENV, str(path))
    assert runner.invoke(app, ["db", "migrate"]).exit_code == 0
    assert path.exists()


def test_status_shows_pending_migrations_and_fails(tmp_path: Path) -> None:
    path = tmp_path / "ols.sqlite"
    SqliteStore(path).close()
    result = runner.invoke(app, ["db", "status", "--db", str(path)])
    assert result.exit_code == 1
    assert "applied none" in result.stdout and "pending: 0001_init.sql" in result.stdout


def test_an_edited_migration_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "ols.sqlite"
    assert runner.invoke(app, ["db", "migrate", "--db", str(path)]).exit_code == 0
    edited = (Migration("0001", "0001_init.sql", "CREATE TABLE x (id INTEGER);"),)
    monkeypatch.setattr("openleadscore.store.migrate.available", lambda: edited)
    status = runner.invoke(app, ["db", "status", "--db", str(path)])
    assert status.exit_code == 1 and "0001_init.sql was edited" in status.stderr
    migrate = runner.invoke(app, ["db", "migrate", "--db", str(path)])
    assert migrate.exit_code == 1 and "Migration failed" in migrate.stderr
