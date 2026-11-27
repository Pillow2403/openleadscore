# ADR-0015: OpenStreetMap discovery through Overpass

- Status: Accepted
- Date: 2026-11-24

## Context

Large research runs must use public leads found through discovery, never a contact list the
project is not allowed to process (BL-005). ADR-0004 chose OpenStreetMap via the Overpass API as provider 1:
free, no account, ODbL allows storage with attribution. The public Overpass server asks regular
users for about 100 queries a day and an identifying User-Agent
(https://wiki.openstreetmap.org/wiki/Overpass_API). The original system had no discovery: this is
a new feature with nothing to keep parity with.

## Decision

- **Contract.** `discovery/models.py` defines the `DiscoveryProvider` protocol of ARCHITECTURE
  section 6: `name`, `license_notes`, `license`, `attribution`, `storage_policy` (`store_all`,
  `ids_only`, `ttl_days`, ADR-0004) and `search(DiscoveryQuery) -> Iterator[DiscoveredCompany]`.
  A run refuses a provider whose policy is not `store_all` until the providers that need the other
  policies exist (BL-006, BL-007), so nothing is ever stored against a provider's terms.
- **Business types are ruleset data.** A ruleset's `discovery` section maps a type name to OSM tag
  filters (`osm: [{tags: {key: value}}]`; a place matches a type when it has every tag of one
  filter) and a `source` that records where and when the tags were checked on the OSM wiki and
  taginfo. Tags are never guessed. Keys and values are restricted to letters, digits and `_ : . -`
  because they are written into Overpass QL. The section is part of neither `ruleset_version` nor
  `fit_version`: it decides which leads are found, not how a lead is scored or researched.
  `wig_wholesale` declares `wig_shop` (`shop=wigs`), `hairdresser` (`shop=hairdresser`, barbers
  included) and `hair_supply` (`shop=hairdresser_supply`); `shop=beauty`, `shop=cosmetics` and
  values with no wiki page are left out, with the reasons in the ruleset.
- **Area.** An ISO 3166-2 code (for example `US-RI`), resolved by Overpass as
  `area["ISO3166-2"=...]`. The same query returns the tags of the area and of its country
  (`ISO3166-1`, `admin_level=2`), which give the state and country names of the places, so no
  extra query and no country table are needed.
- **Usage policy.** User-Agent `openleadscore/<version> (+<repository>)`. One query per area and
  business type, sent one after another, `[timeout:90]`, tags only (no geometry). Every query is
  logged in `discovery_queries`; an answer is reused for the same query text for `--cache-days`
  (default 30; 0 turns the cache off). At most 100 queries a day (UTC) to one endpoint, counted in
  the store whether answered or not; `--own-endpoint` lifts the limit for a self-hosted or paid
  server. Any error (HTTP 429, 504 or other status, timeout, connection error, an answer that is
  not JSON or reports a runtime error, an unknown area) stops the search at once; nothing is
  retried. HTTP 502 (the public server answers it when it is at capacity and its queue is full,
  asking for a later retry) is handled like 429 and 504: stop and report, no retry (owner,
  2026-11-24). A later run sends again only the queries that have no fresh cached answer. The
  endpoint is configurable (`--endpoint`, default `https://overpass-api.de/api/
  interpreter`).
- **Places.** `DiscoveredCompany`: OSM element type and id, name, website (`website`,
  `contact:website`, `url`, first present; the first of `;`-separated values), email (`email`,
  `contact:email`), phone (`phone`, `contact:phone`), address (`addr:*`), state, country, the
  types and the tags it matched. A place found for two types is one place with both.
- **Domains.** The domain is taken from the website as `ols research` would: a platform or
  personal email website gives none (R-10, `not_company_website`), nor does an invalid host name
  or a missing website; such places are kept with the reason (`skip_reason`). Places are grouped
  by domain; the one with the smallest OSM id (then node, way, relation) is the domain's key, and
  the number of places of the domain is stored (`location_count`), so the result does not depend
  on the order of the answer.
- **Storage.** Migration `0002_discovery`: `discovery_queries` (query log, counter and cache) and
  `discovered_companies` (every place of a run with provider, time and license `ODbL-1.0`). The
  run is recorded in `runs` with command `discover`.
- **Command.** `ols discover --ruleset R --area US-RI [--types a,b] --out reports/raw/<name>.txt`
  writes one `domain,<country>` line per domain (the input format of `ols research`) and a CSV of
  every place next to it, whose first line is the attribution `© OpenStreetMap contributors,
  ODbL`; the attribution and the license notes are also printed.

## Consequences

- A profile adds its own business types without code, with the evidence for each tag in the file.
- Discovery never sends a burst of retries to a public server, and a repeated run within the cache
  period sends nothing.
- Exports that include OSM data carry the ODbL attribution (ADR-0004). Both files name real
  businesses and belong in the gitignored `reports/raw/`.
- Coverage depends on how well OSM mappers tagged websites in the area; the summary reports how
  many places have a website, email and phone.
