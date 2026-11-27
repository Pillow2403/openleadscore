# ADR-0007: CRM writeback safety model

- Status: Accepted
- Date: 2026-11-17

## Context

Writing scores back into a production CRM affects sales teams directly. A bug or a bad ruleset change
can overwrite many records at once.

## Decision

- Dry run is the default. Writing requires a separate write token, a field allowlist and an explicit
  flag.
- Only fields with the framework prefix can be written (allowlist enforced in code), and only cells
  whose value changes.
- Old values are backed up per batch (`WriteRecord`) before writing.
- Guardrail: if label changes exceed a threshold (default 5%), the run refuses to write unless it is
  started manually with a typed confirmation.
- `undo` is preview-only by default, needs a typed confirmation, and skips cells changed by someone
  else since our write.
- Documented rollout: 5 records, then an undo drill, then 50, then all.
- Example workflows that write to a CRM run only from `main`.

## Consequences

- Every write can be traced and reverted.
- Large legitimate rule changes need a manual, confirmed run.
- Writeback needs its own tests for the allowlist, backup, guardrail and undo paths.
