# Running on real data

The quickstart (`uv run ols quickstart --out /tmp/quickstart.xlsx`) shows every stage on
fictional data, offline. This guide covers real leads and real websites, which cost money (LLM
calls) and touch other people's servers (fetching). Scoring itself is free and offline.

## 1. A key of your own, with a spending limit

Research calls the OpenAI API with your key, read from the environment variable
`OPENAI_API_KEY`. `.env.example` lists every variable name the project reads.

- Create a separate API project and key for openleadscore, and set a monthly spending limit on
  that project in the provider's dashboard. The project's own budget (below) is a second limit,
  not a replacement.
- Keep the key out of the repository and out of shell history files you share. Never commit an
  `.env` file: git ignores `.env*` except `.env.example`.

## 2. Prepare the inputs

```bash
uv run ols db migrate                       # creates .ols/ols.sqlite (gitignored)
uv run ols ruleset validate rulesets/local/my_company.yaml
uv run ols leads domains --leads leads.csv --ruleset rulesets/local/my_company.yaml \
    --out reports/raw/domains.txt
```

Keep every file with real company data in `reports/raw/`, and your own company values
(internal domains, test accounts, customer statuses) in an overlay in `rulesets/local/`. Git
ignores both (see [writing-a-ruleset.md](writing-a-ruleset.md#company_exclusions-and-your-overlay-file)).
Read the domains file before a paid run: you can delete lines.

To find new leads instead, `ols discover` queries OpenStreetMap's public Overpass server. Its
usage policy is respected in code: at most 100 queries a day, answers cached, no retries.

```bash
uv run ols discover --ruleset rulesets/examples/wig_wholesale_discovery/ruleset.yaml \
    --area US-RI --out reports/raw/ri.txt --call-list reports/raw/ri-calls.csv
```

## 3. Always a dry run first

```bash
uv run ols research --domains-file reports/raw/domains.txt \
    --ruleset rulesets/local/my_company.yaml --dry-run
```

A dry run fetches the websites and stores what it found, then estimates the LLM cost. It makes no
LLM call and needs no key. The summary shows:

- how many websites could be read;
- how many were blocked, by robots.txt or an anti-bot page;
- how many were nearly empty, for example sites that need JavaScript;
- the estimated cost: the expected cost with the provider's prompt cache, and an upper bound
  without it.

Excluded domains (competitors, platforms, personal email domains) are never fetched.

## 4. The paid run, with a budget

```bash
export OPENAI_API_KEY=...   # your own key, in your shell only
uv run ols research --domains-file reports/raw/domains.txt \
    --ruleset rulesets/local/my_company.yaml --budget-usd 2
```

- **Budget**: before each domain the run reserves the domain's expected cost. It stops cleanly when
  the next domain would go over `--budget-usd`; domains already started finish. The real cost of
  every call is stored (`llm_calls`) and summed in the summary.
- **Preflight**: one tiny call checks the key, the model and your rate limits before anything else.
  A missing permission, no credit or an unknown model stops the run before it starts.
- **Cache**: results are kept 75–105 days per domain and ruleset `fit_version`; running again
  costs nothing for domains already done. A stopped run resumes where it stopped. A change to a
  question, value, verifier or the prompt is a new `fit_version`, so those domains are researched
  again.
- **Time**: `--workers` (default 8) researches domains in parallel, at most one request per second
  per website; `--time-limit` (minutes) starts no new domain after the limit; `--limit N` takes
  only N new domains.

**Reference cost.** Real runs with the default settings (3 calls per domain, reasoning effort
`low`) cost about **0.0008–0.0026 USD per domain**, depending on page length and prompt caching.
A first run of 1,000 domains is therefore about 1–3 USD. Your run's own estimate from the dry run
comes first, and prices change: the dated price table is
`src/openleadscore/enrich/fit/llm/prices.yaml`.

## 5. Score

```bash
uv run ols score --leads leads.csv --events events.csv \
    --ruleset rulesets/local/my_company.yaml --out reports/raw/scores.xlsx
```

Scoring reads only the store: no fetch, no LLM call, no cost. You can rescore with other points
or labels as often as you like. A lead whose research failed or is missing is still scored,
without fit values. With the coffee or wig labels it then shows as Needs Review.

## Being polite to websites

The fetcher follows the rules of section 8 of [ARCHITECTURE.md](ARCHITECTURE.md):

- it names the project and its repository in its User-Agent;
- it obeys robots.txt;
- it sends at most one request per second to each website, and reads at most four pages per site;
- it does not run JavaScript, retry, rotate addresses or hide what it is.

A website that blocks it (robots.txt, HTTP 403/429, an anti-bot page) is recorded as blocked and
skipped. It is never worked around. If a site owner asks you to stop, add their domain to a
`domain_exclusions` rule in your overlay.

## On macOS

Terminal may refuse to paste a long command ("paste protection"). Put the command in a small
script file, for example `run.sh`, and type `sh run.sh`. Long runs should also keep the Mac
awake: `caffeinate -i sh run.sh`.
