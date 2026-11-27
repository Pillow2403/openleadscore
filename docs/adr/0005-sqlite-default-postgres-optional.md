# ADR-0005: SQLite by default, Postgres optional, behind one Store interface

- Status: Accepted
- Date: 2026-11-17

## Context

New users should be able to run the framework with zero setup. Teams running it on a schedule need a
shared, durable database. Both need the same behaviour and the same migrations.

## Decision

- All persistence goes through one `Store` interface (leads, events, fit cache, scores, runs, writes,
  costs).
- SQLite is the default implementation; Postgres is an optional implementation behind the
  `[postgres]` extra.
- Schema changes are numbered plain SQL migrations (`migrations/NNNN_*.sql`). Preflight refuses to
  run while migrations are pending.

## Consequences

- Both implementations must pass the same contract tests.
- SQL must stay within the subset both databases support, or be split per dialect explicitly.
- Production migrations are written in the repository and applied by the owner through a migrate
  workflow, never implicitly by a run.
