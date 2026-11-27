-- 0002_discovery: Overpass query log and cache, and the places found by `ols discover` (BL-005,
-- ADR-0015). Times are ISO 8601 text in UTC. JSON columns hold JSON text.

-- Every query sent to a discovery endpoint, answered or not: the daily query counter, and the
-- cache (an answered query's response, reused for the same query text while it is fresh).
CREATE TABLE discovery_queries (
    id         INTEGER PRIMARY KEY,
    run_id     TEXT REFERENCES runs (run_id) ON DELETE SET NULL,
    provider   TEXT NOT NULL,
    endpoint   TEXT NOT NULL,
    area       TEXT NOT NULL,
    type       TEXT NOT NULL,
    query_hash TEXT NOT NULL,
    query      TEXT NOT NULL,
    status     TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    error      TEXT,
    response   TEXT,
    license    TEXT NOT NULL,
    queried_at TEXT NOT NULL,
    CHECK ((status = 'ok') = (response IS NOT NULL))
);
CREATE INDEX discovery_queries_hash_idx ON discovery_queries (query_hash, queried_at);
CREATE INDEX discovery_queries_endpoint_idx ON discovery_queries (endpoint, queried_at);

-- One place found by a discovery run. `domain` is set when the website is a shop's own; one place
-- per domain is its key (`is_key`, the smallest OSM id) and `location_count` counts the places of
-- that domain in the run. `skip_reason` says why a place gives no domain.
CREATE TABLE discovered_companies (
    id             INTEGER PRIMARY KEY,
    run_id         TEXT REFERENCES runs (run_id) ON DELETE SET NULL,
    provider       TEXT NOT NULL,
    element_type   TEXT NOT NULL,
    element_id     INTEGER NOT NULL,
    name           TEXT,
    website        TEXT,
    domain         TEXT CHECK (domain IS NULL OR (domain = lower(domain) AND domain <> '')),
    skip_reason    TEXT,
    is_key         INTEGER NOT NULL CHECK (is_key IN (0, 1)),
    location_count INTEGER NOT NULL CHECK (location_count >= 0),
    email          TEXT,
    phone          TEXT,
    address        TEXT,
    country        TEXT,
    state          TEXT,
    types          TEXT NOT NULL DEFAULT '[]',
    matched_tags   TEXT NOT NULL DEFAULT '{}',
    license        TEXT NOT NULL,
    discovered_at  TEXT NOT NULL,
    CHECK ((domain IS NULL) = (skip_reason IS NOT NULL)),
    CHECK (is_key = 0 OR domain IS NOT NULL)
);
CREATE INDEX discovered_companies_run_idx ON discovered_companies (run_id);
CREATE INDEX discovered_companies_domain_idx ON discovered_companies (domain);
