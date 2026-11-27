# ADR-0008: License Apache-2.0

- Status: Accepted
- Date: 2026-11-17

## Context

The project is meant to be used and extended by companies, including in commercial settings, and to
accept outside contributions.

## Decision

License the project under Apache-2.0: permissive like MIT, plus an explicit patent grant and
contribution terms.

## Consequences

- The `LICENSE` file holds the full Apache-2.0 text; attribution notices go in `NOTICE`.
- Contributions are accepted under Apache-2.0 (section 5 of the license).
- Third-party data used by providers (for example OSM under ODbL) keeps its own license, which is
  separate from the code license.
