# ADR-0018: Leads and events from CSV files

- Status: Accepted
- Date: 2026-11-27

## Context

A new user needs to score leads they already have, from a CRM export or a spreadsheet, without a
CRM connector (BL-003). Their column names are their own. Fit is researched per domain (the
domains file of `ols research`), while engagement belongs to each lead.

## Decision

- **Source contracts.** `sources/base.py` holds `SourceConnector` and `EventSource`
  (ARCHITECTURE section 6). `iter_events` takes only the lead ids: the scorer applies the
  engagement window (R-02), so a source need not filter by date. `CsvLeadSource` and
  `CsvEventSource` (`sources/csv_source.py`) implement them.
- **Columns.** Leads: `source_id`, `company`, `country` and at least one of `website` and
  `domain` are required; `email`, `phone`, `status` and `created_at` are optional. Events:
  `source_id`, `type`, `occurred_at` (empty = undated). An optional YAML mapping file
  (`--mapping`, sections `leads:` and `events:`) names the user's columns; an optional column the
  mapping names explicitly must exist. Dates are ISO 8601; a time without an offset is UTC.
  Files are UTF-8 (a byte order mark is accepted), parsed strictly. An event type that is not a
  key of the ruleset's `engagement.points` is an error. Every row problem is reported with the
  file line where its record starts, all at once (up to 20).
- **Input formats.** CSV only. Reading `.xlsx` needs `openpyxl`, which is not a dependency yet;
  it is BL-068.
- **Normalize.** `sources/leads.py` picks the research domain as the original system's contact cleaning
  did: the first company email domain, else the website's domain, else the `domain` value; a
  platform or personal email domain is never one (R-10). `domain_exclusions` (R-09) are checked
  against all the lead's domains (emails, website, domain), as the original checked competitors.
  A lead with no email, website, domain or phone is `no_contact_info` when the ruleset lists that
  reason. The original system's other reasons (`internal`, `test`, `existing_customer`, ...) need
  company data that rulesets do not hold yet (BL-069).
- **Research input: a domains file, not `ols research --leads-csv`.** `ols leads domains` writes
  each research domain once, with the country of its first lead in the stable order of
  ARCHITECTURE section 9 (earliest `created_at`, a lead without one last, then smallest source
  id); excluded leads bring no domain. The research run, its plan, budget and resume logic stay
  unchanged and keep a single input format, and the user can read and edit the file before a
  paid run.
- **Scoring.** `ols score --leads F [--events E] [--mapping M]` (instead of `--domains-file`)
  scores every lead under its source id, in the file's order: Fit from the stored research of its
  research domain (none when it has none), Engagement from its events, and Readiness (for a
  ruleset with readiness) from the lead's own emails and phones (source `source`) before the
  contacts found on its pages. The CSV gains a first column `source_id`; the domain-file output is
  unchanged. Events of source ids not in the leads file are ignored and counted on screen.

## Consequences

- A CRM export can be scored with no renaming, and fully (Fit + Engagement) for `wig_wholesale`.
- Leads that share a domain share one research and its cost.
- The scorer and `wig_wholesale` are unchanged; scoring a domains file gives the same rows.
