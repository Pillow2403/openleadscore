"""The fit research run (BL-037): preflight, then per domain cache, fetch, LLM calls, checks,
vote, storage and cost log (ARCHITECTURE section 8).

- `domains`: the domains file (one domain per line, optionally a country).
- `convert`: fetch, LLM and cache objects to and from store records.
- `run`: the run itself, including the dry run (fetch and estimate, no LLM call).
- `report`: the summary printed on screen and the detailed CSV.
"""
