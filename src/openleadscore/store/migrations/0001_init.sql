-- 0001_init: runs, fit cache, LLM call log, fetch log and page snapshots (ARCHITECTURE section 12).
-- Applied by `ols db migrate`. Never edit an applied migration: add 0002_..., 0003_... instead.
-- Times are ISO 8601 text in UTC. JSON columns hold JSON text. No raw HTML is stored.

-- One research or scoring run.
CREATE TABLE runs (
    run_id          TEXT PRIMARY KEY,
    command         TEXT NOT NULL,
    mode            TEXT NOT NULL CHECK (mode IN ('dry_run', 'live')),
    params          TEXT NOT NULL DEFAULT '{}',
    ruleset_version TEXT NOT NULL,
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    status          TEXT NOT NULL DEFAULT 'running'
                    CHECK (status IN ('running', 'succeeded', 'stopped', 'failed')),
    note            TEXT,
    counts          TEXT NOT NULL DEFAULT '{}',
    cost_usd        REAL NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
    CHECK (status = 'running' OR finished_at IS NOT NULL)
);

-- Fit results per domain. Every research adds a row; history is kept.
CREATE TABLE fit_cache (
    id            INTEGER PRIMARY KEY,
    domain        TEXT NOT NULL CHECK (domain = lower(domain) AND domain <> ''),
    region        TEXT NOT NULL,
    fit_version   TEXT NOT NULL,
    content_hash  TEXT,
    status        TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    problem       TEXT,
    detail        TEXT,
    results       TEXT NOT NULL DEFAULT '[]',
    answers       TEXT,
    model         TEXT NOT NULL,
    served_models TEXT NOT NULL DEFAULT '[]',
    run_id        TEXT REFERENCES runs (run_id) ON DELETE SET NULL,
    reused_from   INTEGER REFERENCES fit_cache (id) ON DELETE SET NULL,
    researched_at TEXT NOT NULL,
    expires_at    TEXT NOT NULL,
    CHECK (expires_at > researched_at),
    CHECK ((status = 'failed') = (problem IS NOT NULL))
);
CREATE INDEX fit_cache_domain_idx ON fit_cache (domain, researched_at);

-- Every LLM call (after its retries): tokens, tier, served model, cost and error.
CREATE TABLE llm_calls (
    id                 INTEGER PRIMARY KEY,
    run_id             TEXT REFERENCES runs (run_id) ON DELETE SET NULL,
    fit_cache_id       INTEGER REFERENCES fit_cache (id) ON DELETE SET NULL,
    domain             TEXT NOT NULL,
    call_no            INTEGER NOT NULL CHECK (call_no >= 1),
    model              TEXT NOT NULL,
    served_model       TEXT,
    service_tier       TEXT,
    attempts           INTEGER NOT NULL CHECK (attempts >= 1),
    input_tokens       INTEGER NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
    cached_tokens      INTEGER NOT NULL DEFAULT 0 CHECK (cached_tokens >= 0),
    cache_write_tokens INTEGER NOT NULL DEFAULT 0 CHECK (cache_write_tokens >= 0),
    output_tokens      INTEGER NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    reasoning_tokens   INTEGER NOT NULL DEFAULT 0 CHECK (reasoning_tokens >= 0),
    cost_usd           REAL NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
    uncertain_cost_usd REAL NOT NULL DEFAULT 0 CHECK (uncertain_cost_usd >= 0),
    duration_ms        INTEGER NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
    error_kind         TEXT CHECK (error_kind IN ('transient', 'response', 'no_answer')),
    error              TEXT,
    called_at          TEXT NOT NULL,
    CHECK ((error_kind IS NULL) = (error IS NULL))
);
CREATE INDEX llm_calls_run_idx ON llm_calls (run_id);
CREATE INDEX llm_calls_domain_idx ON llm_calls (domain, called_at);

-- Every HTTP request of the website fetch (the research log of BL-036).
CREATE TABLE fetch_calls (
    id          INTEGER PRIMARY KEY,
    run_id      TEXT REFERENCES runs (run_id) ON DELETE SET NULL,
    domain      TEXT NOT NULL,
    url         TEXT NOT NULL,
    status      INTEGER,
    duration_ms INTEGER NOT NULL CHECK (duration_ms >= 0),
    error       TEXT
);
CREATE INDEX fetch_calls_run_idx ON fetch_calls (run_id);

-- What was downloaded and sent to the model (BL-036), enough to re-run the verifiers and replay
-- the model input without downloading the website again.
CREATE TABLE page_snapshots (
    id            INTEGER PRIMARY KEY,
    run_id        TEXT REFERENCES runs (run_id) ON DELETE SET NULL,
    domain        TEXT NOT NULL,
    region        TEXT NOT NULL,
    fetched_at    TEXT NOT NULL,
    problem       TEXT,
    content_hash  TEXT,
    model_input   TEXT,
    texts         TEXT NOT NULL DEFAULT '[]',
    methods       TEXT NOT NULL DEFAULT '[]',
    mentions      TEXT NOT NULL DEFAULT '[]',
    associations  TEXT NOT NULL DEFAULT '[]',
    page          TEXT,
    redirected_to TEXT,
    CHECK ((content_hash IS NULL) = (model_input IS NULL))
);
CREATE INDEX page_snapshots_domain_idx ON page_snapshots (domain, fetched_at);
