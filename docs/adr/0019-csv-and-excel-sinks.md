# ADR-0019: CSV and Excel sinks

- Status: Accepted
- Date: 2026-11-27

## Context

`ols score` wrote one CSV. Owners of a sales list want a workbook they can sort and filter, with
the reasons and evidence of each score readable without parsing joined cells (BL-008). More sinks
will follow (CRM writeback, BL-009), so the output must not be tied to one file format.

## Decision

- **One output model.** `sinks/model.py`: `LeadOutput` (one row: ids, label, total, Fit,
  Readiness, Engagement, breakdown items, evidence items, flags, exclusion, contacts, research
  state) and `ScoreOutput` (the rows in input order, whether they are leads or domains, scored at,
  as of, ruleset path, `ruleset_version`, `fit_version` per region, the LLM cost of the research
  results used, attribution lines). `score/report.py` builds it from the scored rows; sinks only
  read it.
- **Sink contract.** `Sink` (`sinks/base.py`): `name`, `suffixes`, `write(output, path)`. This
  narrows ARCHITECTURE section 6's `write(scores, ctx) -> SinkReport`: the context is part of
  `ScoreOutput`, and a file sink has nothing to report beyond the path it was given.
- **Choice by file ending.** `ols score --out x.csv | x.xlsx` (case-insensitive); another ending
  is refused with the list of endings. `sinks/registry.py` holds the built-in sinks and adds those
  of installed packages from the entry point group `openleadscore.sinks`; a plugin may not reuse
  a name or an ending.
- **CSV.** Unchanged columns and input order (`source_id` first for a leads file, ADR-0018),
  attribution lines first as `# <line>`.
- **Excel** (`openpyxl`, MIT, now a dependency): sheets Summary (as above, label counts, scoring
  cost 0 since scoring makes no LLM call), Leads (highest total first, input order among equals,
  unscored rows last), Breakdown (one row per rule), Evidence (field, value, quote, URL), and
  Attribution only when data of a provider that requires it (OpenStreetMap, ODbL) is used. Bold
  frozen header, auto filter, column widths fitted up to 60. Times in UTC without an offset
  (Excel has no time zones), labelled "(UTC)". Every text cell is written as text, so a quote that
  starts with "=" from a website never becomes a formula.
- **Cost.** `Store.fit_llm_cost(ids)` sums the linked LLM calls (BL-057) of the research results
  used.

## Consequences

- The scorer, rulesets and CSV output are unchanged; the CSV tests pass as before.
- A new sink is a class and an entry point, with no change to `ols score`.
- The CSV still writes website text as it is; a spreadsheet that opens it may read a leading "="
  as a formula (BL-070).
