"""`ruleset_version`: content hash of everything that changes scores or labels (ADR-0006)."""

import hashlib
import json

from openleadscore.scoring.ruleset import Ruleset

SCORING_SECTIONS = (
    "groups",
    "fit_rules",
    "engagement",
    "score",
    "exclusions",
    "domain_exclusions",
    "fit_exclusions",
    "labels",
)
"""Ruleset sections hashed as-is. Questions, verifiers and keywords belong to fit_version."""

FIELD_KEYS_FOR_SCORING = ("type", "values", "enabled")
"""Parts of each fit field that change scoring (declared values filter counted values)."""


def ruleset_version(ruleset: Ruleset) -> str:
    """sha256 hex digest of the canonical JSON of the scoring and label sections.

    Defaults are filled in before hashing, so spelling out a default does not change the version.
    """
    data = ruleset.model_dump(mode="json")
    payload = {section: data[section] for section in SCORING_SECTIONS}
    if data["readiness"] is not None:  # absent from older rulesets: their version is unchanged
        payload["readiness"] = data["readiness"]
    if not ruleset.company_exclusions.is_empty:  # likewise: empty lists change nothing
        payload["company_exclusions"] = data["company_exclusions"]
    payload["fit_fields"] = {
        name: {key: spec[key] for key in FIELD_KEYS_FOR_SCORING}
        for name, spec in data["fit_fields"].items()
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
