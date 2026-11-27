# ADR-0021: Company exclusions in the ruleset, company values in a local overlay

- Status: Accepted
- Date: 2026-11-27

## Context

The original excluded a contact as `internal` (an email domain of the company itself), `test`
(every email domain a test domain) and `existing_customer` (found by its dedupe step), with the
domain lists in its configuration. ADR-0018 ported only the domain exclusions and
`no_contact_info`, because rulesets held no company data (BL-069). Company data (own domains,
test accounts, CRM statuses) differs per user and must not be committed with an example
ruleset; the owner approved: the logic in the ruleset schema, the values in the user's own file.

## Decision

- A `company_exclusions` section with four lists: `internal_domains` (reason `internal`: an
  email, website or domain of the lead on one of them or a subdomain), `test_names` (reason
  `test`: the company name matches a pattern), `test_emails` (reason `test`: every email of the
  lead matches a pattern) and `existing_customer_statuses` (reason `existing_customer`: the lead's
  status, ignoring case and surrounding spaces). A list with values needs its reason in
  `exclusions`; an empty list does nothing.
- Patterns are plain text with `*` as the only wildcard, matched ignoring case with
  `fnmatch.fnmatchcase` (linear time; the schema refuses `?` and `[...]`). No regular
  expressions: a pattern comes from a user file, and a regular expression could be slow on hostile
  input or hard to read.
- Order (`sources/leads.py`): internal, domain exclusions (competitor), no_contact_info, test, as
  in the original system's cleaning; then existing_customer, which the original decided after cleaning.
  The first reason that holds wins; an excluded lead brings no research domain.
- Values: example rulesets keep the lists empty. The user puts the values in an overlay that
  `extends` a ruleset and replaces only `company_exclusions`; `rulesets/local/` is gitignored for
  it, and `rulesets/local.example/my_company.yaml` (fictional `*.example` values) shows how.
- Versions: `company_exclusions` is part of `ruleset_version` only when a list has values, so a
  ruleset without the section, or with empty lists, keeps its version (`wig_wholesale` and
  `wig_wholesale_discovery` are unchanged). It is not part of `fit_version`: company data changes
  which leads are scored, not what research finds.

## Consequences

- Differences from the original are recorded as R-16 (`docs/rule_changes.md`): `internal`
  also checks the website and the `domain` value; `test` also matches company names, and emails
  by pattern instead of by domain; `existing_customer` comes from the lead's own status, not from a
  match against customer records (dedupe is BL-001).
- A user's overlay has its own `ruleset_version`; its fit results are shared with the base
  ruleset (same `fit_version`).
