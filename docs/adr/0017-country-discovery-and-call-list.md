# ADR-0017: Country-wide discovery and a call list

- Status: Accepted
- Date: 2026-11-26

## Context

The first large run (US-NY, 2026-11-26) showed that wig shops (`shop=wigs`) are the best leads,
and that they are few per state: 26 in New York, 23 of them without a website in OpenStreetMap.
Looking for them state by state costs one query per state, and the places without a website were
only visible in the full CSV, mixed with every other place.

## Decision

- **Country area.** `--area` also takes an ISO 3166-1 alpha-2 country code (`US`). The query is
  then `area["ISO3166-1"=<code>]["admin_level"="2"]` alone, one query per business type as before
  (ADR-0015); a subdivision query is unchanged, so its cache key is too. In a country query the
  state of a place is its own `addr:state` tag (empty when the mapper left it out): Overpass does
  not say which subdivision a place is in without a second query per place.
- **Call list.** `ols discover --call-list <file>` also writes a CSV of the places that cannot be
  researched because they have no website of their own: no website, a platform page or a personal
  email domain (R-10). Columns: name, phone, email, address, state, country, OSM type and id,
  website, reason. The first line is the ODbL attribution, as in the other exports. A place with
  an invalid website is left out (it may be a typo worth fixing in OSM, not a lead to call).
- **No hair loss tag.** The OSM wiki documents no tag for hair loss, hair replacement or
  trichology businesses (`Key:healthcare:speciality`, last edited 2026-07-31; `Tag:shop=wigs`,
  last edited 2023-07-13; wiki search "hair loss"; checked 2026-11-26), so none is added to the
  ruleset's discovery types.

## Consequences

- A country-wide search for one rare type is one query instead of 50 or more.
- Places without `addr:state` are reported without a state.
- The call list names real businesses: it belongs in the gitignored `reports/raw/`.
