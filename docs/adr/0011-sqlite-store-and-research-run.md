# ADR-0011: SQLite store on the standard library; research run layout

- Status: Accepted
- Date: 2026-11-20

## Context

The fit stage needs persistence: the cache decisions of ADR-0006 and ADR-0010, a log of every LLM
and HTTP call, and snapshots of what was downloaded, so that verifiers and versions can be
compared on the same content (ARCHITECTURE section 13, BL-036). ARCHITECTURE section 15 proposed
SQLAlchemy Core with plain SQL migrations. ADR-0005 requires one `Store` contract with SQLite as
the default and Postgres later.

## Decision

- **Standard-library `sqlite3`, no SQLAlchemy.** The store runs a small, fixed set of queries
  that are already plain SQL, and migrations are plain SQL files. SQLAlchemy Core would add a
  dependency and a second query layer without removing any SQL. The Postgres store (BL-022) will
  be its own implementation of the same `Store` protocol, with its own driver and migration
  files where the dialects differ (for example `INTEGER PRIMARY KEY` versus identity columns),
  and must pass the same contract tests.
- **Migrations**: `store/migrations/NNNN_name.sql`, applied in order, each in one transaction,
  recorded in `schema_migrations` with their SHA-256. An applied file that was edited or removed
  is an error. `ols db migrate` applies them to a local SQLite file; a run only checks them
  (`require_current`) and never creates or migrates the database.
- **Default location** `.ols/ols.sqlite` in the working directory (gitignored), or `OLS_DB_PATH`,
  or `--db`.
- **Records keep history**: every research adds a `fit_cache` row; a reuse is a copy pointing to
  its source. Fit values, answers and snapshots are JSON text, and times are ISO 8601 UTC text,
  so both databases can store them the same way.
- **Snapshots without raw HTML**: page texts, extraction methods, mentions, association signals,
  the quote-check page and the exact model input. This is enough to re-run the checks and the
  vote, and to replay the model input, while keeping storage small.
- **Research run** (`enrich/fit/research/`, `ols research`): domains are processed one after
  another (the original used 8 parallel workers; see BL-041). The OpenAI key is read from the
  environment only, so no `.env` loader is added; `uv run --env-file .env` can provide it.
  A live run requires an explicit budget.

## Consequences

- No new dependency. Section 15's SQLAlchemy Core proposal is not followed for the SQLite store.
- Store methods are synchronous and use one connection, which a parallel research run (BL-041)
  will have to serialise or replace.
- Replay and version comparison (BL-010) can read `page_snapshots` and `fit_cache.answers`
  without downloading websites again.
