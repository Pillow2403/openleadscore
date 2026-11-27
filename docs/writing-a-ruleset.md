# Writing a ruleset

A ruleset is one YAML file that says what to ask about a company's website, how to check the
answers, how to score them and how to label the result. A new industry means a new ruleset, not
new code. This guide uses the fictional example
[`rulesets/examples/specialty_coffee_wholesale/`](../rulesets/examples/specialty_coffee_wholesale/)
throughout. It runs offline in the quickstart, so you can change it and see the effect at once.
The complete reference is the JSON Schema, [`rulesets/schema.json`](../rulesets/schema.json):
editors such as VS Code use it for completion when the file starts with
`# yaml-language-server: $schema=../../schema.json`.

## The loop: edit, validate, run

```bash
cp -R rulesets/examples/specialty_coffee_wholesale rulesets/examples/my_industry
# edit rulesets/examples/my_industry/ruleset.yaml and guide.md
uv run ols ruleset validate rulesets/examples/my_industry/ruleset.yaml
uv run ols ruleset version rulesets/examples/my_industry/ruleset.yaml
```

`validate` checks the schema, every reference between sections and, for a generated prompt, the
guide (see below). It prints one line per problem. `version` prints `ruleset_version`, the hash of
the sections that change scores and labels.

To see how scoring changes reach the labels, edit the points or labels of the coffee ruleset and
run `uv run ols quickstart --out /tmp/quickstart.xlsx`. The quickstart's recorded answers belong
to the coffee ruleset, so keep its fields and values as they are for this.

## Sections

### `profile` and `description`

`profile` is a lower-case name. `description` says who scores whom. It is the first line of a
generated prompt, so write it for the model:

```yaml
profile: specialty_coffee_wholesale
description: >-
  Fictional specialty coffee roaster selling wholesale beans to cafes, restaurants and offices.
```

### `fit_fields`: the facts to find

Each field is one question about the business, with the values the model may answer:

```yaml
fit_fields:
  business_type:
    question: "What type of business is this?"
    type: enum                      # exactly one value (or unknown)
    values: [specialty_cafe, roaster, restaurant, grocery, office_supplier, other]
    unknown_allowed: true
    verifiers:
      - min_confidence: {min: 0.6}
      - require_evidence: {}
  brands_sold:
    question: "Which of these coffee brands does the business sell or serve?"
    type: multi_enum                # a list of values, possibly empty
    values: [Ember Hollow, Lantern Peak, Thistlemoor]
    verifiers:
      - min_confidence: {min: 0.6}
      - sales_pages_only: {exclude_url_parts: [/blog, /news, /press]}
      - quote_in_page:
          name_patterns: {Ember Hollow: '\bember[\s\-_.]*hollow\b', ...}
```

Types are `enum`, `multi_enum` and `number`. A `number` field is never answered by the LLM; it
comes from another source (`source:`, such as a discovery provider) and is usually
`enabled: false` until that source exists. The model's answers are checked three times over:
each value needs a quote copied from the page, the verifiers below, and a majority of the three
runs.

### Verifiers

Verifiers are code, chosen and configured by name, and they run in the order listed. A value that
a verifier rejects becomes `unknown`.

| Verifier | Parameters | What it does |
|---|---|---|
| `min_confidence` | `min` | Rejects a value whose confidence is below `min` |
| `require_evidence` | — | Rejects a value without evidence |
| `accept_without_evidence` | `values` | Accepts these values without evidence and skips the verifiers after it (a "neutral" value) |
| `quote_in_page` | `values` (optional), `name_patterns` (optional), `page_signals` | Accepts a value only when a quote is found on the page, and, with `name_patterns`, when the quote also names the value (one regular expression per value) |
| `sales_pages_only` | `exclude_url_parts` | Drops evidence from URLs such as `/blog`; rejects the value when nothing is left |
| `reject_seasonal_sale` | `value`, `set_to`, `sale_ref`, `budget_ref` | Turns `value` into `set_to` when every quote is about a sale and none uses a budget word (a happy hour is not a budget positioning) |
| `other_neutral` | `field`, `equals`, `set_to` | Sets this field to `set_to` when `field` equals `equals` |
| `default_when_known` | `field`, `set_to` | Replaces `unknown` with `set_to` when `field` is known (also after the vote) |
| `brand_sold` | `training_ref`, `seller_ref`, `care_ref`, `wig_ref`, `wig_care_ref` | `wig_wholesale` only: rejects a brand mentioned only for training or care products |
| `luxury_medical_evidence` | `value`, `set_to`, `min_price`, `medical_ref`, `insurance_ref`, `insurance_action_ref` | `wig_wholesale` only: keeps a luxury/medical segment only with a price or medical sign |

The `*_ref` parameters name entries of `keywords`, regular expressions per language:

```yaml
keywords:
  sale_words:
    - {lang: en, pattern: '(\d+\s*%\s*off|\b(sale|promo(tion)?s?|coupons?|happy hour|deals?)\b)'}
    - {lang: es, pattern: '(\d+\s*%\s*de descuento|\b(oferta|promoci(ón|on)|cup(ón|on)|rebaja)\b)'}
```

### `regions` and `page_scan`

A region lists the languages whose keywords apply, the price reader and the countries of its
leads. A lead in no region is not researched.

```yaml
regions:
  US:
    languages: [en, es]
    prices: us_dollar
    countries: [US]
```

`page_scan.link_words` adds industry words to the generic words in code that pick the pages to
read besides the home page (kinds `about`, `brands`, `shop`, `services`). `page_scan.mentions`
lists where a value's name appears in the raw HTML, so the model sees it even in a menu or an
image name.

### `llm`: the answer shape and the prompt

`llm.response` lists the JSON keys the model returns, in order, and which field each answers. The
structured-output schema is built from it. Without `llm.template`, the prompt is generated from
it too (ADR-0020), so the prompt and the schema always list the same keys and values:

```yaml
llm:
  response:
    name: CoffeeFitOutput
    answers:
      - {key: business_type, field: business_type, object: BusinessTypeField}
      - key: brands
        field: brands_sold
        object: BrandField
        value_key: brand
      - {key: segment, field: segment, object: SegmentField, default: neutral}
      - key: rationale
        description: One short sentence explaining the classification
```

- **`default`** (enum fields only, one of the field's values): when the pages show no clear sign,
  the model answers this value instead of `unknown`, and needs no evidence for it. Here a cafe
  with no sign of a price segment is `neutral`.
- **`flag_key`** (an enum field with exactly two values): the model answers true or false, mapped
  to the first and second value; `detail_key` keeps an extra text answer, such as an association
  name.
- An answer without `field` (here `rationale`) is kept with the results but never scored.

**`guide.md`** next to the ruleset (or the file named by `llm.guide`) is inserted verbatim into a
generated prompt, under "Guide". Use it for definitions the question alone cannot give. Name
each heading after a fit field or an answer key (`## business_type`, `## brands`). A heading such
as `## brand` that names neither is an error, because the model would read rules for a key it is
not asked for. Free headings such as `## General notes` are allowed.

A ruleset may instead bring its own `template` and `guide`, used verbatim, for example a prompt
of your own kept in a local overlay (below). Any change to the prompt, a question, a value or a
verifier changes `fit_version`, so earlier research of a domain is not reused.

### `groups`, `fit_rules`: points from facts

```yaml
groups:
  coffee_service: [specialty_cafe, restaurant, office_supplier]

fit_rules:
  - {id: F-TYPE, field: business_type,
     points: {specialty_cafe: 30, restaurant: 15, office_supplier: 15, grocery: 10,
              roaster: 0, other: 0}}
  - {id: F-BRAND, field: brands_sold, count_points: {"1": 10, "2+": 20}}
  - {id: F-SEGMENT, field: segment, points: {premium: 10, budget: -10, neutral: 0}}
```

A rule uses one of `points` (value → points), `count_points` (number of values; keys `N` or
`N+`), `any_points` (any value) or `threshold_points` (a number field above a threshold). An
unknown value gives no points. Every rule that gives points appears in the output's breakdown
with its `id`.

### `engagement` or `readiness`: points from behaviour

A ruleset declares one of them. **Engagement** counts the lead's events (from your events CSV)
in a window before the scoring time, each type once:

```yaml
engagement:
  window_days: 60
  count: once_per_type
  points: {sample_request: 30, wholesale_inquiry: 25, price_list_download: 15,
           email_click: 10, email_open: 5}
```

**Readiness** (ADR-0016) is for leads without events, such as leads found through discovery.
Its signals are found by code: `has_online_store`, `has_email`, `has_phone` and
`location_count_gte` (`params: {min: 2}`). It has a `max_points` cap, exclusive `group`s and
`flags`. See `rulesets/examples/wig_wholesale_discovery/ruleset.yaml`.

### `score`, `exclusions`, `labels`

```yaml
score: {min: 0, max: 100}          # the total is clamped

exclusions: [internal, competitor, no_contact_info, test, existing_customer]

fit_exclusions:                     # a verified fact that excludes the lead
  - {reason: competitor, when: {field_in: {business_type: [roaster]}}}

labels:                             # top to bottom, first match wins
  - {label: Excluded,     when: excluded}
  - {label: Needs Review, when: {field_unknown: business_type}}
  - {label: Hot,          when: {total_gte: 60, field_in_group: {business_type: coffee_service}}}
  - {label: Warm,         when: {total_gte: 35}}
  - {label: Cold,         when: always}
```

Conditions combine `field_in`, `field_not_in`, `field_unknown`, `field_in_group` and `total_gte`.
All the parts of a condition must hold. An excluded lead scores 0 and gets the label of
`when: excluded`.

Exclusions that apply before any research:

- `domain_exclusions`: leads on listed domains (or their subdomains) are excluded with the rule's
  reason, and their websites are never fetched.
- `no_contact_info`: when listed, a lead with no email, website, domain or phone is excluded.
- `company_exclusions`: the next section.

### `company_exclusions` and your overlay file

Some exclusions need your own company's data, and that data belongs on your machine, not in the
ruleset you share:

```yaml
company_exclusions:            # in the ruleset: empty lists
  internal_domains: []         # internal: your own domains (subdomains too)
  test_names: []               # test: company names such as "test *" ('*' is the only wildcard)
  test_emails: []              # test: when every email matches, such as "*@qa.example.com"
  existing_customer_statuses: []   # existing_customer: your CRM's customer statuses
```

Put your values in an overlay file that `extends` the ruleset. `rulesets/local/` is ignored by
git for this:

```bash
cp -R rulesets/local.example rulesets/local
uv run ols ruleset validate rulesets/local/my_company.yaml
```

```yaml
# rulesets/local/my_company.yaml
extends: ../examples/specialty_coffee_wholesale/ruleset.yaml
company_exclusions:
  internal_domains: [ourroastery.example]
  test_names: ["test *", "*demo account*"]
  test_emails: ["*@qa-testing.example"]
  existing_customer_statuses: [Customer, Closed Won]
```

An overlay replaces only the sections it gives (here `company_exclusions`; `null` removes a
section). It has its own `ruleset_version`, but the same `fit_version` as the ruleset it
extends, so it reuses that ruleset's research. Reasons are checked in this order: internal,
domain exclusions (competitor), no contact info, test, existing customer. Patterns are never
regular expressions.

### Keeping your company's prompt private

Your own prompt and guide may name your company, your customers or your internal process. Keep
them out of the repository with an overlay in `rulesets/local/` (ignored by git) that brings its
own `llm` section. Prompt files are read relative to the file that declares `llm`, so they sit
next to the overlay:

```text
rulesets/local/my_prompt/
  ruleset.yaml   # extends the shared ruleset, replaces only `llm`
  prompt.md      # your template, verbatim
  guide.md       # your guide, verbatim
```

```yaml
# rulesets/local/my_prompt/ruleset.yaml
extends: ../../examples/wig_wholesale/ruleset.yaml
llm:
  template: prompt.md
  guide: guide.md
  service_tier: default
  response:          # copy the shared ruleset's `llm.response` unchanged
    ...
```

The overlay replaces the whole `llm` section, so copy every key of the shared one and change only
the files. With the same text and the same keys, the overlay has the `fit_version` your private
prompt always had, so research done with it stays valid (this project keeps its production
parity this way, R-17). Check it with `uv run ols ruleset validate` before a run, and run
research and scoring with the overlay's path.

## Versions and what they invalidate

| Change | `ruleset_version` | `fit_version` (research must be redone) |
|---|---|---|
| Points, labels, groups, engagement, readiness, exclusions | changes | — |
| Questions, values, verifiers, keywords, regions, page_scan, llm, guide, prompt | — | changes |
| A field's allowed values | changes | changes |
| Spelling out a default value, comments, key order | — | — |

Record every change of scoring behaviour in your own change log, as this project does in
[`docs/rule_changes.md`](rule_changes.md).
