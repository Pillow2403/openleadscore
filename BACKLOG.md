# Backlog

Open work after v0.1.0. Every temporary shortcut or deferred item in the repository must have an
entry here. Finished items are removed; their codes are still referenced in ADRs and
`docs/rule_changes.md`, so new items take the next free code.

Priority: P0 (blocking) to P3 (later). Status: Todo, In progress, Blocked, Deferred (postponed; the
reason says what is needed to resume).

| Code | Priority | Status | Task | Reason |
|---|---|---|---|---|
| BL-001 | P1 | In progress | Finish porting the core with the same results as the system the rules come from. Left: phone numbers to E.164 and dedupe across leads (with the `duplicate` and `blacklisted` reasons), and engagement from CRM sources | Everything else is ported and proven by differential tests on fictional data (`docs/rule_changes.md`) |
| BL-004 | P1 | Todo | HubSpot connector (`[hubspot]` extra) | The first CRM source; read-only token (ADR-0007) |
| BL-006 | P2 | Deferred | Discovery: Foursquare OS Places | Discovery provider 2. The data needs an account (gated Hugging Face dataset, Places Portal or Snowflake) and has no wig, hair replacement or beauty supply category. To resume: decide between matching OSM places without a website to Foursquare places by distance and name, or filtering names; ship its LICENSE and NOTICE |
| BL-007 | P2 | Todo | Discovery: Google Places opt-in (`[places]` extra), store place_id only | Discovery provider 3; its storage terms allow the place_id only |
| BL-009 | P1 | Todo | CRM writeback (allowlist, backup, undo, guardrail) | Safety model in ADR-0007 |
| BL-010 | P2 | Todo | Eval toolkit (golden sets, replay, version compare, AUC with a confidence interval) | ARCHITECTURE section 13 |
| BL-013 | P3 | Todo | Second CRM adapter | Proves that the `SourceConnector` interface is not HubSpot-specific |
| BL-016 | P2 | Todo | Add the `py.typed` marker and the `Typing :: Typed` classifier once a public typed API exists | Not added yet, to avoid an empty placeholder file |
| BL-017 | P2 | Todo | Add a Markdown linter to pre-commit and CI, excluding or explicitly approving the frozen docs | `ARCHITECTURE.md` and `docs/research/` must not be rewritten by tools |
| BL-018 | P2 | Todo | Automated updates for pinned versions (GitHub Actions SHAs, gitleaks binary and checksum, uv) | Pins go stale; updates must stay reviewable |
| BL-019 | P2 | Todo | Example workflows in `workflows/` (dry run, weekly, migrate) | ARCHITECTURE section 4; CRM-writing workflows run only from `main` |
| BL-022 | P2 | Todo | Postgres `Store` implementation (`[postgres]` extra) passing the same contract tests as SQLite | ADR-0005; `OLS_DATABASE_URL` in `.env.example` is reserved for it |
| BL-025 | P2 | Todo | A fictional `golden.csv` for `rulesets/examples/wig_wholesale/` | Evaluation data for the example's generated prompt and guide (R-18), whose quality is not measured yet; needs BL-010 |
| BL-026 | P1 | In progress | Complete the data model: Lead, Run, WriteRecord; `run_id` and `fit_version` on Score; `source` and `source_event_id` on Event; `fit_version`, `content_hash`, `confidence` and timestamps on FitResult | Only the fields scoring needs exist so far |
| BL-027 | P1 | Todo | HubSpot connector maps form submissions to event types through configuration (form IDs belong to each account, never in the repository) and emits undated form submissions with `occurred_at = null` | `wig_wholesale` counts undated form submissions (`count_undated: true`) |
| BL-032 | P3 | Todo | The currency word "kr" alone is read as SEK, so a Norwegian or Danish price may be converted at the wrong rate | Kept for parity (SEK is the lowest of SEK, NOK and DKK, so no false luxury sign). Review when there are leads from Norway or Denmark |
| BL-035 | P3 | Todo | Keep the association signal text (link target, or image alt, title and file name) next to the evidence kind in fit results | Only the kind and the association name are kept so far |
| BL-042 | P2 | Todo | Refuse golden-set domains in `ols research` unless an evaluation flag is given | Keeps evaluation data out of prompt development; needs the golden set format (BL-010) |
| BL-045 | P2 | Todo | Sites built by JavaScript (`near_empty`): measure the rate on large runs; if high, evaluate fallbacks such as sitemap.xml page discovery before considering headless rendering | `ols research` prints the near_empty count and rate |
| BL-046 | P2 | Todo | Review domains blocked by weak anti-bot signs and by each unverified service; spot-check for false positives | R-07; the CSV `blocked_by` column and the fit cache `detail` name the service and the marker |
| BL-047 | P2 | Todo | Page selection can pick legal pages (terms of use, privacy, cookies). Exclude them | A rule change: needs an entry in `docs/rule_changes.md` and a fetch parity rerun |
| BL-051 | P3 | Todo | Places rating: skip the rating of a competitor's own website when the Places provider is added (BL-007) | The rating is disabled in `wig_wholesale`, so nothing changes today (R-08, R-09) |
| BL-052 | P2 | Todo | Research progress and forecast: a progress line every 25 domains, and an estimate of cost and time for the remaining domains from the run's average | The summary and the CSV are printed at the end only |
| BL-053 | P3 | Todo | Cached ok results are reused until they expire even if the domain now redirects to a competitor (at most 105 days) | R-09: the redirect check runs only when a domain is fetched; the cache check comes first |
| BL-054 | P1 | Todo | Validate the readiness weights of `wig_wholesale_discovery`: after discovered leads are contacted, measure the promotion rate by label over 60 days and adjust | R-11: the weights are an untested hypothesis |
| BL-055 | P2 | Todo | Discovery runs for more US states | The public Overpass server can answer 502 under load; `ols discover` does not retry, so a state is run again on another day |
| BL-056 | P2 | Todo | Evaluate Foursquare OS Places (BL-006) if OSM website coverage stays low | Many OSM places, wig shops among them, have no website and cannot be researched |
| BL-058 | P3 | Todo | A blocked home page is reported before its redirect target is checked (for example a barbershop redirecting to a booking platform that answers 403); only the reason label differs | The domain is not researched either way |
| BL-059 | P3 | Todo | Consider square.site (path-based), business.site and mysalononline.com as platforms once their URL forms are confirmed | Left out of R-13: square.site needs a path match; the other two URL forms are unconfirmed |
| BL-060 | P1 | Deferred | Use Foursquare OS Places (BL-006) to find websites for wig shops that have none in OSM | Wig shops are the best leads, but without a website they cannot be researched; deferred with BL-006 |
| BL-061 | P3 | Todo | Consider a separate signal for barbershops offering hair units or hair systems | Such a barbershop is a possible hair system customer, but scores like any barbershop |
| BL-062 | P3 | Todo | Store paths with a prefix or suffix (`/online-store`, `/shop-now`, `/stores`, `/products-1`, `/category/all-products`) do not count as an online store | On purpose in R-14: splitting segments at hyphens would also match `barber-shop`; revisit with evidence of how often such links are real stores |
| BL-063 | P3 | Todo | Readiness email: skip the addresses of booking platforms (for example `support@schedulista.com`) and handle 4 digits glued before an address (`2100info@…`) | 4 digits are kept on purpose, so that names such as `1900fades@` stay intact |
| BL-064 | P3 | Todo | Discovery: derive a US place's state from its ZIP code (`addr:postcode`) when `addr:state` is missing | Many OSM places have no `addr:state` |
| BL-068 | P2 | Todo | Read leads and events from `.xlsx` files too | ADR-0018 reads CSV only; `openpyxl` is already a dependency (Excel sink) |

## Milestone v0.2

The order of work for the next release; each item is an entry above.

| Order | Code | Priority | Item |
|---|---|---|---|
| 1 | BL-004 | P1 | HubSpot connector, with BL-027 |
| 2 | BL-009 | P1 | CRM writeback |
| 3 | BL-010 | P2 | Eval toolkit, then BL-025 and BL-042 |
| 4 | BL-006, BL-060, BL-007 | P1–P2 | More discovery providers |

## Layout not created yet

These packages from ARCHITECTURE section 4 are created when they get real code, not before:
`sources/hubspot/` (BL-004), a second CRM source (BL-013), more `discovery/` providers (BL-006,
BL-007), `sinks/crm_writeback/` (BL-009), `eval/` (BL-010), `workflows/` (BL-019).
