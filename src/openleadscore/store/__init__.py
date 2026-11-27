"""Persistence (ARCHITECTURE section 12): one `Store` contract, SQLite by default (ADR-0005).

- `records`: what is stored (runs, fit results, LLM and fetch calls, page snapshots).
- `base`: the `Store` protocol every implementation follows.
- `migrate`: numbered SQL migrations in `migrations/`, checked by checksum.
- `sqlite`: the SQLite implementation and its default path (`.ols/ols.sqlite`).
"""
