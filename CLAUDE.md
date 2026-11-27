# CLAUDE.md

Working rules for contributors and coding agents (Claude Code or any other) in this repository.
Read this file first. Architecture: `docs/ARCHITECTURE.md`. Open work: `BACKLOG.md`. How to
contribute: `CONTRIBUTING.md`.

## Working rules

1. **Secrets.** Never read, print, commit or log secret values. Keys live in your own environment
   or a local `.env` file, which git ignores. Only variable names live in the repository
   (`.env.example`).
2. **No live side effects without explicit approval.** Do not write to a real CRM, create CRM
   properties, enable schedules or enable automations unless the maintainer explicitly approves
   that specific action. Paid LLM runs and website fetches run only when asked, with a budget.
3. **Database migrations.** Changes to the schema are migration files under
   `src/openleadscore/store/migrations/`. Never edit a migration that has been released.
4. **One task, one branch, one pull request**, with tests and green CI. A maintainer approves and
   merges. Use a merge commit and delete the branch after merging.
5. **No real data** in tests, fixtures, docs or anywhere in the repository. Fixtures are fictional
   (`.example` domains, `555` phone numbers). Real data you process stays in `reports/raw/`, which
   git ignores.
6. **Never run the pipeline on data you are not allowed to process.** Use public leads (for
   example `ols discover`) or your own data, under the terms that apply to it.
7. **Record decisions.** Every change of scoring behaviour goes in `docs/rule_changes.md`; every
   architecture decision gets an ADR in `docs/adr/`.
8. **Clean code.** Small modules, clear names, full type hints, a test for every rule, no dead
   code, nothing "temporary" without a `BACKLOG.md` entry. Do not create empty files or stubs as
   placeholders.
9. **Deviations.** When something does not match the acceptance criteria of a task, stop and
   report. Never loosen the criteria yourself.
10. **English.** Everything committed to the repository is written in English.
11. **Frozen documents.** `docs/ARCHITECTURE.md` and `docs/research/` change only through a pull
    request that says so and is approved for it. Tools must not reformat them (ruff is restricted
    to Python files for this reason).

## Lessons

Rules learned from earlier mistakes.

1. **Never let a pipe hide a failure.** Run every check command with `set -o pipefail` (or
   `set -eo pipefail` for a chain). `| tail`, `| grep` and `| head` must not swallow an exit
   code. Do not push while tests, lint or type check fail locally.
2. **Formatters and linters touch code files only.** No tool may rewrite anything in `docs/`
   automatically. Keep tool `include` settings restricted to code (ruff: `*.py`, `*.pyi`,
   `pyproject.toml`).
3. **Keep the machine awake.** On macOS, run long commands (a full test run, a research run)
   under `caffeinate -i`.
4. **Parity checks.** Code ported from an earlier system was proven equal to it with differential
   tests (`docs/rule_changes.md`). Those harnesses are maintained outside the repository. A change
   to ported behaviour is a rule change: record it with its reason and evidence.
5. **Time-box every task.** If a target is not met after a reasonable effort (about one hour for
   tooling or optimization work), stop, report what was achieved and the remaining gap, and let
   the maintainer decide. Do not keep tuning. Clean up background processes when a task ends.

## Recovering context

Before resuming unfinished work:

```bash
cat CLAUDE.md BACKLOG.md
git status && git branch --show-current
git log --oneline -20 --all --graph
gh pr list --state all --limit 10
gh run list --limit 5              # latest CI runs
gh run view <run-id> --log-failed  # only if the latest run failed
```

Then check `docs/rule_changes.md` and `docs/adr/` for recent decisions. Resume a task on its
existing branch; do not start a new branch for unfinished work.

## Commands

Setup (Python 3.12 via uv):

```bash
uv sync --locked
uv run pre-commit install
```

| Task | Command |
|---|---|
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` (check only: `uv run ruff format --check .`) |
| Type check | `uv run mypy` (strict mode, configured in `pyproject.toml`) |
| Tests + coverage | `uv run pytest --cov` |
| All hooks | `uv run pre-commit run --all-files` |
| Secret scan (full history) | `gitleaks git --redact --verbose .` |
| CLI | `uv run ols --version` |
| Offline quickstart | `uv run ols quickstart --out /tmp/quickstart.xlsx` |
| Example rulesets | `uv run ols ruleset examples` |
| Validate a ruleset | `uv run ols ruleset validate <path>` (version: `uv run ols ruleset version <path>`) |
| Dependency licenses | `uv run --with pip-licenses==5.5.5 pip-licenses --from=mixed --format=json --ignore-packages openleadscore \| uv run python scripts/check_licenses.py` |
| Local database | `uv run ols db migrate` / `uv run ols db status` (default `.ols/ols.sqlite`, or `--db`) |
| Fit research | `uv run ols research --domains-file F --ruleset R --dry-run` (live: `--budget-usd X`, needs `OPENAI_API_KEY`; costs money) |
| Discovery (OSM) | `uv run ols discover --ruleset R --area US-RI --out reports/raw/<name>.txt` (queries the public Overpass server) |
| Score from stored data | `uv run ols score --ruleset R --domains-file F --out reports/raw/<name>.csv` (or `.xlsx`; no fetch, no LLM call) |
| Score a leads CSV | `uv run ols score --ruleset R --leads L [--events E] [--mapping M] --out reports/raw/<name>.csv`; research domains: `uv run ols leads domains --leads L --ruleset R --out F` |
| Regenerate `rulesets/schema.json` | `uv run ols ruleset schema > rulesets/schema.json` (a test fails if it is stale) |

CI (`.github/workflows/ci.yml`) runs lint, type check, tests, the package check (build, `twine
check`, clean install), dependency licenses and the secret scan on every pull request and on
pushes to `main`.

## On macOS

Terminal may refuse to paste a long command ("paste protection"). Put the command in a script
file and run it with a short command, for example `sh run.sh`.
