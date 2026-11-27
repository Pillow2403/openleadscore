# ADR-0004: Discovery as pluggable providers with enforced storage policy

- Status: Accepted
- Date: 2026-11-17

## Context

Users want to find new leads for "industry + region". Data providers have very different terms for
access, storage and attribution (see `docs/research/discovery-providers.md`, checked 2026-11-17).
Some popular approaches, such as scraping search results, violate terms.

## Decision

- Discovery is a `DiscoveryProvider` interface. Each provider declares `license_notes` and a
  `storage_policy` (`store_all`, `ids_only` or `ttl_days`) that the store enforces.
- Provider order: OpenStreetMap via Overpass, then Foursquare OS Places, then Google Places Text
  Search (New) as opt-in with `ids_only` storage (place_id only).
- No SERP scraping, no third-party SERP scrapers, no Google Custom Search JSON API, no Yelp or paid
  Foursquare API for list building.

## Consequences

- A provider cannot silently persist data its terms forbid.
- Exports that include OSM data must carry ODbL attribution.
- Google Places data beyond place_id is used only within a run and re-fetched when needed.
- Provider terms change; the research notes must be re-checked before each provider is implemented.
