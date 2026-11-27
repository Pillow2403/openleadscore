# Contributing to openleadscore

Thanks for your interest. The project is **pre-alpha**: interfaces and file formats will change.

## Ground rules

- **AI finds facts, code scores.** The LLM only answers ruleset-defined questions with verbatim
  evidence. Scoring, labeling and counting stay deterministic code. See `docs/ARCHITECTURE.md`.
- **No real data.** Never commit real customer, lead or company data, CRM IDs or credentials. Test
  fixtures must be fictional.
- **No secrets.** Configuration values go in your local `.env` (gitignored). `.env.example` holds
  variable names only.
- **Polite data collection.** Respect robots.txt and provider terms. No SERP scraping, browser
  spoofing or IP rotation (ADR-0004).

## Development setup

Requires [uv](https://docs.astral.sh/uv/) and [gitleaks](https://github.com/gitleaks/gitleaks).

```bash
uv sync --locked
uv run pre-commit install
```

Before opening a pull request, run:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov
gitleaks git --redact .
```

## Pull requests

- One topic per branch and per pull request. Branch names: `feat/...`, `fix/...`, `chore/...`,
  `docs/...`.
- Every change needs tests. Every scoring rule and verifier needs its own unit test.
- Full type hints; `mypy --strict` must pass.
- Changes to scoring behaviour are recorded in `docs/rule_changes.md` (format `R-xx`).
- Architecture decisions get a new ADR in `docs/adr/` (Context, Decision, Consequences).
- Deferred work or shortcuts get an entry in `BACKLOG.md`.
- CI must be green before review.

## License

By contributing, you agree that your contributions are licensed under the Apache License 2.0
(section 5 of `LICENSE`).

## Code of conduct

This project follows the [Contributor Covenant 2.1](CODE_OF_CONDUCT.md).
