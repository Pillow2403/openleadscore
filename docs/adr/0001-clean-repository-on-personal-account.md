# ADR-0001: Clean repository on the owner's personal account

- Status: Accepted
- Date: 2026-11-17

## Context

openleadscore is rebuilt from the architecture of an existing, privately operated lead scoring
system, with permission to port its code into an open-source project. That system's repository
history may contain customer data, CRM account ids and credentials that must never become public.

## Decision

- Create a new repository with a clean history on the owner's personal GitHub account, not under any
  organization.
- Porting code from the original system is permitted.
- Never copy git history, data, customer names, CRM account ids or credentials from the original
  system.
- The repository stays private until it is reviewed for publication (gitleaks clean on the full
  history and explicit owner approval).

## Consequences

- No history is inherited, so there is no secret or personal data to scrub from old commits.
- Every ported piece of code must be reviewed on the way in for embedded data, names and IDs.
- Test fixtures and examples must be fictional.
- Behavioural parity with the original system has to be proven by replay (BL-001, BL-002), because
  the original history is not available in this repository. Replay means differential tests of the
  original code on fictional data; the pipeline never runs on data the project is not allowed to
  process.
