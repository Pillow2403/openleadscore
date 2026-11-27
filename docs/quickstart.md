# Quickstart

`ols quickstart` runs the whole pipeline on ten fictional coffee businesses in a few seconds. It
covers website research, the checks of the answers, scoring and labels. You need no API key and
no network, and your own database is not touched. The results are illustrative: the websites are
fictional HTML files and the LLM answers were recorded in advance.

## Run it

From a clone of the repository, with [uv](https://docs.astral.sh/uv/):

```bash
uv sync --locked
uv run ols quickstart --out /tmp/quickstart.xlsx
```

From an installed package instead of a clone (`pip install openleadscore-<version>-py3-none-any.whl`
into a virtual environment), the same command works anywhere: the quickstart data and the example
rulesets ship inside the package. `ols ruleset examples` prints where the example rulesets are.

Write the file outside the repository (as above), or anywhere you like. A `quickstart.xlsx` in the
repository's root folder is ignored by git, but other places in the repository are not. On
Windows use for example `--out %TEMP%\quickstart.xlsx`. `--out` also takes a `.csv` file.

The command prints:

```text
WARNING: offline fixtures, results are illustrative.
Researched 10 fictional domains offline: 9 ok
Scored 10 of 10 leads as of 2026-11-15T00:00:00+00:00
Labels: Hot 3, Cold 3, Warm 2, Needs Review 1, Excluded 1
```

Open the file in Excel, LibreOffice or Google Sheets. The sheets are explained in the README's
Quickstart section.

## What happens

1. The leads in `examples/quickstart/leads.csv` are cleaned and their research domains chosen,
   as for a real leads file. Northgate Office Coffee has no website, so its email domain is used.
2. Each domain is researched with the real fetcher, page selection, text extraction, verifiers
   and vote of three runs. The websites come from `examples/quickstart/sites/` and the three
   answers per domain from `examples/quickstart/answers/`.
3. The leads are scored with the
   [`specialty_coffee_wholesale`](../rulesets/examples/specialty_coffee_wholesale/README.md) ruleset
   and their events (`events.csv`), as of 2026-11-15 (fixed in `quickstart.yaml`, so the result
   never changes).

Research goes into a temporary database that is deleted at the end.

## What each lead shows

| Lead | Label | Why |
|---|---|---|
| Lantern Street Espresso | Hot, 95 | Specialty cafe (30), two of the brands (20), premium tasting flights (10), a sample request and an email open (35) |
| Café Brisa | Hot, 75 | A website in Spanish; the region lists `es`, so its quotes count |
| Harbor Bean Bar | Hot, 65 | No sign of a price segment: the answer is the `default` value `neutral`, without evidence |
| Copperleaf Bistro | Warm, 45 | A restaurant is in the `coffee_service` group but scores less than a cafe |
| Northgate Office Coffee | Warm, 40 | Engagement (25) lifts a modest fit (15) |
| Sunny Side Diner | Cold, 15 | The model said "budget" because of a happy hour; `reject_seasonal_sale` turns it into `neutral` |
| Blank Canvas Cafe | Needs Review, 10 | Its website says only "Coming soon": nearly empty, so no LLM call and no business type |
| Maple Corner Market | Cold, 5 | "The lowest prices in town" is a budget positioning (−10) |
| Quiet Pages | Cold, 0 | A bookshop (`other`); its only event is older than the 60-day window |
| Ridgeline Roasters | Excluded, 0 | A roaster is a competitor (`fit_exclusions`), whatever its events |

## Play with it

- Change the points or labels of the coffee ruleset, or the events in
  `examples/quickstart/events.csv`, and run again (`git restore` puts them back).
- Copy `examples/quickstart/` elsewhere and point `ruleset:` in its `quickstart.yaml` (an
  absolute path) to an overlay with company exclusions, such as a copy of
  `rulesets/local.example/my_company.yaml` with `hello@lanternstreet.example`'s domain in
  `internal_domains`. Run with `--fixtures <your copy>` to see that lead excluded as `internal`.
- The recorded answers fit the coffee ruleset's fields and values. If you change those, the
  fixture answers no longer match. That is when to move to real data:
  [running-on-real-data.md](running-on-real-data.md).

## Safe by design

The fixture web and LLM exist only inside `ols quickstart`. They serve `.example` domains only:
those can never be real websites, and any other domain stops the command. Every stored answer
names its model with the suffix `-offline-fixture`. CI runs the quickstart from a clean checkout
and checks the labels of its Excel file (ADR-0022).
