# ADR-0016: Readiness instead of engagement for discovered leads; rulesets that extend others

- Status: Accepted
- Date: 2026-11-24

## Context

Leads found through discovery (ADR-0015) have no engagement events: no form, no page view, no
email click. Under `wig_wholesale` their engagement is always 0, so the score cannot tell a
reachable shop with an online store and several locations from a closed one. The production
profile `wig_wholesale` must not change: its `ruleset_version` and `fit_version` stay the same,
and research done for it must be reusable, because research is the costly part.

## Decision

- **Readiness.** A ruleset may declare a `readiness` section instead of `engagement`, never both
  and never neither (validated). It lists signals: `id`, `type`, `params`, `points` and an
  optional exclusive `group` (of the signals of one group that hold, only the one with the most
  points counts; the first listed on a tie). `max_points` caps the readiness points (the items are
  cut from the end, so the breakdown still adds up). `flags` name a flag set when none of the
  listed signals holds; a flag is reported with the score and never excludes a lead.
- **Signals are code.** Each `type` is a pure function in the registry
  `readiness/signals.py` (like verifiers): no LLM, no I/O. They read `ReadinessFacts`, which come
  with the lead: `has_online_store` (the home page links to a page of kind "shop", as the
  related-page picker classifies links), `has_email` (OpenStreetMap `email`/`contact:email`, or a
  mailto: link or email address on a downloaded page; free email providers count, because this is
  a contact, not a website), `has_phone` (OpenStreetMap `phone`/`contact:phone`, or a tel: link),
  `location_count_gte` (`min` discovered places with the domain).
- **Page facts are stored, apart from the model input.** The fit fetch now also records the home
  page's shop links and the pages' emails and phones (`SiteResult.contacts`, snapshot column
  `contacts`, migration `0003_snapshot_contacts`). They are computed from the same downloaded
  pages but never enter the texts, the model input or the content hash, so research results and
  cache keys do not change.
- **Score.** `Score` gains `readiness` and `flags`; the total is Fit plus engagement or readiness,
  clamped as before. `readiness` is part of `ruleset_version` only when present, so rulesets
  without it keep their version.
- **`extends`.** A ruleset file may name another one (`extends: <path relative to the file>`).
  Each top-level section it gives replaces the inherited section as a whole; `null` removes it.
  Chains are allowed; a cycle or a missing file is an error. Sections are replaced, not merged,
  so what a child changes is visible at a glance. Prompt files are read from the directory of the
  file in the chain that declares `llm` (`ruleset_dir`), so a child that keeps the fit sections
  has exactly the parent's `fit_version` and shares its research cache (tested).
- **Profile `wig_wholesale_discovery`** (R-11): extends `wig_wholesale`, removes `engagement`,
  adds readiness (online store +8; email +6, else phone +3; 2 or more places +6; at most 20) with
  the flag `needs_contact`, and leaves `no_contact_info` out of its exclusions. The weights are an
  untested hypothesis, to be checked against sales results (BACKLOG).
- **`ols score`** scores the domains of a file from the store only (no fetch, no LLM call): the
  newest `ok` research of the current `fit_version` at or before `--as-of`, the newest discovery
  run's places and the newest snapshot with contacts. It writes a CSV per domain (label, total,
  Fit, readiness, engagement, breakdown, evidence quotes and URLs, flags, contacts, place count,
  research status) to `reports/raw/`, with the OpenStreetMap attribution when OSM data is used.

## Consequences

- Discovered leads are ranked by fit and by signs they can be reached and buy, without changing
  production scoring.
- A new profile for the same industry is a few lines and reuses all research.
- Readiness weights must be validated against outcomes before they are trusted.
- Snapshots taken before migration 0003 have no contacts: their readiness comes from discovery
  data only until the domain is fetched again.
- Accepted by the owner (2026-11-24): existing snapshots without contacts are not fetched again
  to fill them; they get contacts when a later research run fetches the domain.
