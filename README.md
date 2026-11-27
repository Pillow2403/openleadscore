# openleadscore

Open-source, industry-agnostic framework for scoring B2B leads. Licensed under Apache-2.0.

> **Status: pre-alpha.** Rulesets, the scorer, website research with an LLM (tested offline
> only), CSV leads and events, CSV and Excel output and OpenStreetMap discovery exist; CRM
> connectors and writeback do not yet. See [BACKLOG.md](BACKLOG.md).

## Quickstart (offline, no key, a few minutes)

The quickstart runs the whole pipeline (research of each lead's website, checks of the answers,
scoring, labels) on ten fictional coffee businesses, with the
[`specialty_coffee_wholesale`](rulesets/examples/specialty_coffee_wholesale/README.md) example
ruleset. It needs no API key and no network: the websites are fictional HTML files and the LLM
answers were recorded in advance (`examples/quickstart/`). The results are illustrative.

1. Install [uv](https://docs.astral.sh/uv/), then, from a clone of this repository:

   ```bash
   uv sync --locked
   ```

2. Run it (it uses a temporary database of its own, never your default one). Write the file
   outside the repository, for example to `/tmp` (on Windows `%TEMP%\quickstart.xlsx`):

   ```bash
   uv run ols quickstart --out /tmp/quickstart.xlsx
   ```

   Expected output (after a warning that the results are illustrative):

   ```text
   Researched 10 fictional domains offline: 9 ok
   Scored 10 of 10 leads as of 2026-11-15T00:00:00+00:00
   Labels: Hot 3, Cold 3, Warm 2, Needs Review 1, Excluded 1
   ```

3. Open `/tmp/quickstart.xlsx` in Excel, LibreOffice or Google Sheets.

What the sheets and columns mean:

| Sheet | Column | Meaning |
|---|---|---|
| Summary | | When and how the leads were scored: ruleset, its versions, research cost, leads per label |
| Leads | `label` | Hot, Warm, Cold, Needs Review (the website did not show enough) or Excluded |
| Leads | `total`, `fit`, `engagement` | Points: fit from the website, engagement from recent events, total clamped to 0–100 |
| Leads | `exclusion_reason` | Why an excluded lead is not scored (here: another roaster is a `competitor`) |
| Leads | `research` | `ok`, `failed` (for example a nearly empty website) or `none` |
| Breakdown | `rule_id`, `points`, `reason` | Every rule that gave points, such as `F-TYPE 30 business_type=specialty_cafe` |
| Evidence | `field`, `value`, `quote`, `url` | The sentence of the website behind each fit value, checked against the page |

The leads cover each label on purpose: Lantern Street Espresso is Hot (a specialty cafe that
serves two of the brands and asked for a sample), Blank Canvas Cafe needs review (its website
says only "Coming soon"), Ridgeline Roasters is excluded as a competitor, and Sunny Side Diner's
"happy hour" is not taken as a budget positioning. Change `examples/quickstart/events.csv` or the
ruleset and run it again to see the points move. More in [docs/quickstart.md](docs/quickstart.md).

## Run on real data

Research of real websites calls the OpenAI API, which costs money; scoring itself never does.

1. Put your leads (and events) in CSV files, as described in
   [Your own leads: CSV files](#your-own-leads-csv-files), and check your ruleset:

   ```bash
   uv run ols ruleset validate rulesets/examples/specialty_coffee_wholesale/ruleset.yaml
   uv run ols db migrate
   uv run ols leads domains --leads leads.csv \
       --ruleset rulesets/examples/specialty_coffee_wholesale/ruleset.yaml --out reports/raw/domains.txt
   ```

2. Always start with a dry run: it fetches the websites and estimates the LLM cost, without any
   LLM call and without a key.

   ```bash
   uv run ols research --domains-file reports/raw/domains.txt \
       --ruleset rulesets/examples/specialty_coffee_wholesale/ruleset.yaml --dry-run
   ```

3. Set your own OpenAI key in the environment (`OPENAI_API_KEY`; see `.env.example` for every
   variable name, and never commit a key), then run with a budget in US dollars. The run stops
   before it could spend more, and results are cached, so a second run costs nothing for domains
   already done.

   ```bash
   uv run ols research --domains-file reports/raw/domains.txt \
       --ruleset rulesets/examples/specialty_coffee_wholesale/ruleset.yaml --budget-usd 2
   uv run ols score --leads leads.csv --events events.csv \
       --ruleset rulesets/examples/specialty_coffee_wholesale/ruleset.yaml --out reports/raw/scores.xlsx
   ```

Keep outputs with real company data in `reports/raw/`, which git ignores, and your own company
data (internal domains, test accounts, customer statuses) in an overlay in `rulesets/local/`
([example](rulesets/local.example/my_company.yaml)).

On macOS, Terminal may refuse to paste a long command ("paste protection"). Put the command in a
small script file, for example `run.sh`, and run `sh run.sh` instead.

Two example rulesets come with the project: `wig_wholesale`, the scoring rules of an original
production system with a generated prompt and a guide written for the public example
([its README](rulesets/examples/wig_wholesale/README.md)), and `specialty_coffee_wholesale`, a
fictional coffee roaster that shows how to apply the framework to another industry
([its README](rulesets/examples/specialty_coffee_wholesale/README.md) explains each section).

## Purpose

openleadscore scores leads by combining two parts:

- **Fit**: facts about the company, extracted from its public website by an LLM. Each fact comes with
  a verbatim quote that code checks against the fetched page.
- **Engagement**: deterministic counts of recent actions (forms, page views, email clicks) from the
  source system.

Scoring rules, the questions sent to the LLM and the labels are declared in a **ruleset file**, not in
code. A new industry means a new ruleset, not a fork.

## Principle: AI finds facts, code scores

The LLM is used in exactly one place: answering ruleset-defined questions about a website, with
evidence. A value whose quote is not found on the page is rejected. Everything else (normalizing,
counting, scoring, labeling) is deterministic and reproducible. Details in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [ADR-0002](docs/adr/0002-ai-finds-facts-code-scores.md).

## Your own leads: CSV files

Leads you already have, for example a CRM export, are read from a CSV file with a header row
(UTF-8; Excel's "CSV UTF-8" works). Required columns: `source_id`, `company`, `country`, and
`website` or `domain`; optional: `email`, `phone` (several separated by `;`), `status`,
`created_at`. Events, for engagement, go in a second CSV: `source_id`, `type` (one of the
ruleset's engagement types, such as `wholesale_form`), `occurred_at` (ISO 8601, for example
`2026-11-20` or `2026-11-20T14:30`; empty when unknown). If your columns have other names, name
them in a mapping file instead of renaming them:

```yaml
leads:
  source_id: Record ID
  company: Company name
  website: Website URL
  country: Country/Region
  email: Email
  created_at: Create Date
events:
  source_id: Record ID
  type: Activity
  occurred_at: Date
```

```bash
uv run ols leads domains --leads leads.csv --mapping mapping.yaml \
    --ruleset rulesets/examples/wig_wholesale/ruleset.yaml --out reports/raw/leads.txt
uv run ols score --leads leads.csv --events events.csv --mapping mapping.yaml \
    --ruleset rulesets/examples/wig_wholesale/ruleset.yaml --out reports/raw/leads-scores.xlsx
```

The first command writes each lead's research domain once (the input of `ols research
--domains-file`); the second scores every lead from the stored research and its events, with no
fetch and no LLM call. A problem in a file is reported with its line number. Design:
[ADR-0018](docs/adr/0018-csv-leads-source.md).

The output format follows the file ending of `--out`: `.csv` (one row per lead, in the order of
the input) or `.xlsx`, a workbook with the sheets Summary (date, ruleset and fit versions,
research cost, leads per label), Leads (highest score first), Breakdown (points per rule),
Evidence (the quote and page behind each fit value) and, when OpenStreetMap data is used,
Attribution. Other formats can be added by a package through the entry point group
`openleadscore.sinks` ([ADR-0019](docs/adr/0019-csv-and-excel-sinks.md)).

## Discovery: finding leads in OpenStreetMap

`ols discover` looks for the business types of a ruleset's `discovery` section (OpenStreetMap tag
filters) in one area, given as an ISO 3166-2 code (`US-RI`) or a country code (`US`), through
the [Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API):

```bash
uv run ols db migrate
uv run ols discover --ruleset rulesets/examples/wig_wholesale/ruleset.yaml --area US-RI \
    --out reports/raw/ri.txt
```

It writes `reports/raw/ri.txt`, one `domain,country` line per company website (the input of
`ols research --domains-file`), and `reports/raw/ri.csv` with every place found (name, website,
email, phone, address, OSM id, matched tags, and why a place gives no domain: no website, a
social network or other platform, a personal email domain). With `--call-list
reports/raw/<name>-callist.csv` it also writes the places to call instead of research: no website
or a platform page, with name, phone, email, address and state. These files name real businesses:
keep them in the gitignored `reports/raw/`. A whole-country search for one type, for example
`--area US --types wig_shop`, is one query; the state of each place is then its `addr:state` tag.

It is polite to the public server: one query per area and business type, no retries (it stops on
HTTP 429, 502 or 504 and says so), answers cached for 30 days (`--cache-days`), and at most 100 queries
a day per endpoint. Use `--endpoint` for another Overpass server, and `--own-endpoint` only for
a server of your own. Design: [ADR-0015](docs/adr/0015-osm-overpass-discovery.md),
[ADR-0017](docs/adr/0017-country-discovery-and-call-list.md).

**Attribution.** Data from OpenStreetMap is © OpenStreetMap contributors and available under the
[Open Database License (ODbL)](https://www.openstreetmap.org/copyright). Every export of
`ols discover` carries the line "© OpenStreetMap contributors, ODbL"; keep it when you share the
data.

## Documentation

- [Quickstart](docs/quickstart.md), [running on real data](docs/running-on-real-data.md)
- [Writing a ruleset](docs/writing-a-ruleset.md), [a connector](docs/writing-a-connector.md),
  [a discovery provider](docs/writing-a-discovery-provider.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Architecture decision records](docs/adr/)
- [Discovery provider research](docs/research/discovery-providers.md)
- [Scoring rule changes](docs/rule_changes.md)
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Code of conduct](CODE_OF_CONDUCT.md)

## License

[Apache-2.0](LICENSE). See also [NOTICE](NOTICE).
