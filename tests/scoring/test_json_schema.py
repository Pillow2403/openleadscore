import json

from openleadscore.scoring.json_schema import render_ruleset_json_schema, ruleset_json_schema
from support import SCHEMA_PATH, WIG_PATH


def test_committed_schema_matches_the_model() -> None:
    # Regenerate with: uv run ols ruleset schema > rulesets/schema.json
    assert SCHEMA_PATH.read_text(encoding="utf-8") == render_ruleset_json_schema()


def test_schema_describes_a_ruleset() -> None:
    schema = ruleset_json_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["title"] == "openleadscore ruleset"
    assert set(schema["required"]) >= {"profile", "fit_rules", "score", "labels"}
    assert "engagement" not in schema["required"]  # engagement or readiness (ADR-0016)
    assert schema["additionalProperties"] is False


def test_schema_is_valid_json_and_names_the_example_sections() -> None:
    properties = json.loads(render_ruleset_json_schema())["properties"]
    example_sections = [
        line.split(":")[0]
        for line in WIG_PATH.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith((" ", "#", "-"))
    ]
    assert set(example_sections) <= set(properties)
