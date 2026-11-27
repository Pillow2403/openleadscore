# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). Scoring rule changes are recorded in
[docs/rule_changes.md](docs/rule_changes.md).

## [0.1.0]

<!-- The date is set when v0.1.0 is tagged. -->

The first release: the framework, three example rulesets, an offline quickstart and guides. Research of
real websites with an LLM has been tested offline and on public leads.

### Added

- **Rulesets** (ADR-0003, ADR-0006): YAML validated by a JSON Schema
  (`rulesets/schema.json`, `ols ruleset validate|version|schema`); fit fields, verifiers chosen by
  name from a code registry, per-language keywords, regions, groups, fit rules, engagement or
  readiness (ADR-0016), exclusions before research (`domain_exclusions`, ADR-0013), after the
  vote (`fit_exclusions`, ADR-0012) and by company data (`company_exclusions` with a local
  overlay, ADR-0021), labels; `extends` for rulesets built on others; `ruleset_version` and
  `fit_version` hashes.
- **Example rulesets**: `wig_wholesale`, a port of an original production system's rules, with
  a generated prompt and a guide written for the public example (R-17, R-18);
  `wig_wholesale_discovery` for leads found through discovery; and
  `specialty_coffee_wholesale`, a fictional industry with a generated prompt (BL-065).
- **Fit research** (`ols research`, ADR-0009 to ADR-0011, ADR-0014): polite fetching (robots.txt,
  one request per second per host, honest User-Agent), page selection, text extraction, anti-bot
  and near-empty detection; an LLM provider interface with OpenAI structured output, three runs
  per domain, verifiers, quote checks and a vote; cost from real usage with a dated price table,
  a budget and a preflight call; a per-domain cache with content hashes; dry runs; parallel
  workers; resumable runs.
- **Generated prompts** (ADR-0020, `generated_v2`): a ruleset without a template gets a prompt
  built from its fields, answer shape and optional `guide.md`; answers may declare a `default`
  value; guide headings must name a field or an answer key.
- **Discovery** (`ols discover`, ADR-0015, ADR-0017): OpenStreetMap through Overpass, by
  subdivision or country, with its usage policy enforced, a domains file, a CSV of every place
  and a call list; ODbL attribution in every export.
- **Leads and events from CSV files** with a column mapping (`ols leads domains`,
  `ols score --leads --events --mapping`, ADR-0018).
- **Scoring** (`ols score`): pure scorer and labeler with a breakdown per rule, from the store
  only; CSV and Excel output, sinks chosen by file ending and extensible through the entry point
  group `openleadscore.sinks` (ADR-0019).
- **Store**: SQLite with numbered, checksummed migrations (`ols db migrate|status`, ADR-0011).
- **Offline quickstart** (`ols quickstart`, ADR-0022): the whole pipeline on ten fictional
  businesses, with no key and no network, checked in CI.
- **Packaging** (BL-067): the wheel carries the example rulesets, their JSON Schema, the overlay
  example and the quickstart data, so `ols quickstart` and `ols ruleset examples` work from an
  installed package; package metadata (URLs, classifiers, keywords; the empty extras are gone
  until a connector needs one); CI builds the sdist and wheel, runs `twine check` and runs the
  installed wheel outside the repository.
- **Releases** (`docs/RELEASING.md`): a tag `vX.Y.Z` builds and checks the package and publishes
  it to PyPI through trusted publishing, with no PyPI token; the tag must match the version.
- **Guides**: `docs/quickstart.md`, `docs/writing-a-ruleset.md`, `docs/writing-a-connector.md`,
  `docs/writing-a-discovery-provider.md`, `docs/running-on-real-data.md` (BL-020).

### Changed from the original system

Behaviour that differs on purpose from the system the `wig_wholesale` rules were ported from.
Each entry is in `docs/rule_changes.md`:

- R-02: engagement ignores events dated after `as_of`.
- R-04: an undeclared answer value makes only that field `unknown`; an empty evidence URL is
  ignored.
- R-05: page charset detection (byte order mark, header, meta, detection, UTF-8) instead of
  ISO-8859-1 for `text/*` without a charset.
- R-07: anti-bot challenge pages served with HTTP 200 are recognised and blocked.
- R-10: domains that are platforms or personal email providers are never researched.
- R-12: a hung DNS lookup no longer makes the lookups of other hosts fail.
- R-13: six booking platforms join the platform list.
- R-16: `internal` also checks websites; `test` matches name and email patterns;
  `existing_customer` comes from the lead's status.
- R-17, R-18: the public `wig_wholesale` example does not use the original prompt and guide: its
  prompt is generated and its guide written from the public ruleset. Parity with the original
  prompt is kept with a private local overlay.
- New profiles, not part of the original system: R-11 and R-14 (readiness for discovered leads, with
  weights that are a hypothesis to validate, BL-054), R-15 (Warm from 35 for discovered leads).
- Ported as is, with parity proven by differential tests: R-01 (rules), R-03 (verifiers and
  keywords), R-06 (answer schema; the original prompt only in a private overlay since R-18),
  R-08 (competitor website exclusion), R-09 (competitor domains and redirect checks).

### Security

- The CSV output of `ols score` no longer lets a spreadsheet run text from outside as a formula:
  a cell of `source_id`, `domain`, `name`, `breakdown`, `evidence`, `emails` or `phones` that
  starts with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading `'` (BL-070). A phone
  number such as `+1 401 555 0100` is therefore written as `'+1 401 555 0100`.
- The same protection for every other CSV the project writes, through one shared writer
  (`SafeCsvWriter`, BL-071): the `ols discover` places CSV and call list (name, website, email,
  phone, address, state, country, domain and matched tags from OpenStreetMap) and the
  `ols research` CSV (domain and each fit value).
