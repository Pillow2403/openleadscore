# ADR-0014: Parallel research run on a thread pool, one SQLite connection under a lock

- Status: Accepted
- Date: 2026-11-22

## Context

ADR-0011 made the research run sequential and noted that its store uses one connection, which a
parallel run (BL-041) would have to serialise or replace. The original researched 8 domains at
once on a thread pool (`run_parallel`): each domain its own fetcher, one per-host limiter and one
budget shared by all, new domains stopped by the budget, an unavailable LLM, 5 transient-error
domains in a row (counted in the order domains finish) or a time limit, while running domains
finished. It resumed from where a run stopped by skipping domains with a usable or recently
failed cached result, researched the others in a fixed shuffled order with an optional limit, and
marked runs left `running` for more than 6 hours as failed, "abandoned" (BL-044). Its store was
Postgres, with a connection per step.

## Decision

- **Threads, as in the original.** The work is network-bound (HTTP and LLM calls); a
  `ThreadPoolExecutor` with `--workers` threads (default 8). The scheduler
  (`enrich/fit/research/workers.py`) is the original system's: at most `workers` domains running, results
  collected in the main thread in finishing order, the time limit checked before each start.
- **One SQLite connection, shared under a lock** (`check_same_thread=False`, a re-entrant lock
  held by every read and every write transaction). SQLite has one writer at a time anyway; a
  connection per thread with WAL would add the busy-timeout and retry handling of concurrent
  writers for no gain, since each domain writes a few small rows between seconds of network
  waiting. The lock also keeps the statements of a transaction from interleaving with another
  thread's. The Postgres store (BL-022) must be equally safe to share.
- **Shared fetch state.** Each domain gets its own fetcher (`Fetcher.spawn`: its own call log)
  sharing the HTTP client, the per-host limiter (one request per second per host, all workers
  together) and the DNS and robots.txt caches (`OnceCache`: one lookup per key even when workers
  ask at the same time). The original system's parallel fetchers each kept their own robots.txt cache;
  sharing it changes no outcome and matches its sequential run.
- **Budget**: the existing lock-protected reservation (ADR-0010) is used unchanged; a refused
  reservation stops new domains and leaves that domain pending.
- **Plan before workers**: region and cache are checked first for every domain, so a run resumes
  where a stopped run left off; the remaining domains are sorted, shuffled with the original system's
  seed (20261015) and cut at `--limit`.
- **Interrupts**: Ctrl-C or SIGTERM (turned into `SystemExit`, as in the original) starts no new
  domain, waits for the running ones (the original system's process did, so their results were stored)
  and records the run as failed.
- **An unexpected error in one domain** is reported for that domain (status `error`, not cached)
  and the run goes on, as in the original; the command exits 1.

## Consequences

- Eight workers give the same outcome per domain as one (status, fit values, cost); only timing
  and, when a stop rule fires, which domains were started can differ.
- The SQLite store is safe to share between threads; store calls are serialised, which costs
  nothing measurable next to network time.
- ADR-0011's "domains are processed one after another" no longer holds; `--workers 1` gives that
  behaviour.
