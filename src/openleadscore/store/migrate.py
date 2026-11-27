"""Numbered SQL migrations (`migrations/NNNN_name.sql`), applied in order, each in a transaction.

Applied migrations are recorded in `schema_migrations` with the SHA-256 of their file; an applied
file that was edited, or an applied version that no longer exists, is an error. A run refuses to
start while a migration is pending (`require_current`).
"""

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable

from openleadscore.core.errors import PipelineError, StopRunError

MIGRATIONS = files("openleadscore.store") / "migrations"
_FILE_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
BOOTSTRAP = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    checksum   TEXT NOT NULL,
    applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
"""


class MigrationError(PipelineError):
    """The migration files and the database disagree; nothing is applied."""


class SchemaNotCurrentError(StopRunError):
    """A migration is pending: no run may start until `ols db migrate`."""


@dataclass(frozen=True, slots=True)
class Migration:
    version: str
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class MigrationStatus:
    applied: tuple[str, ...]
    pending: tuple[Migration, ...]


def available(directory: Traversable = MIGRATIONS) -> tuple[Migration, ...]:
    """The migration files of `directory`, by version. Other files are ignored."""
    found: dict[str, Migration] = {}
    for entry in directory.iterdir():
        match = _FILE_NAME.match(entry.name)
        if not match:
            continue
        version = match.group(1)
        if version in found:
            raise MigrationError("duplicate_version", f"{found[version].name}, {entry.name}")
        found[version] = Migration(version, entry.name, entry.read_text(encoding="utf-8"))
    return tuple(found[v] for v in sorted(found))


def applied(conn: sqlite3.Connection) -> dict[str, str]:
    """Version -> checksum of the applied migrations (empty before the first one)."""
    table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    ).fetchone()
    if table is None:
        return {}
    return dict(conn.execute("SELECT version, checksum FROM schema_migrations").fetchall())


def status(conn: sqlite3.Connection, migrations: tuple[Migration, ...]) -> MigrationStatus:
    """Applied versions and pending migrations. Read-only."""
    done = applied(conn)
    by_version = {m.version: m for m in migrations}
    for version, checksum in sorted(done.items()):
        if version not in by_version:
            raise MigrationError("unknown_migration", f"version {version} is applied but missing")
        if by_version[version].checksum != checksum:
            raise MigrationError("edited_migration", f"{by_version[version].name} was edited")
    pending = tuple(m for m in migrations if m.version not in done)
    return MigrationStatus(tuple(sorted(done)), pending)


def apply(conn: sqlite3.Connection, migrations: tuple[Migration, ...]) -> tuple[str, ...]:
    """Apply every pending migration, each in its own transaction. Returns their names.

    `conn` must be in autocommit mode (`isolation_level=None`).
    """
    pending = status(conn, migrations).pending
    conn.executescript(BOOTSTRAP)
    for migration in pending:
        # Version and name match _FILE_NAME and the checksum is hex: safe to inline, which
        # executescript needs to keep the migration and its record in one transaction.
        record = (
            "INSERT INTO schema_migrations (version, name, checksum) VALUES "  # noqa: S608
            f"('{migration.version}', '{migration.name}', '{migration.checksum}');"
        )
        try:
            conn.executescript(f"BEGIN;\n{migration.sql}\n{record}\nCOMMIT;")
        except sqlite3.Error as exc:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise MigrationError("migration_failed", f"{migration.name}: {exc}") from exc
    return tuple(m.name for m in pending)


def require_current(conn: sqlite3.Connection, migrations: tuple[Migration, ...]) -> None:
    """Raise `SchemaNotCurrentError` while a migration is pending."""
    pending = status(conn, migrations).pending
    if pending:
        names = ", ".join(m.name for m in pending)
        raise SchemaNotCurrentError(
            "schema_not_current", f"{len(pending)} pending migration(s): {names}"
        )
