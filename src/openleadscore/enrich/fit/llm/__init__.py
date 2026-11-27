"""The LLM step of the fit stage (ARCHITECTURE section 8, steps 3 to 8 and 14).

- `config`: the ruleset's `llm` section (prompt files and the shape of the JSON answer).
- `prompt`: the instructions sent to the model (template with the fixed guide inserted).
- `response`: the structured-output model built from the ruleset, and its conversion to answers.
- `provider`, `openai_provider`: the provider contract and the OpenAI implementation.
- `cost`, `budget`: cost from real usage with a dated price table; the run's spending cap.
- `calls`: one call with retries, the N calls of a domain, and the preflight probe.
- `ask`: N calls, checks and vote for one website.
- `version`: `fit_version`.
- `cache`: when a cached result is used, reused or replaced (pure; storage comes with the store).
"""
