"""`fit_version`: a hash of everything that can change a fit result for the same website text.

Inputs: the prompt template and guide, the ruleset's fit-stage sections (fit fields with their
questions and verifiers, keywords, currencies, page scan, the LLM answer shape) and the region
the result is for, the code version of every verifier, the number of calls, and the model id.
Scoring sections are not inputs: changing points or labels does not invalidate fit results.
The fetch and extraction code is not an input either: its output is `content_hash`.
"""

import hashlib
import json

from openleadscore.enrich.fit.llm.prompt import PromptFiles
from openleadscore.enrich.fit.verifiers import code_versions
from openleadscore.scoring.ruleset import Ruleset

FIT_SECTIONS = ("fit_fields", "keywords", "currencies", "page_scan", "llm")


def fit_version(ruleset: Ruleset, region: str, prompt: PromptFiles, runs: int, model: str) -> str:
    """sha256 hex digest of the canonical JSON of the inputs above."""
    data = ruleset.model_dump(mode="json")
    payload = {
        "prompt_template": prompt.template,
        "guide": prompt.guide,
        "ruleset": {section: data[section] for section in FIT_SECTIONS},
        "region": {"name": region, **data["regions"][region]},
        "verifier_versions": code_versions(),
        "runs": runs,
        "model": model,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
