# ADR-0003: Ruleset as YAML with JSON Schema; verifiers referenced by name

- Status: Accepted
- Date: 2026-11-17

## Context

The framework must support many industries without forks. Scoring rules, LLM questions and labels
differ per industry, while the verification and scoring logic should stay shared and tested.

## Decision

- Each profile is one YAML ruleset validated against `rulesets/schema.json` at load time.
- The ruleset declares fit fields (questions, allowed values, verifiers), keywords, groups, fit rules,
  engagement points, score bounds, exclusions and labels.
- Verifiers are code in a registry with typed parameters. The YAML chooses and parameterizes them; it
  never defines logic.
- The LLM prompt is generated from the ruleset plus a frozen `guide.md`.

## Consequences

- A new industry means a new ruleset file, not new code, as long as existing verifiers suffice.
- New kinds of logic require a new verifier in code, with tests, and a schema update.
- Every change to scoring rules is recorded in `docs/rule_changes.md`.
- Schema validation errors stop a run in preflight.
