"""JSON Schema of the ruleset format, generated from the Pydantic model."""

import json
from typing import Any

from openleadscore.scoring.ruleset import Ruleset

SCHEMA_ID = "https://github.com/Pillow2403/openleadscore/rulesets/schema.json"


def ruleset_json_schema() -> dict[str, Any]:
    schema = Ruleset.model_json_schema(mode="validation")
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": SCHEMA_ID, **schema}


def render_ruleset_json_schema() -> str:
    """Stable text form, as committed in `rulesets/schema.json`."""
    return json.dumps(ruleset_json_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
