# ADR-0009: Fit fetch: HTTP client, typed errors, and which data lives in the ruleset

- Status: Accepted
- Date: 2026-11-18

## Context

The fit stage downloads company websites (ARCHITECTURE section 8). The original system did this with
`requests`, a per-process region setting and constants in its config module. The port must keep its
behaviour 1:1 (BL-029, BL-030), be testable without a network, let the core decide between stop,
retry and skip, and keep industry knowledge out of code (section 2, principle 3).

## Decision

- **httpx with an injectable transport.** `Fetcher` takes an `httpx.BaseTransport`, a DNS resolver,
  a clock and a sleep function. Tests use `httpx.MockTransport`; no test reaches the network.
  Redirects are followed by hand so that each hop is rate-limited and recorded, as in the original.
- **Network code apart from pure functions.** Page selection, text extraction, signal scans, model
  input assembly, `content_hash`, body decoding and region choice are pure functions, proven equal
  to the original by a differential harness outside the repository.
- **Typed errors.** Fetch problems keep the original system's codes and map to `TransientError`,
  `NotFoundError` or a new `BlockedError` (the site refuses us: skip it, never work around it).
  `AuthError` and `QuotaError` from section 6 are added with the first provider that needs them.
- **Generic words in code, industry words in the ruleset.** Link words that mark about, brands,
  shop and services pages in any business stay in `fetch/link_words.py`; industry words (such as
  "wig" for a shop page), mention patterns and association domains and logos are ruleset data
  (`page_scan`). Words of a language apply only in regions listing that language, which reproduces
  the original system's US and EU lists exactly.
- **Regions own their countries.** A region declares ISO `countries` and literal `country_names`;
  the first matching region is the lead's region. The lists are business scope, so they are ruleset
  data; country spelling aliases are generic, so they are code (`normalize/country.py`).
- **Honest identity.** The User-Agent names the project and its repository, and robots.txt rules
  are matched for `openleadscore`. This differs from the original system's bot name on purpose.

## Consequences

- New dependencies: httpx, lxml, trafilatura (pinned to 2.3.0, the original system's version, because
  extracted text changes between versions), charset-normalizer (body detection as in `requests`)
  and pycountry.
- A trafilatura upgrade changes extracted text, so it changes `content_hash` and invalidates cached
  fit results naturally; it must still be reviewed like a rule change.
- Fetch and extraction code is not part of `fit_version`: its output is captured by `content_hash`.
