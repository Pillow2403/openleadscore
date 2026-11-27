# ADR-0010: Fit LLM layer: answer shape in the ruleset, SDK structured output, dated prices

- Status: Accepted
- Date: 2026-11-18

## Context

The fit stage asks an LLM about a company website (ARCHITECTURE section 8, steps 3 to 8, and 14).
The port must send the same request and read the reply, retry, cost and cache exactly like the
original system, while staying provider-pluggable (section 6) and keeping industry content out of
code. The original hard-coded its answer schema as Pydantic classes and its prices in Python.

## Decision

- **Answer shape is ruleset data.** The ruleset's `llm` section names the prompt template and the
  fixed guide (files next to the ruleset) and lists the answer keys in order: the fit field each
  key answers, the schema object name, value or boolean flag key, an optional detail key, and keys
  kept as given. A Pydantic class is built from it at run time, so the SDK produces the strict JSON
  schema and parses the reply exactly as the original system's classes did (request bodies are byte for
  byte identical). Generic texts (confidence, evidence) are code.
- **Official SDK, pinned.** `openai==3.26.0`, the original system's version, with SDK retries off; the
  client is injectable, and tests use a mock transport. The provider contract has `complete`
  (one attempt) and `probe` (preflight); retries, cost and budget are provider-independent.
- **Typed stops.** `AuthError`, `QuotaError` and `ModelNotFoundError` (and `BudgetReachedError`,
  `NoPriceError`, `PreflightError`) derive from `StopRunError`: stop the run, cache nothing.
  `TransientError` (`LlmTimeoutError` for timeouts) is retried; `LlmResponseError` is not.
- **Dated price table.** Prices live in `enrich/fit/llm/prices.yaml` with an `effective_from`
  date per list; a call uses the newest list in effect on its date.
- **`fit_version` inputs** (amends ADR-0006): prompt template, guide, the ruleset's fit-stage
  sections (`fit_fields` with questions and verifiers, `keywords`, `currencies`, `page_scan`,
  `llm`), the settings of the region the result is for, verifier code versions, number of calls,
  model id. Scoring sections are not inputs.
- **Cache rule** (amends ADR-0006, follows the original): an unexpired result of the same
  `fit_version` is used without fetching; after fetching, an unchanged `content_hash` reuses the
  newest result of that version even when expired. The decisions are pure functions; the store
  applies them.
- **Verbatim prompt and guide** for `wig_wholesale` at first, kept as written. Since R-18 the
  public example uses a generated prompt and an English guide instead; a verbatim prompt lives in
  a private local overlay.

## Consequences

- A ruleset can reproduce an existing schema, or describe a new one, without code changes.
- Changing the answer shape, prompt, guide, region settings, model or call count invalidates
  cached fit results through `fit_version`; changing points or labels does not.
- New dependency: `openai` (Apache-2.0) and its own dependencies (`httpx2`, `jiter`, ...).
- A reply whose answer cannot be parsed (for example JSON cut at the output-token limit) is still
  billed by the provider, so its real usage counts in cost and budget; without usage it counts at
  the worst case, like a timeout (BL-039, 2026-11-20). This deliberately differs from the original,
  which recorded 0 USD because the SDK raised before usage was read. The provider reads the reply
  through the SDK's raw-response wrapper, so the request body is unchanged.
- The ruleset's `llm.service_tier` is sent with every research request; `wig_wholesale` sets
  `default` (BL-048, 2026-11-22). The original left the tier to the account, which billed the
  default tier, so prices do not change; the tier is now known before the call, so estimates and
  budget reservations use the real tier instead of the most expensive one. The request body only
  gains `"service_tier": "default"` and equals the original system's body with `OPENAI_SERVICE_TIER =
  "default"` (LLM harness). The preflight probe still sends no tier, as in the original. Because
  `llm` is a `fit_version` input, both versions change (US `a0b89ccb…`, EU `da221a3b…`); the only
  cached results were 3 domains of a local test run, so nothing is lost.
- A dry run reports two figures per domain and in total: the expected cost (prompt cache as
  billed on the first live run: the first call reads the shared instructions from the cache and
  writes the rest, the next calls read the whole prompt; `EXPECTED_OUTPUT_TOKENS` = 416, the mean
  of run f97811f7) and the upper bound (no cache, 1,200 output tokens), which is still what the
  budget reserves. On the exact inputs of run f97811f7 the expected cost is 0.00760 USD against
  0.00786 USD billed (-3.3%; per domain -19% to +12%).
