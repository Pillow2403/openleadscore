"""Changing a verifier's code without increasing its version must fail this test.

Verifier versions feed `fit_version`, so cached fit results are reused only while the checking
code is unchanged. When this test fails: increase the verifier's `version` (or `SHARED_VERSION`
for the shared modules) and add a new line to the table below. Never edit an existing line.
"""

import hashlib
import importlib
import inspect

from openleadscore.enrich.fit.verifiers import VERIFIERS, code_versions

SHARED_MODULES = (
    "openleadscore.enrich.fit.verifiers.base",
    "openleadscore.enrich.fit.answers",
    "openleadscore.enrich.fit.config",
    "openleadscore.enrich.fit.text",
    "openleadscore.enrich.fit.prices",
    "openleadscore.enrich.fit.keywords",
    "openleadscore.enrich.fit.allowed",
    "openleadscore.enrich.fit.verify",
    "openleadscore.enrich.fit.voting",
    "openleadscore.enrich.fit.consensus",
)

# (name, version) -> first 16 hex digits of the source's sha256.
# Add a line per new version; never edit a line.
SOURCE_HASHES: dict[tuple[str, int], str] = {
    ("accept_without_evidence", 1): "695543656b60651b",
    ("brand_sold", 1): "9cf1560e6981818f",
    ("default_when_known", 1): "e7b07a5ff4de94a9",
    ("luxury_medical_evidence", 1): "6d4cd6a041a3c8e6",
    ("min_confidence", 1): "f6b57af24c09ba09",
    ("other_neutral", 1): "bf6ef203dbb934b7",
    ("quote_in_page", 1): "d91f82aa0bbe1bb2",
    ("quote_in_page", 2): "f484c452ab686615",
    ("reject_seasonal_sale", 1): "fe7e6104bca86374",
    ("require_evidence", 1): "aa1a9230a6dad099",
    ("sales_pages_only", 1): "2ea2110f0364ed35",
    ("shared", 1): "5c97d59b07dd2502",
    ("shared", 2): "b000d32e144ad6f4",
    ("shared", 3): "6bb67f978b5b5bc3",
}


def source_hash(*modules: str) -> str:
    digest = hashlib.sha256()
    for module in modules:
        digest.update(inspect.getsource(importlib.import_module(module)).encode())
    return digest.hexdigest()[:16]


def current_hashes() -> dict[tuple[str, int], str]:
    hashes = {("shared", code_versions()["shared"]): source_hash(*SHARED_MODULES)}
    for name, cls in VERIFIERS.items():
        hashes[(name, cls.version)] = source_hash(cls.__module__)
    return hashes


def test_every_verifier_source_matches_its_version() -> None:
    changed = [
        f"{name} v{version}"
        for (name, version), digest in current_hashes().items()
        if SOURCE_HASHES.get((name, version)) != digest
    ]
    assert not changed, f"source changed without a new version (or table line missing): {changed}"


def test_versions_only_go_up() -> None:
    for name, version in code_versions().items():
        recorded = [v for (n, v) in SOURCE_HASHES if n == name]
        assert version == max(recorded), f"{name}: current version {version} is not the newest"
