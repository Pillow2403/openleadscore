# ADR-0022: Offline quickstart with fixture web and recorded LLM answers

- Status: Accepted
- Date: 2026-11-27

## Context

A new user should see the whole pipeline work in a few minutes, with no API key and no network
(BL-066). The pipeline's real parts (fetcher, page selection, text extraction, verifiers, voting,
store, scorer, sinks) should run as they do on real data, so the quickstart also shows how they
behave. Fixture data must never be mistaken for real results or be used by a real run.

## Decision

- **One command, `ols quickstart [--out quickstart.xlsx] [--fixtures examples/quickstart]`,**
  rather than a chain of commands in the README. Reason: one step for a new user; the command
  always uses a temporary database (deleted at the end), so it cannot mix fixture results into the
  default database; and the fixture web and LLM exist only inside this command, so `ols research`
  and `ols score` have no flag that could switch them on by mistake.
- **Fixtures** (`examples/quickstart/`): `leads.csv` and `events.csv` (ten fictional businesses),
  `sites/<domain>/*.html` (served by `FixtureWeb` to the real `Fetcher` through a mock transport,
  with a resolver that knows only those domains and a clock that does not wait), `answers/<domain>.json`
  (three recorded answers, one per run, given in turn by `FixtureProvider`), `quickstart.yaml`
  (the ruleset and a fixed `as_of`, so event ages and labels never change) and `expected.csv`.
  Every fixture domain must end in `.example` (RFC 2606), checked for websites, answers and the
  leads' research domains; anything else stops the command before research.
- **Visibly illustrative**: the command prints "offline fixtures, results are illustrative" at
  the start and the end, and every stored answer names its model with the suffix
  `-offline-fixture`.
- **CI** runs the command from a clean checkout and checks the labels and totals of the Excel file
  against `expected.csv` (`scripts/check_quickstart.py`); a test runs it with sockets and name
  resolution disabled.

## Consequences

- The recorded answers belong to `specialty_coffee_wholesale`; a change to that ruleset's
  scoring that moves a label shows up in CI and must update `expected.csv` on purpose.
- The quickstart works from a clone (the fixtures are not part of the package).
