# ADR-0002: AI finds facts, code scores; evidence quotes are mandatory

- Status: Accepted
- Date: 2026-11-17

## Context

LLMs are useful for reading company websites but are non-deterministic, can hallucinate and can be
steered by text on the page (prompt injection). Scores must be reproducible and explainable to sales
teams.

## Decision

- The LLM is used in exactly one place: answering ruleset-defined questions about a website.
- Every extracted value carries a verbatim quote and the URL it came from.
- Code rejects any value whose quote is not present in the fetched page text (after whitespace and
  case normalization), then applies field-specific verifiers.
- Scoring, labeling, engagement counting and everything else is deterministic code.

## Consequences

- Every point in a score can be traced to a rule and, for Fit, to a quote on a page.
- Some true facts are dropped when the model cannot quote them exactly; the framework prefers
  `unknown` over unverified answers.
- Website text is passed to the model as delimited, untrusted data.
- Verifiers need unit tests and versioning, because they change results.
