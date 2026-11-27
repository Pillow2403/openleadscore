# specialty_coffee_wholesale (fictional example)

This ruleset shows how to apply openleadscore to an industry other than wigs. The business is
invented: a specialty coffee roaster that sells beans wholesale to cafes, restaurants and offices.
The brands `Ember Hollow`, `Lantern Peak` and `Thistlemoor` are invented too; no real company is
meant. Use it as a starting point for your own ruleset (`docs/` will hold a full guide, BL-020).

Files:

- `ruleset.yaml`: everything that decides the scores.
- `guide.md`: the definitions the model follows, inserted verbatim into the prompt. People who
  label evaluation data read the same text.
- No prompt file: without `llm.template`, the prompt is generated from the ruleset and the guide
  ([ADR-0020](../../../docs/adr/0020-generated-prompt.md)). The exact text sent to the model is
  kept as a test snapshot in
  [`tests/fixtures/specialty_coffee_wholesale/expected_instructions.md`](../../../tests/fixtures/specialty_coffee_wholesale/expected_instructions.md).

## The sections

**`profile`, `description`.** The profile name, and one sentence that also opens the generated
prompt, so write it for the model: who is scoring whom.

**`fit_fields`.** The facts the model looks for on a website. Each has a `question` (sent to the
model), a `type` (`enum`: one value, `multi_enum`: a list of values) and its `values`. The model
may always answer `unknown`; `unknown_allowed` documents that the field is often unclear.
`verifiers` are checks written in code that run on the model's answer, in order. This ruleset
reuses the built-in ones:

- `min_confidence`: drop answers the model itself is unsure of.
- `require_evidence`: a value needs a quote from the page.
- `sales_pages_only`: a brand quoted only on a blog or press page does not count.
- `quote_in_page`: the quote must really be on the page and must name the brand
  (`name_patterns`, regular expressions).
- `accept_without_evidence`, `other_neutral`, `default_when_known`, `reject_seasonal_sale`: the
  segment starts from `neutral`, a happy hour is not a budget sign, and a business that is not a
  coffee business is always `neutral`.

**`regions`.** Where the fit stage runs: the US, with English and Spanish keywords and US dollar
prices. A lead's country picks its region.

**`page_scan`.** Which extra pages of a website to read (`link_words`, added to the generic words
in code), and where to look for brand names in the raw HTML (`mentions`).

**`keywords`.** Regular expressions the verifiers use (`sale_words`, `budget_words`), one entry
per language.

**`llm`.** The JSON keys the model returns, in order, and which fit field each answers. The
structured-output schema and the generated prompt are both built from this list. `segment` has
`default: neutral`: with no clear sign, the model answers `neutral` instead of `unknown`, without
evidence. In `guide.md`, a heading `## <name>` must be a fit field or one of these keys (here
`## brands`, the key, rather than the field `brands_sold`); `ols ruleset validate` checks it.

**`groups`, `fit_rules`.** Points for fit values: a specialty cafe is worth most; a business that
already serves another specialty roaster's beans is used to buying wholesale coffee (`F-BRAND`); a
budget positioning costs points. The maximum Fit is 60.

**`engagement`.** Points for recent actions of a lead in your own systems (a sample request, a
wholesale inquiry, a price list download, email clicks and opens), each type once within 60 days.
They come from an events CSV (`ols score --leads ... --events ...`).

**`score`, `exclusions`, `fit_exclusions`, `labels`.** The total is clamped to 0–100. Another
roaster is a competitor, so `business_type: roaster` excludes the lead. Labels are tried from the
top: Excluded, Needs Review (business type unknown), Hot (60 or more and a coffee-serving
business), Warm (35 or more), Cold.

**`company_exclusions`.** For leads from a CRM or a leads file: your own domains (`internal`),
test accounts by company name or email pattern (`test`, `*` is the only wildcard) and the CRM
statuses of customers (`existing_customer`). The lists stay empty here; put your values in an
overlay that extends this ruleset, in `rulesets/local/` (ignored by git). Start from
`rulesets/local.example/my_company.yaml`. Reasons are checked in the order internal, competitor
(domain exclusions), no contact info, test, existing customer.

## Try it

```bash
uv run ols ruleset validate rulesets/examples/specialty_coffee_wholesale/ruleset.yaml
uv run ols ruleset version rulesets/examples/specialty_coffee_wholesale/ruleset.yaml
```
