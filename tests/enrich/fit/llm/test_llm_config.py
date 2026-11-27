from typing import Any

import pytest

from openleadscore.scoring import Ruleset
from support import wig_data


def answers(data: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = data["llm"]["response"]["answers"]
    return result


def problem(data: dict[str, Any]) -> str:
    with pytest.raises(ValueError) as info:
        Ruleset.model_validate(data)
    return str(info.value)


def test_example_is_valid_and_llm_is_optional() -> None:
    Ruleset.model_validate(wig_data())
    data = wig_data()
    del data["llm"]
    assert Ruleset.model_validate(data).llm is None


def test_duplicate_keys_objects_and_fields() -> None:
    data = wig_data()
    answers(data).append(dict(answers(data)[0]))
    message = problem(data)
    assert "llm answer key 'business_type' is used twice" in message
    assert "llm answer object 'BusinessTypeField' is used twice" in message
    assert "fit field 'business_type' is answered twice in llm" in message


@pytest.mark.parametrize("name", ["Evidence", "FitOutput"])
def test_object_names_must_not_clash(name: str) -> None:
    data = wig_data()
    answers(data)[0]["object"] = name
    assert f"llm answer object {name!r} clashes with a built-in name" in problem(data)


def test_answer_field_must_exist_and_be_answered_by_the_llm() -> None:
    data = wig_data()
    answers(data).append({"key": "x", "field": "nope", "object": "X"})
    answers(data).append({"key": "y", "field": "google_rating", "object": "Y"})
    message = problem(data)
    assert "llm answer 'x': fit field 'nope' does not exist" in message
    assert "llm answer 'y': fit field 'google_rating' is not answered by the LLM" in message


def test_answer_to_a_field_needs_an_object() -> None:
    data = wig_data()
    del answers(data)[0]["object"]
    assert "llm answer 'business_type': an answer to a fit field needs an 'object'" in problem(data)


def test_flag_needs_a_two_value_enum() -> None:
    data = wig_data()
    answers(data)[0]["flag_key"] = "is_wig"
    assert "'flag_key' needs an enum field with exactly two values" in problem(data)


def test_every_llm_field_needs_an_answer_key() -> None:
    data = wig_data()
    del answers(data)[1]
    assert "fit field 'segment' has no answer key in llm.response" in problem(data)


def test_a_disabled_field_needs_no_answer_key() -> None:
    data = wig_data()
    data["fit_fields"]["segment"]["enabled"] = False
    next(rule for rule in data["fit_rules"] if rule["field"] == "segment")["enabled"] = False
    del answers(data)[1]
    Ruleset.model_validate(data)


def test_service_tier_is_optional_and_a_plain_name() -> None:
    ruleset = Ruleset.model_validate(wig_data())
    assert ruleset.llm is not None and ruleset.llm.service_tier == "default"
    data = wig_data()
    del data["llm"]["service_tier"]
    llm = Ruleset.model_validate(data).llm
    assert llm is not None and llm.service_tier is None
    data["llm"]["service_tier"] = "Default Tier"
    assert "service_tier" in problem(data)
