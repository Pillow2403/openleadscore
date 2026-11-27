# wig_wholesale

A wholesale supplier of wigs and hair systems scores hair businesses: wig shops, salons,
barbershops, beauty supply stores and hair loss clinics. The scoring sections (fit rules,
engagement, exclusions, labels) and the checks of the model's answers (verifiers, keywords) are a
port of an original production system, with parity proven by differential tests
([`docs/rule_changes.md`](../../../docs/rule_changes.md), R-01 to R-09).
`wig_wholesale_discovery` extends it for leads found through discovery.

Files:

- `ruleset.yaml`: everything that decides the scores, with a comment on each section.
- `guide.md`: the definitions the model follows, inserted verbatim into the prompt.
- No prompt file.

## Prompt and guide of this public example

This example does not use the original system's prompt or guide (R-17, R-18):

- **The prompt is generated** from the ruleset and the guide (`generated_v2`,
  [ADR-0020](../../../docs/adr/0020-generated-prompt.md)). The exact text sent to the model is a
  test snapshot:
  [`tests/fixtures/wig_wholesale/expected_instructions.md`](../../../tests/fixtures/wig_wholesale/expected_instructions.md).
- **The guide was written for this example** from what the public ruleset says: the allowed
  values, the verifiers and their parameters, and the keywords.

So the model's answers can differ from those of the prompt the rules were first used with, and
the quality of this prompt has not been measured. Measure it on your own labelled sample before
you rely on it.

To run with a prompt and guide of your own, verbatim, keep them out of the repository in a local
overlay that extends this ruleset and brings its own `llm` section. See
[Keeping your company's prompt private](../../../docs/writing-a-ruleset.md#keeping-your-companys-prompt-private).
With the same text and keys, the overlay keeps the `fit_version` your prompt always had.

## Try it

```bash
uv run ols ruleset validate rulesets/examples/wig_wholesale/ruleset.yaml
uv run ols ruleset version rulesets/examples/wig_wholesale/ruleset.yaml
```
