# ADR-0020: A prompt generated from the ruleset

- Status: Accepted
- Date: 2026-11-27

## Context

Every ruleset had to bring a prompt template and a guide. `wig_wholesale` must keep the original
production prompt verbatim (R-06), but a new ruleset should work from its fit fields alone, with
the same security and evidence rules (BL-038).

## Decision

- `llm.template` and `llm.guide` are optional; a template still needs a guide. Without a template
  the prompt is generated (`enrich/fit/llm/generated.py`): the ruleset's description, generic
  rules (untrusted website content, only what the pages show, no guessing, `unknown`, verbatim
  quotes with their page, confidence, the mentions and association sections), the guide verbatim
  when there is one (`llm.guide`, else `guide.md` next to the ruleset if it exists), then every
  key of `llm.response` in order with its field's question and allowed values.
- The prompt and the structured-output schema are built from the same `llm.response` and fit
  fields, so they list the same keys and values.
- Fit fields of type `number` are not answered by the LLM (integrity check), so the generator has
  no wording for them.
- The wording is code, with `TEMPLATE_VERSION` (`generated_v1`) written as a comment in the
  template. The generated template is passed to `fit_version` as the prompt template, so a change
  of wording, version, description, question or value is a new fit_version. The comment is
  removed from the text sent to the model.
- `load_prompt_files` takes the ruleset instead of its `llm` section.

## Consequences

- A new industry needs a ruleset and, optionally, a guide; no prompt file.
- `wig_wholesale` and `wig_wholesale_discovery` keep their files: their fit_versions are
  unchanged (locked by tests) and the LLM parity harness gives the same results.

## Addendum (2026-11-27): generated_v2

- An answer of an enum field answered with a value may declare `default` (one of the field's
  values, checked when the ruleset loads). The generated prompt then says to answer that value,
  not `unknown`, when the pages show no clear sign of another value, and that it needs no
  evidence; the two general rules mention the default only when some answer has one, so a
  ruleset without defaults gets the same text as with generated_v1. An unset `default` is left
  out of the `llm` section's dump, so the fit_version of a ruleset that never sets one does not
  change (`wig_wholesale`, `wig_wholesale_discovery`).
- Guide headings: in a generated prompt, a guide heading `## <name>` whose name is a lower-case
  identifier must name a fit field or an answer key; otherwise loading the prompt fails
  (`PromptError`), and `ols ruleset validate`, `ols research` and `ols score` report it. An error,
  not a warning, because the model would read definitions for a key it is not asked for, and a
  warning in a long run is easy to miss. Other headings (`## General notes`) are free. A verbatim
  template and its guide are not checked: they are kept as written (R-06).
- `TEMPLATE_VERSION` is `generated_v2`; `specialty_coffee_wholesale` sets `default: neutral` for
  `segment` and names its guide heading `## brands` after the answer key.
