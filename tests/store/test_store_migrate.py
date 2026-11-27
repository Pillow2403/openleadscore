import sqlite3
from pathlib import Path

import pytest

from openleadscore.store import migrate
from openleadscore.store.migrate import (
    Migration,
    MigrationError,
    SchemaNotCurrentError,
    apply,
    available,
    require_current,
    status,
)

ONE = Migration("0001", "0001_one.sql", "CREATE TABLE one (id INTEGER PRIMARY KEY);")
TWO = Migration("0002", "0002_two.sql", "CREATE TABLE two (id INTEGER PRIMARY KEY);")


def connection() -> sqlite3.Connection:
    return sqlite3.connect(":memory:", isolation_level=None)


def tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {name for (name,) in rows}


def test_packaged_migrations_are_numbered_from_0001() -> None:
    names = [m.name for m in available()]
    assert names[0] == "0001_init.sql"
    assert [m.version for m in available()] == [f"{n:04d}" for n in range(1, len(names) + 1)]


def test_available_reads_numbered_sql_files_in_order(tmp_path: Path) -> None:
    (tmp_path / "0002_two.sql").write_text(TWO.sql, encoding="utf-8")
    (tmp_path / "0001_one.sql").write_text(ONE.sql, encoding="utf-8")
    (tmp_path / "README.md").write_text("not a migration", encoding="utf-8")
    (tmp_path / "3_bad_name.sql").write_text("SELECT 1;", encoding="utf-8")
    assert available(tmp_path) == (ONE, TWO)


def test_duplicate_versions_are_refused(tmp_path: Path) -> None:
    (tmp_path / "0001_one.sql").write_text(ONE.sql, encoding="utf-8")
    (tmp_path / "0001_again.sql").write_text(ONE.sql, encoding="utf-8")
    with pytest.raises(MigrationError, match="duplicate_version"):
        available(tmp_path)


def test_apply_runs_pending_migrations_once() -> None:
    conn = connection()
    assert status(conn, (ONE, TWO)).pending == (ONE, TWO)
    assert apply(conn, (ONE,)) == ("0001_one.sql",)
    assert apply(conn, (ONE, TWO)) == ("0002_two.sql",)
    assert apply(conn, (ONE, TWO)) == ()
    assert {"one", "two", "schema_migrations"} <= tables(conn)
    assert status(conn, (ONE, TWO)) == migrate.MigrationStatus(("0001", "0002"), ())


def test_status_is_read_only_before_the_first_migration() -> None:
    conn = connection()
    status(conn, (ONE,))
    assert tables(conn) == set()


def test_an_edited_applied_migration_is_an_error() -> None:
    conn = connection()
    apply(conn, (ONE,))
    edited = Migration("0001", "0001_one.sql", ONE.sql + "\n-- edited")
    with pytest.raises(MigrationError, match="edited_migration"):
        status(conn, (edited,))


def test_an_applied_migration_that_disappeared_is_an_error() -> None:
    conn = connection()
    apply(conn, (ONE, TWO))
    with pytest.raises(MigrationError, match="unknown_migration"):
        status(conn, (ONE,))


def test_a_failing_migration_leaves_nothing_behind() -> None:
    conn = connection()
    broken = Migration("0002", "0002_broken.sql", "CREATE TABLE half (id INTEGER); SELECT nope();")
    with pytest.raises(MigrationError, match=r"0002_broken\.sql"):
        apply(conn, (ONE, broken))
    assert "half" not in tables(conn)
    assert status(conn, (ONE, broken)).applied == ("0001",)


def test_a_migration_that_commits_by_itself_still_reports_its_error() -> None:
    conn = connection()
    committing = Migration("0001", "0001_commit.sql", "COMMIT; SELECT nope();")
    with pytest.raises(MigrationError, match="migration_failed"):
        apply(conn, (committing,))
    assert not conn.in_transaction


def test_require_current_names_the_pending_migrations() -> None:
    conn = connection()
    apply(conn, (ONE,))
    require_current(conn, (ONE,))
    with pytest.raises(SchemaNotCurrentError, match=r"1 pending migration\(s\): 0002_two\.sql"):
        require_current(conn, (ONE, TWO))
