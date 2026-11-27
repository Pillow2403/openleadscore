# ADR-0006: Version hashes for fit and ruleset; cache keyed on version and content hash

- Status: Accepted; `fit_version` inputs and the cache rule amended by ADR-0010
- Date: 2026-11-17

## Context

LLM calls cost money and results must be reproducible. When a prompt, ruleset, verifier or model
changes, old results must not be mixed silently with new ones.

## Decision

- `fit_version` is a hash of the prompt template, `guide.md`, the `fit_fields` section of the ruleset,
  verifier code versions, the number of calls and the model id.
- `ruleset_version` is a hash of the scoring and labels sections.
- Fit results are cached per domain and reused only when the domain, `fit_version` and the
  `content_hash` of the exact text sent to the model all match.
- Every FitResult and Score carries the versions that produced it.

## Consequences

- Any input change invalidates the relevant cache automatically.
- Verifier code needs an explicit version that is bumped when behaviour changes.
- Version comparisons and replays (evaluation) can be done on stored data.
