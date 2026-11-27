# Releasing

Releases are built and published by `.github/workflows/release.yml`. The package goes to PyPI
through [trusted publishing](https://docs.pypi.org/trusted-publishers/): GitHub proves the
workflow's identity to PyPI, so no PyPI token or secret is stored anywhere (ADR-0023).

## Steps

1. **Prepare the release in a pull request.** On a branch, set the new version in
   `pyproject.toml` (`version = "X.Y.Z"`), run `uv lock` so `uv.lock` follows, and move the
   entries in `CHANGELOG.md` under a heading `## [X.Y.Z] - YYYY-MM-DD` with the release date.
   CI must be green; a maintainer approves and merges.
2. **Create the GitHub release.** On GitHub, open Releases, choose "Draft a new release", create
   the tag `vX.Y.Z` on `main` (it must match the version in `pyproject.toml`), add the notes
   from `CHANGELOG.md` and publish the release.
3. **The workflow runs.** The pushed tag starts the `Release` workflow:
   - `build` checks that the tag matches the version, builds the sdist and the wheel, runs
     `twine check --strict`, installs the wheel in a clean virtual environment, runs
     `ols --version` and `ols quickstart`, and uploads the files as the `dist` artifact.
   - `publish` runs in the `pypi` environment, waits for a required reviewer to approve the
     deployment, and uploads the files to PyPI.

A tag that does not match the version fails `build`, and nothing is published. To fix it, delete
the tag and the release, correct the version through a pull request, and start again. A version
on PyPI can never be uploaded twice: a broken release is fixed with a new version.

Running the workflow by hand (Actions, `Release`, "Run workflow") builds and checks the package
only; it never publishes.

## Checking the release

- The `Release` run is green for both jobs.
- `https://pypi.org/project/openleadscore/X.Y.Z/` shows the version, its sdist and wheel, and the
  provenance of the files (published by this repository's `release.yml`).
- A clean install works:

  ```bash
  uv venv /tmp/ols-check && VIRTUAL_ENV=/tmp/ols-check uv pip install "openleadscore==X.Y.Z"
  /tmp/ols-check/bin/ols --version
  /tmp/ols-check/bin/ols quickstart --out /tmp/ols-check/quickstart.xlsx
  ```
