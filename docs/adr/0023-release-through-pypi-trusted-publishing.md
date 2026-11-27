# ADR-0023: Release through PyPI trusted publishing

- Status: Accepted
- Date: 2026-11-27

## Context

The package is published to PyPI. A PyPI API token stored as a repository secret is a long-lived
credential: anyone or anything that can read it, a leaked log or a compromised workflow, can
upload a release in the project's name. A release must also be exactly the code that was reviewed
and tagged, built by the same checks as CI.

## Decision

- **Trusted publishing** (`.github/workflows/release.yml`). PyPI trusts this repository's
  `release.yml` running in the environment `pypi`; GitHub gives that job a short-lived OIDC token
  (`id-token: write`, on the publish job only) that PyPI exchanges for an upload right. No PyPI
  token or secret is stored anywhere.
- **The `pypi` environment has a required reviewer** (the maintainer), so every upload waits for
  a person to approve the deployment, and its deployment rule allows tags `v*` only.
- **Only tags `v*.*.*` publish.** A pushed tag starts the workflow; a manual run builds and
  checks the package but skips the publish job.
- **The tag must match the version.** The build job fails unless the tag equals `v` followed by
  `project.version` in `pyproject.toml`, so a release cannot carry a version other than its tag.
- **No cache in a release build.** `setup-uv` runs with `enable-cache: false` in `release.yml`,
  so a cache written by another run cannot change a published package (cache poisoning, found by
  zizmor). CI keeps its cache, because nothing it builds is published.
- **The build repeats the package checks of CI**: sdist and wheel, `twine check --strict`, a clean
  install of the wheel, `ols --version` and `ols quickstart`. The publish job uploads exactly the
  files the build job checked, passed as an artifact.

## Consequences

- The maintainer sets up the trusted publisher on PyPI and the `pypi` environment on GitHub once;
  the steps are in `docs/RELEASING.md`.
- A renamed workflow file, environment or repository breaks publishing until the trusted
  publisher on PyPI is updated to match.
- A release build downloads its tools and dependencies without a cache, so it is slower than CI.
