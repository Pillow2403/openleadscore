"""Fit enrichment (ARCHITECTURE section 8): facts about a company from its website.

No storage here. Only `fetch.http`, `fetch.site` and the LLM provider use the network; everything
else is pure.

- `region`: the fit region of a lead, from its country.
- `fetch`: polite download of a website, page selection, text extraction, signals, model input.
- `llm`: prompt, structured-output request, retries, cost, budget, cache decisions, `fit_version`.
- `page_scan`: the ruleset's page-scan settings resolved for one region.
- `answers`: what one LLM run answered, and the downloaded page it was asked about.
- `text`: quote checks (does a quote really appear on the page?).
- `prices`, `keywords`: readers used by verifiers.
- `allowed`: is an answered value declared in the ruleset?
- `verifiers`: field-specific checks, referenced by name from the ruleset.
- `verify`: runs the checks of a ruleset over one LLM run.
- `voting`, `consensus`: majority over several runs.

This module imports nothing on purpose: `openleadscore.scoring.ruleset` depends on
`openleadscore.enrich.fit.config`, so re-exporting `verify` here would create an import cycle.
"""
