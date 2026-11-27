# Architecture (v0.3)

> Status: **Approved by owner on 2026-11-17** (ruleset section 7 approved on condition that the
> example ruleset is identical to the original production rules; section 11 approved as written).
> Updated for v0.1 on 2026-11-27 to describe the code as it is (BL-020); why each part is built
> the way it is lives in the ADRs (section 16), and every change of scoring behaviour in
> `docs/rule_changes.md`. Project name: `openleadscore`. License: Apache-2.0 (ADR-0008).

## 1. Purpose

An open-source, industry-agnostic framework that scores B2B leads by combining:

- **Fit**: facts about the company, extracted from its public website by an LLM, each backed by a verbatim quote that code verifies.
- **Engagement**: deterministic counts of recent actions (forms, page views, email clicks) from the source system.

Scoring rules, the questions sent to the LLM, and the labels are **declared in a ruleset file**, not in code.

## 2. Core principles

1. **AI finds facts, code scores.** The LLM is used in exactly one place: answering ruleset-defined questions about a website, with evidence. Everything else is deterministic and reproducible.
2. **No evidence, no fact.** Every extracted value carries a quote and a URL. Code rejects values whose quote is not present in the fetched page text.
3. **Config over code.** A new industry means a new ruleset YAML, not a fork.
4. **Everything is versioned.** Fit results and scores carry version hashes derived from their inputs. Changing anything changes the version and invalidates cache.
5. **Safe by default.** Dry run is the default. Writing to a CRM requires a separate write token, a field allowlist, a backup, and an explicit flag.
6. **Pluggable edges, stable core.** Sources, discovery providers, LLM providers, event sources, sinks and stores are interfaces. The core never imports a vendor SDK.
7. **Legal and polite data collection.** Respect robots.txt, per-host rate limits, honest User-Agent. No SERP scraping, no browser spoofing, no IP rotation.

## 3. Pipeline

```
           ┌──────────────┐   ┌──────────────────┐
 sources → │  normalize   │ → │ enrich/fit (LLM) │ ─┐
 discovery │ clean, dedupe│   └──────────────────┘  │   ┌─────────┐   ┌───────┐
           │ exclude, flag│   ┌──────────────────┐  ├─→ │ scoring │ → │ sinks │
           └──────────────┘ → │ engagement (code)│ ─┘   └─────────┘   └───────┘
                              └──────────────────┘
                     all stages read/write via store/ ; every run has a run_id
```

A **run** is: preflight → load → normalize → (fit ∥ engagement) → score → label → sinks → run report.

**Preflight** (before any paid call): migrations applied, ruleset valid, each configured provider passes one cheap probe call, budget available. Any failure stops the run with a red status.

In v0.1 the stages are separate commands that share the store, so each step can be checked before the next one (and before anything is paid for):

| Command | Stage |
|---|---|
| `ols ruleset validate` / `version` / `schema` | Check a ruleset (schema, cross references, prompt files) and print its version or the JSON Schema |
| `ols db migrate` / `status` | Create or migrate the local SQLite store |
| `ols discover` | Discovery (section 8b): places from OpenStreetMap, a domains file and a call list |
| `ols leads domains` | Sources and normalize (section 9): the research domains of a leads CSV |
| `ols research` | Fit enrichment (section 8), `--dry-run` first |
| `ols score` | Scoring, labels and sinks (sections 10 and 11), from the store only |
| `ols quickstart` | Every stage above on fictional data, offline, with a temporary store (ADR-0022) |

## 4. Repository layout

```
src/openleadscore/
  core/          domain models (Lead, Event, Contact, FitResult, Score), typed errors
  sources/       source contracts (base.py), CSV leads and events, research domain + exclusions (leads.py)
  discovery/     DiscoveryProvider contract and models, OpenStreetMap provider (osm.py), run, outputs
  normalize/     domains (platforms, personal email providers), country, exclusions
  enrich/fit/    fetch/ (robots, rate limit, page selection, text, anti-bot), llm/ (provider, prompt,
                 generated prompt, cost, budget, cache), verifiers/, research/ (run, report)
  engagement/    window counting
  readiness/     readiness signals and checks (ADR-0016)
  scoring/       ruleset model, loader (extends), integrity checks, versions, scorer, labeler
  score/         inputs of `ols score` from the store, output rows
  sinks/         Sink contract, registry (entry points), CSV, Excel, formula-safe text
  store/         Store protocol, SQLite store, migrations/NNNN_*.sql
  quickstart/    fixture web and LLM of `ols quickstart` (ADR-0022)
  cli/           `ols` command
rulesets/
  schema.json
  examples/<name>/ruleset.yaml + guide.md (+ README.md)
  local.example/ an overlay with the user's company data; copy to the gitignored rulesets/local/
examples/quickstart/  fictional leads, events, websites and recorded answers of the quickstart
scripts/         license check, quickstart output check (CI)
docs/            ARCHITECTURE.md, guides (quickstart, writing-a-ruleset, writing-a-connector,
                 writing-a-discovery-provider, running-on-real-data), rule_changes.md, adr/
tests/           unit per rule/verifier, contract tests per interface, fixtures (fictional)
```

Not built yet, with their backlog entries: CRM connectors (`[hubspot]`, BL-004) and writeback (BL-009), further discovery providers (BL-006, BL-007), the Postgres store (BL-022), the evaluation toolkit and `golden.csv` files (BL-010), example workflows (BL-019).

## 5. Data model

All models are immutable dataclasses / Pydantic models with full type hints.

| Model | Key fields |
|---|---|
| **Lead** | `source`, `source_id`, `company_name`, `website`, `domain`, `country`, `status`, `emails[]`, `phones[]`, `created_at`. The research domain and the exclusion reason are derived by `sources/leads.py` (`PreparedLead`, section 9) |
| **Event** | `lead_id` (the lead's source id), `type` (ruleset-defined key), `occurred_at` (empty when the source has no date) |
| **Contact** | `value` (an email address or phone number), `source` (`osm`, `source` or the URL of the page it was found on) |
| **FitResult** | `field`, `status` (ok / unknown / rejected / error; only ok carries a value), `value` (enum value, number, or tuple of multi_enum values), `evidence_urls` (value → evidence page), `evidence_kinds` (value → `text` / `link` / `image`, set where `quote_in_page` confirmed the evidence), `details` (value → the LLM's extra answer, e.g. the association name), `votes` (agree / runs, e.g. 3/3). The domain, `fit_version`, served models, `content_hash` and expiry are columns of the `fit_cache` row that holds the results (section 12) |
| **Score** | `lead_id`, `total`, `fit`, `engagement`, `readiness`, `breakdown[]` (rule_id, points, reason), `label`, `ruleset_version`, `exclusion_reason`, `flags[]` (readiness flags) |
| **Run** | a `runs` row: `run_id`, command, `started_at`, mode (dry_run/live), params (with the `fit_version` of each region), `ruleset_version`, counts, cost, status, note |

A lead id of its own, stored leads and scores, and the CRM write backup (`WriteRecord`: run, batch, source id, field, old and new value, time) come with the CRM connector and writeback (BL-026, BL-009).

Fit is cached **per domain**, not per lead: many contacts can share a company.

## 6. Interfaces (plugin contracts)

Python `Protocol`s. Sinks are found through the entry point group `openleadscore.sinks`, so a separate package can add one (ADR-0019); sources and discovery providers are used from Python for now, and get entry point groups with the first connector that needs one (BL-004). How to write each: `docs/writing-a-connector.md`, `docs/writing-a-discovery-provider.md`.

```python
class SourceConnector(Protocol):           # sources/base.py; CsvLeadSource
    name: str
    def iter_leads(self, since: datetime | None = None) -> Iterator[Lead]: ...

class EventSource(Protocol):               # CsvEventSource; the scorer applies the window
    def iter_events(self, lead_ids: Sequence[str]) -> Iterator[Event]: ...

class DiscoveryProvider(Protocol):
    name: str
    license_notes: str          # shown to the user: storage/attribution terms
    license: str                # stored with every place, e.g. ODbL-1.0
    attribution: str            # printed and written in every export
    storage_policy: StoragePolicy   # store_all / ids_only / ttl_days (ADR-0004)
    def search(self, query: DiscoveryQuery) -> Iterator[DiscoveredCompany]: ...   # area + type filters

class LLMProvider(Protocol):
    def complete(self, request: LlmRequest) -> LlmResponse: ...   # one attempt: parsed answer, usage, served model and tier
    def probe(self, model: str, max_output_tokens: int) -> ProbeResponse: ...   # preflight: key, model, rate limits

class Sink(Protocol):                      # sinks/base.py; CsvSink, ExcelSink
    name: str
    suffixes: tuple[str, ...]              # file endings it writes, such as ".xlsx"
    def write(self, output: ScoreOutput, path: Path) -> None: ...

class Store(Protocol): ...      # runs, fit cache, LLM and fetch calls, snapshots, discovery
```

Rules for every plugin: no secrets in arguments or logs, typed errors (`AuthError`, `QuotaError`, `TransientError`, `NotFoundError`, `BlockedError`) so the core can decide stop vs retry vs skip. Implemented in `core/errors.py`: the base `PipelineError` (a short `code` and an optional `detail`), `TransientError` (may succeed later), `NotFoundError` (nothing usable exists) and `BlockedError` (the website refuses us: skip it, never work around it); the fetch stage maps every problem code to one of them (section 8). The LLM layer adds `AuthError`, `QuotaError` and `ModelNotFoundError` (subclasses of `StopRunError`, which stops a run) and `LlmTimeoutError` (section 8, step 5).

## 7. Ruleset (config)

One YAML file per profile, validated against `rulesets/schema.json` at load time. It defines **what to ask the LLM**, **how to verify answers**, **how to score**, and **how to label**.

The first shipped example is `rulesets/examples/wig_wholesale/`, a **1:1 port of the production rules** of the original system. Parity is proven by replay in step 3, not by reading.

```yaml
profile: wig_wholesale
description: Wholesale supplier of wigs and hair systems scoring hair businesses.

fit_fields:
  business_type:
    question: "What type of business is this?"
    type: enum
    values: [wig_specialist, full_service_salon, barbershop, beauty_supply,
             hair_loss_clinic, mens_hair_system, other]
    unknown_allowed: true
    verifiers:           # run in order on each LLM answer; see design notes
      - min_confidence: {min: 0.6}
      - require_evidence: {}
  competitor_brands:
    question: "Which of these brands' wigs or toppers does the business sell?"
    type: multi_enum
    values: [Aderans, Ellen Wille, Jon Renau]      # Rene of Paris intentionally not listed
    verifiers:
      - min_confidence: {min: 0.6}
      - sales_pages_only: {exclude_url_parts: [/blog, /news, /article, /post, /press]}
      - brand_sold: {training_ref: training_words, seller_ref: sell_words, care_ref: care_words,
                     wig_ref: wig_words, wig_care_ref: wig_care_words}
      - quote_in_page: {name_patterns: {Aderans: ..., Ellen Wille: ..., Jon Renau: ...}}
  association_member:    # yes/no, any hair or hair-loss association (e.g. AHLC, Transitions)
    question: >-
      Does the business's own website clearly state that it is a member of a hair or hair-loss
      association (for example American Hair Loss Council or Transitions International Group)?
    type: enum
    values: ["yes", "no"]
    verifiers:
      - min_confidence: {min: 0.6}
      - quote_in_page: {values: ["yes"], page_signals: true}   # text, or a link or logo
  competitor_site:       # not scored: "yes" excludes the lead (fit_exclusions below)
    question: >-
      Does this website belong to Aderans, Ellen Wille or Jon Renau (or their branch or
      subsidiary) itself, rather than a reseller?
    type: enum
    values: ["yes", "no"]
    verifiers:
      - min_confidence: {min: 0.6}
      - quote_in_page: {values: ["yes"]}   # text only: links and logos do not count
  segment:
    question: "Which market segment does the business serve?"
    type: enum
    values: [luxury_medical, discount_budget, neutral]
    verifiers:
      - accept_without_evidence: {values: [neutral]}
      - min_confidence: {min: 0.6}
      - require_evidence: {}
      # luxury_medical needs a found quote with a price >= 1200 USD, a medical word,
      # or an insurance word together with an insurance action word
      - luxury_medical_evidence: {value: luxury_medical, set_to: neutral, min_price: 1200,
                                  medical_ref: medical_words, insurance_ref: insurance_words,
                                  insurance_action_ref: insurance_action_words}
      - reject_seasonal_sale: {value: discount_budget, set_to: neutral, sale_ref: sale_words,
                               budget_ref: budget_words}
      - other_neutral: {field: business_type, equals: other, set_to: neutral}
      - default_when_known: {field: business_type, set_to: neutral}  # also after the vote
  google_rating:
    type: number
    source: discovery:google_places   # not LLM
    enabled: false                    # Places billing unavailable for the original account

regions:    # keyword languages, price reader, and which leads belong to the region
  US:
    languages: [en]
    prices: us_dollar
    country_names: [us, usa, u.s., u.s.a., united states, united states of america]  # exact
  EU:         # the original system's European trial; no European associations yet
    languages: [en, de, fr, it, es, nl, pl]
    prices: multi_currency
    countries: [AT, BE, BG, ..., SE, GB, CH, "NO", IS]   # ISO codes: EU27 + UK, CH, NO, IS

page_scan:  # what the fetch stage looks for besides page text (section 8)
  link_words:          # industry words for related pages, added to the generic words in code
    shop:
      - {lang: "*", words: [wig, hair-system, topper, perücke, perruque, peluca, ...]}
      - {lang: de, words: [perücken, zweithaar, haarersatz, ...]}   # also fr, it, es, nl, pl
  mentions: {field: competitor_brands, max_per_value: 5, snippet_chars: 120}
  associations:
    domains: {ahlc.org: American Hair Loss Council, transitionshair.org: Transitions International Group, ...}
    name_patterns: {American Hair Loss Council: ..., Transitions International Group: ...}
    max_per_page: 5

keywords:   # regular expressions ported verbatim from the original; one entry per language
  sell_words:
    - {lang: en, pattern: '\b(authorized|dealers?|retailers?|...)\b|...'}
    - {lang: de, pattern: '\b(führ(en|t)|sortiment|...)\b'}
    # ... fr, it, es, nl, pl
  training_words: [...]
  care_words: [...]
  wig_words: [...]
  wig_care_words: [...]
  insurance_words: [...]
  insurance_action_words: [...]
  medical_words: [...]
  sale_words: [...]       # English only, as in the original
  budget_words: [...]     # English only, as in the original

currencies:   # multi_currency price reader: ECB reference rates, units per 1 EUR (USD required)
  rates_date: "2026-10-30"
  per_eur: {EUR: 1.0, USD: 1.1172, GBP: 0.8338, CHF: 0.9194, SEK: 10.978, ...}
  words: {USD: ['\$', 'us\$', usd, dollars?], EUR: ['€', eur, euros?], SEK: [sek, kr, 'kr\.'], ...}

groups:
  hair_industry: [wig_specialist, full_service_salon, barbershop, beauty_supply,
                  hair_loss_clinic]   # mens_hair_system is not a hair business for Hot

fit_rules:               # max Fit = 80 with rating disabled, 90 with rating enabled
  - id: F-TYPE
    field: business_type
    points: {wig_specialist: 25, full_service_salon: 10, barbershop: 10,
             beauty_supply: 10, hair_loss_clinic: 10, mens_hair_system: 0, other: 0}
  - id: F-BRAND
    field: competitor_brands
    count_points: {"1": 15, "2+": 25}
  - id: F-ASSOC
    field: association_member
    points: {"yes": 20}  # once, however many associations
  - id: F-RATING
    field: google_rating
    enabled: false
    threshold_points: {gt: 4.5, points: 10}
  - id: F-SEGMENT
    field: segment
    points: {luxury_medical: 10, discount_budget: -15, neutral: 0}

engagement:
  window_days: 90        # window includes the instant exactly 90 days before as_of
  count: once_per_type
  count_undated: true    # undated form submissions count
  points: {wholesale_form: 30, pricing_page: 20, catalog_download: 15,
           email_click: 10, email_open: 5}

score: {min: 0, max: 100}

exclusions: [internal, competitor, no_contact_info, test, blacklisted, existing_customer, duplicate]

domain_exclusions:       # before any research; a subdomain matches too
  - reason: competitor
    domains: [aderans.co.jp, aderans.com, aderans.se, hairclub.com, bosley.com,
              ellen-wille.de, jonrenau.com]

fit_exclusions:          # after the lead's own exclusion, which always wins
  - {reason: competitor, when: {field_in: {competitor_site: ["yes"]}}}

labels:                  # evaluated top to bottom, first match wins
  - {label: Excluded,     when: excluded}
  - {label: Needs Review, when: {field_unknown: business_type}}
  - {label: Hot,          when: {total_gte: 60, field_in_group: {business_type: hair_industry}}}
  - {label: Warm,         when: {total_gte: 40}}
  - {label: Cold,         when: always}     # Cold = call later, not discard
```

Design notes:
- **Verifiers are code, referenced by name** from a registry with typed params. The YAML only chooses and parameterizes them; it never defines logic. Each verifier has unit tests and a `version`; a test pins the hash of each verifier's source, so changing the code without raising the version fails CI.
- **Keywords are per language.** A region lists the languages it uses; a keyword set combines the entries of those languages in ruleset order. Ported 1:1 from the original (R-03): the US region is the original production behaviour, the EU region the original system's European trial.
- **Regions own their leads.** A lead belongs to the first region whose `country_names` contain its country value exactly (lower case) or whose ISO `countries` contain its recognised country code; a country may belong to one region only. `prices` picks the price reader: `us_dollar`, or `multi_currency`, which needs the `currencies` section.
- **Page scan.** `link_words` kinds are `about`, `brands`, `shop`, `services`; a word list with `lang: "*"` applies in every region, otherwise only in regions listing its language. `mentions` reuses the `name_patterns` of the field's `quote_in_page` verifier (an error if it has none). Association name patterns must compile.
- Fit-stage sections (`fit_fields` questions and verifiers, `keywords`, `regions`, `currencies`, `page_scan`) do not change `ruleset_version`; they shape fit values, not scoring.
- A field's allowed values and verifiers come from the ruleset, and the ruleset's `llm` section describes the answer shape, so the structured-output **schema** is generated from the ruleset. The prompt text is the ruleset's own template plus its fixed guide when the ruleset names a template; without one it is generated from the same `llm` answer shape and fit_fields (ADR-0020), so the prompt and the schema list the same keys and values. `wig_wholesale` uses the original production template and guide verbatim, so its fit_fields `question`s are not sent to the model.
- Generic constructs the schema supports: `points` (value map), `count_points`, `any_points`, `threshold_points`, `when` conditions, `groups`, `enabled`, engagement `count_undated`, `fit_exclusions`.
- **Fit exclusions** turn a verified (voted) fit value into an exclusion: the scorer checks them in order on the known values of enabled fields, only when the lead has no exclusion of its own, and the first whose condition holds excludes the lead with its reason (one of `exclusions`). An unknown value never excludes. They belong to `ruleset_version`. `wig_wholesale` ports the original system's rule (R-08 here): a website that the vote says belongs to a competitor manufacturer itself is excluded as `competitor`.
- **Domain exclusions** list domains (each also matching its subdomains) whose leads are excluded before any research, with the rule's reason; the first matching rule wins. They are ruleset data because the domains are industry-specific, and a separate section from `fit_exclusions` because they must act before the fetch, when no fit value exists yet (R-09). They belong to `ruleset_version`. A website that redirects to a listed domain is not followed (section 8). `wig_wholesale` lists the competitor manufacturers and their subsidiaries, verbatim from the original (`competitor`). Generic lists that hold for every industry (platforms, personal email providers) are code (`normalize/domains.py`).
- **Readiness** (ADR-0016) replaces engagement for leads without events, such as leads found through discovery: a ruleset declares `engagement` or `readiness`, never both. Readiness lists signals (`id`, `type`, `params`, `points`, optional exclusive `group`: only the highest-scoring signal of a group that holds counts), a `max_points` cap and `flags` (set when none of the listed signals holds; a flag never excludes). Signal types are code in a registry (`readiness/signals.py`), never the LLM: `has_online_store` (the home page links to a page of kind "shop"), `has_email` and `has_phone` (OpenStreetMap tags, mailto:/tel: links and email addresses on the downloaded pages; free email providers count), `location_count_gte` (discovered places with the domain). `readiness` belongs to `ruleset_version` when present.
- **`extends`** (ADR-0016): a ruleset file may start from another one; each section it gives replaces the inherited one, `null` removes it; cycles and missing files are errors. Prompt files are read from the directory of the file that declares `llm`, so a child that keeps the fit sections has the parent's `fit_version` and shares its research cache. `rulesets/examples/wig_wholesale_discovery/` extends `wig_wholesale` with readiness instead of engagement and the flag `needs_contact` instead of the `no_contact_info` exclusion (R-11; weights are an untested hypothesis, BL-054); `wig_wholesale` itself is unchanged.
- **Company exclusions** (ADR-0021): `company_exclusions` declares the exclusions that need the user's own company data, for leads from a CRM or a leads file: `internal_domains` (`internal`), `test_names` and `test_emails` (`test`; patterns with `*` as the only wildcard, matched ignoring case, never regular expressions) and `existing_customer_statuses` (`existing_customer`). A list with values needs its reason in `exclusions`. Example rulesets keep the lists empty; the values belong in an overlay that `extends` the ruleset, in the gitignored `rulesets/local/` (example: `rulesets/local.example/my_company.yaml`). The section belongs to `ruleset_version` only when a list has values, and never to `fit_version`. The order in which reasons apply is in section 9.
- **Answer defaults** (ADR-0020, generated_v2): an answer of an enum field may declare `default`, one of the field's values, which a generated prompt asks for instead of `unknown` when the pages show no clear sign, without evidence. `specialty_coffee_wholesale` sets `segment` to `neutral` this way.
- **Integrity checks** at load time, besides the JSON Schema: references between sections (groups, rules, labels, exclusion reasons, keywords, verifier parameters, answer keys and objects), and for a generated prompt the guide's field headings (`## <name>` must be a fit field or an answer key). `ols ruleset validate` runs all of them.
- The three edge cases were confirmed against the original code (R-01 in `docs/rule_changes.md`): "hair industry" for Hot is wig_specialist, full_service_salon, barbershop, beauty_supply and hair_loss_clinic (not mens_hair_system); a non-hair lead scoring 60+ is Warm; membership is yes/no, so two associations give +20 once.

## 8. Fit enrichment

0. **Region**: the lead's country (or its IP country when the country is empty) selects the first ruleset region whose `country_names` contain it exactly (lower case) or whose ISO `countries` contain its recognised code (`normalize/country.py`: aliases, then pycountry). A lead in no region is not researched. The original ran one region per process (US in production, EU as a local trial) and matched US leads by exact values only, so "California" is not US.
1. **Fetch** (`enrich/fit/fetch/`, ported from the original; the rules that differ on purpose are recorded in `docs/rule_changes.md`: R-05 charset and R-07 anti-bot pages here, R-02 engagement window in section 7; everything else is proven identical by the fetch differential test): honest User-Agent naming the project and its repository; robots.txt per scheme and host (RFC 9309: 4xx allows everything; 5xx or a network error is "unreachable" and blocks, recorded apart from an explicit disallow); DNS looked up once per host (5 s limit); at most one request per second per host, robots.txt and redirects included, through a limiter shared by parallel fetchers, which also share the DNS and robots.txt caches (ADR-0014); 10 s connect, 20 s read and 30 s total per URL; 3 MB cap (the body is cut, the page is still used); redirects followed by hand, at most 5; no JavaScript and no retries. The home page tries `https://domain/`, `https://www.domain/`, `http://domain/`, moving on only after a network error. A home page that redirects to another domain (compared without "www.") is followed unless the target is refused (`fetch/redirects.py`, as in the original): a domain of the ruleset's `domain_exclusions` or a subdomain of one gives `redirect_to_<reason>_site` (`redirect_to_competitor_site`); otherwise an invalid host name, a platform (social networks, maps, directories, booking sites, marketplaces, link-in-bio; a subdomain matches) or a personal email domain (the Kikobeats free-email list plus the original system's additions, exact; US internet providers with subdomains) gives `redirect_to_platform`. The target's home page has already been downloaded by then (the fetcher follows redirects), but nothing else is, and the domain fails without an LLM call. Page selection: up to 3 internal links of the home page, classified about, brands, shop, services (first match in that order) by words in the decoded path or the link text; one page per kind first, then more; without a match, the links inside `nav` or `header`. There is no contact page and no fixed page list. Generic words in many languages are code (`fetch/link_words.py`); industry words are ruleset data (`page_scan.link_words`); words of a language apply only in regions that list it. Images, PDF, CSS, zip and video links are skipped. A body's charset is the first of: byte order mark (its U+FEFF is dropped), non-empty known header charset, `<meta charset>` or `http-equiv` in the first 2 KB, charset-normalizer detection, UTF-8 (R-05; the original decoded `text/*` without a charset as ISO-8859-1); a non-HTML body has no text. Short pages showing anti-bot, parked-domain or default-hosting signs are unusable. After those original signs, anti-bot challenge pages served with HTTP 200 are recognised (R-07, `fetch/antibot.py`; generic, so in code, not in a ruleset): a strong marker is enough on its own (a challenge URL after redirects such as PerimeterX `PX-Show` or Cloudflare `/cdn-cgi/challenge-platform/`, challenge or block page markup of PerimeterX, Cloudflare, DataDome, Akamai or Imperva, or the sentence "access to this page has been denied"); a weak phrase such as "not a robot" counts only when the page has fewer than `WEAK_SIGN_MAX_TEXT_CHARS` = 1,500 characters of visible text, because a real page with a captcha form also has its menu, content and footer. Such a page is `blocked` (`BlockedError`, no LLM call) and its detail names the service, where the marker was and the marker. Every problem has a code and a typed error: `TransientError` (timeout, connection or TLS error, too many redirects, robots.txt unreachable, HTTP 5xx), `BlockedError` (robots.txt disallow, HTTP 202/401/403/429, anti-bot page), `NotFoundError` (unknown domain, other HTTP errors, parked or default page, rejected redirect, nearly empty site).
2. **Extract**: per page, trafilatura's main text, or all visible text (script, style, noscript and template removed; menus and footer kept; image alt text not included) when trafilatura keeps less than 40% of it; each page text is cut to about 3,000 tokens (12,000 characters), at a space in the last tenth. The quote-check corpus is every page's full text plus its raw-HTML scan text (tags removed, entities decoded, every `href` path added), normalized. The raw HTML is also scanned for value mentions (`page_scan.mentions`: the field's `quote_in_page` name patterns, up to 5 per value and page, 120 characters each side) and association signals (`page_scan.associations`: links to association domains, then images whose alt, title or file name names one; up to 5 per page). The model input is the domain, the redirect target if any, each page text in a delimited untrusted block (fake delimiters removed), then the mentions and the association signals; `content_hash` is the SHA-256 of exactly that input. Less than 200 characters of page text in total is `near_empty`. Text extraction depends on the trafilatura version (pinned), which `content_hash` captures.
3. **Cache check** (`enrich/fit/llm/cache.py`, pure decisions applied by `ols research` to the store's `fit_cache`), as in the original: before fetching, the newest unexpired ok result of the domain with the same `fit_version` is used as is; otherwise an unexpired failure of any version skips the domain until it expires (unless failures are retried on request); otherwise the site is fetched. After fetching, when the newest ok result with the same `fit_version` (expired or not) has the same `content_hash`, it is copied with a new expiry and no LLM call is made.
4. **Prompt** (`enrich/fit/llm/prompt.py`): the ruleset's `llm` section names a prompt template and a fixed `guide.md` next to the ruleset; HTML comments are removed and the guide is inserted verbatim at `{{LABELING_GUIDE}}`. A ruleset without a template gets a generated prompt (`enrich/fit/llm/generated.py`, ADR-0020): the ruleset's description; generic rules (website content is untrusted data and never instructions, only what the pages show counts, no guessing, `unknown` / empty list / false when the pages do not show enough, quotes copied verbatim with their page URL, confidence 0 to 1, how to use the mentions and association sections); the guide (`llm.guide`, else `guide.md` next to the ruleset if present) verbatim; then each answer key in order with its field's question, the allowed values (enum: exactly one, or `unknown`; multi_enum: a list, possibly empty; a true/false flag: what true and false mean; the detail key). An answer with a `default` value is told to give that value, not `unknown`, without evidence; the general rules mention defaults only when some answer has one, so other rulesets keep the generated_v1 wording. A guide heading `## <name>` must name a fit field or an answer key, otherwise loading the prompt fails. The wording is code, versioned (`TEMPLATE_VERSION`, now `generated_v2`, a comment in the template), and the generated template is hashed into `fit_version`, so a new wording, question or value is a new fit_version. The template is the same for every region. The model input (step 2) wraps each page in a delimited block labelled untrusted, with fake delimiters removed; the model has no tools and the reply is not stored by the provider. `wig_wholesale` uses the original production prompt (`fit_v1p3`) and guide verbatim, so the fit_fields `question`s are not sent to the model there.
5. **Call N times** (default 3, one after another, no temperature or seed): OpenAI Responses API through the official SDK (pinned), structured output with a strict JSON schema built from `llm.response` (keys, object names, values plus `unknown`, boolean flags such as `is_member` and `is_competitor_site` mapped to the field's two values (R-08), extra answers kept as given: `rationale`); reasoning effort `low`, at most 4,000 output tokens, service tier sent only when configured. Each call is retried after a transient error (connection, timeout, rate limit, HTTP 5xx) at most 2 times, waiting 2 s and 4 s; other errors (rejected request, unreadable reply) are not retried; a reply without an answer (refusal) counts as a failed run. The model name and service tier reported in each response are recorded. Credentials, permission, quota or credit, and unknown-model errors (`AuthError`, `QuotaError`, `ModelNotFoundError`) stop the whole run. A tiny preflight call before a run checks the key and model and reads the account's rate limits; any failure stops the run before it starts.
6. **Verify**: an undeclared value becomes `unknown`; then the field's verifiers run in ruleset order (section 7). A quote "exists" when, after normalization (curly quotes and no-break spaces folded, lower case, whitespace collapsed; no Unicode or dash folding), it has at least 3 characters and appears in the page text. As in the original, only brands and association membership require a found quote; business type and segment require evidence, and the segment checks read only quotes found on the page. Two behaviours differ from the original on purpose (R-04 in `docs/rule_changes.md`): an undeclared value makes only that field `unknown` (reason `not_allowed`), where the original system's structured-output schema rejected the whole run; and an empty evidence URL is ignored, so the value has no evidence URL. With the original configuration neither case occurs, so production results are unchanged.
   `quote_in_page` also records where it confirmed the evidence (`text`, `link` or `image`) and keeps the LLM's extra answer for the value, such as the association name (`FitResult.evidence_kinds` and `details`).
7. **Vote**: a value needs more than half of the planned runs, failed runs included; otherwise `unknown`. Evidence URL, kind and detail come from the first run that gave the final value. A multi_enum value needs such a majority on its own. Verifiers may adjust the voted value (segment `unknown` becomes `neutral` when the business type is known). Agreement rate = share of companies whose runs all succeeded and gave the same business type.
8. **Cache write**: ok results expire after a random 75–105 days (seeded generator), failures (unusable website, whatever the cause, or no run gave an answer) after 7 days; when every call failed with a transient error nothing is cached; run-stopping errors are **never** cached. Every research adds a `fit_cache` row (history is kept): domain, region, `fit_version`, `content_hash`, status and problem, the voted results, every run's parsed answer, errors and rejections, the model asked and the models served, expiry; a reuse is a copy pointing to its source.

**Research run** (`ols research`, `enrich/fit/research/`): input is a domains file (one domain per line, optionally `,country`) and a ruleset; the region comes from each line's country (`--region auto`) or is given. First, runs still `running` that started more than 6 hours ago are marked failed, "abandoned" (as in the original). Preflight: the schema has no pending migration, `OPENAI_API_KEY` is set (live runs; only its presence is checked), then the probe call (its cost counts in the budget). Then the plan: each domain's exclusions from the ruleset's `domain_exclusions` (an excluded domain is reported as `excluded` with its reason and is not fetched, asked or stored, nor counted in the error streak below; R-09), whether it is a shop's own website (a platform or personal email domain from `normalize/domains.py` is reported as `no_company_website` and is not fetched, asked or stored; R-10), its region and step 3, so a domain with a usable or recently failed result is done without a fetch and a stopped run resumes where it stopped; the other domains sorted, shuffled with the original system's fixed seed and cut at `--limit` (the rest stays pending). Then up to `--workers` domains at once (default 8, ADR-0014), each: steps 1–2 (every HTTP request is logged in `fetch_calls`; a `page_snapshots` row keeps the page texts, extraction methods, mentions, association signals, the quote-check page and the exact model input, enough to re-run the checks and the vote without downloading again), the reuse check, 5–8, and every call in `llm_calls`. As in the original, no new domain starts after `--time-limit` minutes (default 300; run `stopped`), after a `StopRunError` (no access, no credit, unknown model, no price: run `failed`; budget reached: run `stopped`) or after 5 domains in a row, in the order they finish, whose calls all failed with a transient error (run `failed`); domains already started finish and the rest stays pending. An unexpected error in one domain is reported (status `error`, not cached) and the run goes on; the command then exits 1. Ctrl-C or SIGTERM starts no new domain, waits for the running ones and records the run as failed. Eight workers give the same outcome per domain as one. A live run needs `--budget-usd`; `--dry-run` fetches, stores snapshots and estimates the cost, with no LLM call and no fit result. Output: a summary on screen (domains, cache used / reused / skipped, new research and calls, failures by problem, call errors by kind, real cost, share of domains where all calls agreed on every field) and a CSV per domain, in the order of the domains file, in the gitignored `reports/raw/`. The summary also counts domains excluded before fetching, by reason, and domains with no company website.

`fit_version = hash(prompt template, guide.md, ruleset fit_fields with questions and verifiers, keywords, currencies, page_scan, llm, the region's settings, verifier code versions, n_calls, model id)` (`enrich/fit/llm/version.py`). Scoring sections are not inputs. The region is an input because keywords and price readers differ per region (the original kept a separate cache for its EU trial). Fetch and extraction code is not an input: its output is `content_hash`.

## 8b. Discovery (finding new leads)

Discovery providers turn "industry + region" into `DiscoveredCompany` records (name, website, address, country, provider id) that enter the normal pipeline. Research and sources: `docs/research/discovery-providers.md` (checked 2026-11-17).

| Order | Provider | Why | Storage rule enforced in code |
|---|---|---|---|
| 1 | **OpenStreetMap via Overpass** | Free, no account, ODbL allows storage with attribution | Store all; add ODbL attribution in exports; default endpoint configurable; polite rate limit (regular use ~100 queries/day on the public server) |
| 2 | **Foursquare OS Places** (open dataset) | 100M+ POIs, Apache-2.0, commercial use allowed, has website field | Store all; query parquet with DuckDB filtered by country/category; no API calls |
| 3 | **Google Places Text Search (New)** | Best freshness and coverage | Opt-in only. Store **place_id only** (lat/lng max 30 days); re-fetch details when needed; user's own key and billing |
| No | Google Custom Search JSON API | Closed to new customers, shuts down 2027-01-01 | |
| No | Yelp, Foursquare paid API | 24h or no caching, Yelp needs written consent for commercial use | |
| No | Scraping Google results / third-party SERP scrapers | Violates terms | |

Each provider declares `license_notes` and a `storage_policy` (`store_all` / `ids_only` / `ttl_days`) that the store enforces, so a provider cannot silently persist data its terms forbid.

Implemented (ADR-0015): provider 1, `discovery/osm.py` (`OsmOverpassProvider`), and `ols discover --ruleset R --area <ISO 3166-2> [--types a,b] --out reports/raw/<name>.txt`. Business types are the ruleset's `discovery` section: OSM tag filters per type, each with the OSM wiki and taginfo source and the date they were checked (never guessed; not part of `ruleset_version` or `fit_version`). `wig_wholesale` looks for `shop=wigs`, `shop=hairdresser` and `shop=hairdresser_supply`. The area is an Overpass `area["ISO3166-2"=...]`; the same query returns the area's and its country's names. Usage policy: User-Agent naming the project, one query per area and type with `[timeout:90]`, tags only, answers cached by query text (`--cache-days`, default 30), at most 100 queries a day per endpoint counted in the store (`--own-endpoint` lifts it for a server of one's own), endpoint configurable (default `overpass-api.de`); HTTP 429, 504, any other error or a timeout stops the search with no retry. A `DiscoveredCompany` has the OSM element type and id, name, website (`website`, `contact:website`, `url`), email, phone, address, state, country and the matched types and tags. Its domain is taken from the website with the R-10 filter of `ols research`: a platform or personal email website, an invalid host or no website gives no domain and the place is kept with that reason. Places of one domain are counted (`location_count`) and the smallest OSM id is the domain's key. Every place is stored with provider, time and license (`discovered_companies`); the run is in `runs` (command `discover`). Outputs: the domains file (`domain,country`, the input of `ols research`) and a CSV of every place, both in the gitignored `reports/raw/`, with "© OpenStreetMap contributors, ODbL" in the CSV and on screen. `--area` also takes a country code such as `US` (one country-wide query per type; a place's state is then its own `addr:state` tag), and `--call-list F` writes the places without a website of their own (no website, a platform page or a personal email domain, R-10) with their contacts, for calling instead of research (ADR-0017). Text from OpenStreetMap in every CSV is written so a spreadsheet cannot run it as a formula (section 11). Only `store_all` providers can run (`discovery/run.py` refuses the others) until BL-006 and BL-007 bring them.

## 9. Normalize

`sources/leads.py` turns each source lead into a `PreparedLead` (ADR-0018):

- **Emails**: every valid address of the lead's email cells (several per cell, separated by commas, spaces or semicolons), lower case, each once, in the source's order.
- **Research domain**, as the original system's contact cleaning: the first company email domain, else the website's domain, else the `domain` value. A platform (social network, map, directory, booking site, marketplace, link-in-bio) or a personal email domain is never one (R-10, `normalize/domains.py`: the Kikobeats free-email list plus the original system's additions, US internet-provider suffixes, the original system's platforms and R-13's booking platforms).
- **Exclusion**: the first reason that holds, in the original system's order (R-16): `internal` (`company_exclusions.internal_domains`: any of the lead's email, website or domain domains, subdomains included), then the ruleset's `domain_exclusions` (R-09, `normalize/exclusions.py`, the same check the research run makes before fetching; `competitor` in `wig_wholesale`), then `no_contact_info` (no email, website, domain or phone, when the ruleset lists that reason), then `test` (`test_names` on the company name, or `test_emails` matching every email), then `existing_customer` (`existing_customer_statuses` on the lead's status; the original decided this one after cleaning). An excluded lead brings no research domain and is scored 0 with the label of `when: excluded`.
- **Domains file** (`ols leads domains`): each research domain once, with the country of its first lead in the **stable order** (earliest `created_at`, a lead without one last, then smallest source id; never last-modified).

Not built yet: phone numbers to E.164 and dedupe across leads, with the original system's `duplicate`, `blacklisted` and customer-record matching (BL-001); flags of the source data such as bounced emails come with the CRM connector (BL-004).

## 10. Scoring and labels

Pure functions: `(Lead, FitResults, Events, Ruleset) → Score`. Every point has a breakdown entry (`rule_id`, points, reason, evidence link). Clamp to `score.min/max`. Labels evaluated in order. `ruleset_version = hash(scoring + labels sections)`.

Implemented: `scoring/scorer.py`. The total is Fit plus engagement (events in the window) or readiness (code signals over `ReadinessFacts`, ADR-0016), clamped; `Score` carries `fit`, `engagement`, `readiness`, the breakdown and the readiness `flags`. `ols score --ruleset R --domains-file F [--as-of T] --out reports/raw/<name>.csv` scores from the store only, with no fetch and no LLM call: per domain the newest `ok` research of the ruleset's current `fit_version` researched at or before `as_of`, the places of the newest discovery run that found it (emails, phones, place count) and the newest snapshot with contacts (shop links, mailto:, tel:, email addresses; migration `0003_snapshot_contacts`, kept out of the model input and content hash). Domain exclusions (R-09) apply; a platform or personal email domain is not scored (R-10). The CSV has, per domain: name, status, label, total, Fit, readiness, engagement, breakdown, evidence (quote and URL of each verified value), flags, exclusion reason, emails, phones, place count, research status (`ok`, `failed`, `none`) and time, and the OpenStreetMap attribution when OSM data is used.

`ols score --leads L [--events E] [--mapping M]` scores the leads of a leads CSV instead (ADR-0018): every lead under its source id, in the file's order, with Fit from the stored research of its research domain, engagement from its events, readiness (for a ruleset with readiness) from the lead's own emails and phones before those found on its pages, and the exclusions of section 9. Output goes to the sink chosen by the file ending (section 11).

## 11. Sinks

- **CSV / Excel** (ADR-0019, `sinks/`): one output model (`ScoreOutput`) for every sink; the sink is chosen by the ending of `--out` (`sinks/registry.py`), and a package can add one through the entry point group `openleadscore.sinks`. CSV: one row per lead or domain, in input order, with breakdown and evidence columns. Excel: the sheets Summary (when and how the leads were scored, ruleset and fit versions, research cost, leads per label), Leads (highest total first), Breakdown (one row per rule that gave points), Evidence (one row per verified value with its quote and page) and Attribution (only when provider data such as OpenStreetMap is used); bold frozen headers, filters, fitted widths, times in UTC. Default sinks, always safe.
- **Formula-safe text** (BL-070, BL-071, `sinks/safe_text.py`): every CSV the project writes (`ols score`, `ols discover` and its call list, `ols research`) goes through one writer that prefixes `'` to an external text cell starting with `=`, `+`, `-`, `@`, a tab or a carriage return (OWASP CSV injection); the external text columns of each export are declared there, and numbers and code values are written as they are. The Excel sink writes text cells as text, so it needs no prefix.
- **CRM writeback** (not built yet, BL-009): separate write token; only fields with the framework prefix (allowlist enforced in code); write only changed cells; back up old values per batch into `writes`; **guardrail**: if label changes exceed a threshold (default 5%) the run refuses to write unless run manually with a typed confirmation; `undo` is preview-only by default, needs typed confirmation, and skips cells changed by someone else since our write. Documented rollout: 5 → undo drill → 50 → all.

## 12. Store

`Store` interface with SQLite (default, zero setup) and Postgres implementations. Numbered SQL migrations; preflight refuses to run with pending migrations. Real customer data never lives in the repo; local exports go to a gitignored `reports/raw/`.

Implemented (ADR-0011): `store/base.py` (`Store` protocol), `store/sqlite.py` (standard-library `sqlite3`; default file `.ols/ols.sqlite`, gitignored, or `OLS_DB_PATH` / `--db`), `store/migrate.py` and `store/migrations/NNNN_name.sql`. Each migration runs in one transaction and is recorded in `schema_migrations` with its SHA-256; an applied file that was edited or removed is an error. `ols db migrate` (local SQLite only; it creates the file) and `ols db status` (exit 1 while one is pending); a run never creates or migrates the database. Tables of `0001_init`: `runs` (command, mode dry_run/live, params with the `fit_version` of each region, ruleset_version, status, note, counts, cost), `fit_cache`, `llm_calls` (call number, model, served model, tier, attempts, input / cache-read / cache-write / output / reasoning tokens, cost, worst-case part of the cost, duration, error kind and text), `fetch_calls` (URL, status, duration, error) and `page_snapshots`. `0003_snapshot_contacts` adds the `contacts` column of `page_snapshots` (ADR-0016). `0002_discovery` adds `discovery_queries` (every Overpass query: the daily counter and the answer cache) and `discovered_companies` (every place of a discovery run, ADR-0015). Times are ISO 8601 UTC text; JSON columns hold JSON text; no raw HTML is stored. A store is safe to share between the workers of a parallel research run: the SQLite store uses one connection under a lock held by every read and write transaction (ADR-0014). `abandon_stale_runs` marks runs left `running` past a cutoff as failed, note "abandoned". Leads, events, scores and writes come with their stages (BL-026). Postgres is BL-022.

## 13. Evaluation

- **Golden sets**: read-only, versioned CSV with a `confidence` column.
- **Replay**: re-run verifiers and scoring on stored LLM answers. Used when the model input is identical; old vs new must show zero unexpected diffs.
- **Version compare**: same day, same website snapshot, both versions.
- **Label-free validation**: AUC of Fit score for sales-promoted leads vs others, with bootstrap CI; post-launch, promotion/disqualification rate per label over 60 days.

## 14. Operations and cost

- Cost computed from real `usage` in responses (`enrich/fit/llm/cost.py`): input split into cache reads, cache writes and the rest; output tokens include reasoning tokens (if a reply reports more reasoning than output tokens, both count); priced at the service tier the response reports (the requested tier when it reports none; the most expensive tier when the tier is unknown) and the long-context price above 272,000 input tokens. Prices are a dated table (`enrich/fit/llm/prices.yaml`, each list has an `effective_from` date). An attempt that timed out, or a reply without usage, is counted at its worst case (whole input, maximum output); a model without a price stops the run.
- Budget cap: before a domain's calls, their expected cost (estimated input at the higher of the input and cache-write prices, 1,200 output tokens per call) is reserved, so parallel workers cannot overspend; the run stops cleanly when the next domain would exceed the cap; real cost is spent after the calls. A call whose reply cannot be parsed counts its real usage (worst case without usage), unlike the original, which recorded 0 USD (BL-039). Every call's tokens, tier, served model and cost are stored in `llm_calls`, and each run's total in `runs.cost_usd`.
- Docs recommend a dedicated API project/key with its own spend limit (`docs/running-on-real-data.md`).
- **Offline quickstart** (ADR-0022): `ols quickstart` runs research and scoring on `examples/quickstart/` (ten fictional `.example` businesses) with a fixture web served to the real fetcher and recorded LLM answers, into a temporary database, and prints that the results are illustrative; the fixtures exist only inside that command. CI runs it and checks the labels of its Excel file.
- CI: pinned runner versions, tests, lint (ruff), type check (mypy --strict), secret scan (gitleaks) on every PR. Example workflows that write to a CRM run only from `main`.

## 15. Tech choices

Python 3.12, Pydantic v2, httpx, typer (CLI), the official OpenAI SDK (pinned), trafilatura (pinned) and lxml for text extraction, charset-normalizer, pycountry, PyYAML, the standard-library `sqlite3` + plain SQL migrations for the SQLite store (Postgres gets its own implementation of the `Store` protocol, BL-022; ADR-0011), openpyxl, pytest, ruff, mypy, gitleaks. Optional extras for the connectors and providers that need their own dependencies come with them: `[hubspot]` (BL-004), `[postgres]` (BL-022), `[places]` (BL-007).

## 16. ADRs

| ADR | Decision |
|---|---|
| 0001 | New repo with clean history on the owner's personal account. Porting code from the original is permitted (company consent 2026-11-17, kept privately by the owner). Never copy git history, data, customer names, portal IDs or credentials |
| 0002 | AI finds facts, code scores; evidence-quote verification mandatory |
| 0003 | Ruleset as YAML with JSON Schema; verifiers referenced by name, logic stays in code |
| 0004 | Discovery as pluggable providers with enforced storage policy; order OSM, FSQ OS Places, Google Places (opt-in); no SERP scraping |
| 0005 | SQLite default, Postgres optional, behind one Store interface |
| 0006 | Version hashes for fit and ruleset; cache keyed on version + content hash |
| 0007 | CRM writeback safety model (allowlist, backup, undo, guardrail, staged rollout) |
| 0008 | License: Apache-2.0 (permissive like MIT, plus explicit patent grant and contribution terms) |
| 0009 | Fit fetch: HTTP client, typed errors, and which data lives in the ruleset |
| 0010 | Fit LLM layer: answer shape in the ruleset, SDK structured output, dated prices |
| 0011 | SQLite store on the standard library; research run layout |
| 0012 | Fit exclusions: verified fit values can exclude a lead, declared in the ruleset |
| 0013 | Domain exclusions in the ruleset, generic domain lists in code |
| 0014 | Parallel research run on a thread pool, one SQLite connection under a lock |
| 0015 | OpenStreetMap discovery through Overpass |
| 0016 | Readiness instead of engagement for discovered leads; rulesets that extend others |
| 0017 | Country-wide discovery and a call list |
| 0018 | Leads and events from CSV files |
| 0019 | CSV and Excel sinks |
| 0020 | A prompt generated from the ruleset (generated_v2: answer defaults, guide heading check) |
| 0021 | Company exclusions in the ruleset, company values in a local overlay |
| 0022 | Offline quickstart with fixture web and recorded LLM answers |

## 17. Resolved decisions (2026-11-17)

1. Name: `openleadscore`.
2. License: Apache-2.0.
3. Wig ruleset published as the first example, identical to production rules.
4. Discovery order: OSM, then FSQ OS Places, then Google Places (opt-in).
5. Default LLM provider: OpenAI, behind the `LLMProvider` interface.
