from typing import Any

import pytest
from pydantic import ValidationError

from llm_support import ANSWER
from openleadscore.enrich.fit.answers import Evidence, FieldAnswer
from openleadscore.enrich.fit.llm.response import response_model, to_answer
from openleadscore.enrich.fit.verify import FitChecker
from openleadscore.scoring import Ruleset
from support import wig, wig_data


def spec_and_model(ruleset: Ruleset | None = None) -> tuple[Any, Any, Any]:
    ruleset = ruleset or wig()
    assert ruleset.llm is not None
    return ruleset, ruleset.llm.response, response_model(ruleset.llm.response, ruleset.fit_fields)


def test_schema_keys_in_ruleset_order() -> None:
    _, _, model = spec_and_model()
    schema = model.model_json_schema()
    assert schema["title"] == "FitOutput"
    assert list(schema["properties"]) == [
        "business_type", "market_positioning", "competitor_brands", "association",
        "competitor_site", "rationale",
    ]  # fmt: skip
    defs = schema["$defs"]
    assert defs["BusinessTypeField"]["properties"]["value"]["enum"][-2:] == ["other", "unknown"]
    assert defs["PositioningField"]["properties"]["value"]["enum"] == [
        "luxury_medical", "discount_budget", "neutral", "unknown",
    ]  # fmt: skip
    assert list(defs["AssociationField"]["properties"]) == [
        "is_member", "association_name", "confidence", "evidence",
    ]  # fmt: skip
    brand = defs["BrandField"]["properties"]["brand"]
    assert brand["description"] == "One of: Aderans, Ellen Wille, Jon Renau"
    assert (brand["title"], brand["type"]) == ("Brand", "string")
    assert schema["properties"]["competitor_brands"]["type"] == "array"
    assert schema["properties"]["rationale"]["type"] == "string"


def test_unknown_is_not_added_twice() -> None:
    data = wig_data()
    data["fit_fields"]["segment"]["values"].append("unknown")
    _, _, model = spec_and_model(Ruleset.model_validate(data))
    enum = model.model_json_schema()["$defs"]["PositioningField"]["properties"]["value"]["enum"]
    assert enum.count("unknown") == 1


def test_unknown_keys_and_wrong_values_are_rejected() -> None:
    _, _, model = spec_and_model()
    with pytest.raises(ValidationError):
        model.model_validate(ANSWER | {"extra": 1})
    with pytest.raises(ValidationError):
        model.model_validate(ANSWER | {"business_type": ANSWER["business_type"] | {"value": "spa"}})


def test_answers_for_the_verifiers() -> None:
    ruleset, spec, model = spec_and_model()
    parsed = to_answer(model.model_validate(ANSWER), spec, FitChecker(ruleset, "US").fields)
    fields = parsed.answer.fields
    assert fields["business_type"] == FieldAnswer(
        value="wig_specialist",
        confidence=0.9,
        evidence=(Evidence(quote="We fit human hair wigs.", url="https://shop.example/"),),
    )
    assert fields["segment"] == FieldAnswer(value="neutral", confidence=0.8)
    assert fields["competitor_brands"] == (
        FieldAnswer(
            value="Jon Renau",
            confidence=0.9,
            evidence=(Evidence(quote="Jon Renau wigs", url="https://shop.example/brands"),),
        ),
    )
    member = fields["association_member"]
    assert isinstance(member, FieldAnswer)
    assert (member.value, member.detail) == ("yes", "American Hair Loss Council")
    assert fields["competitor_site"] == FieldAnswer(value="no", confidence=0.9)
    assert parsed.extras == {"rationale": "A wig studio."}


def test_false_flag_is_the_second_value_and_empty_brand_is_kept() -> None:
    ruleset, spec, model = spec_and_model()
    answer = ANSWER | {
        "association": ANSWER["association"] | {"is_member": False, "association_name": None},
        "competitor_brands": [{"brand": "", "confidence": 0.5, "evidence": []}],
    }
    fields = to_answer(
        model.model_validate(answer), spec, FitChecker(ruleset, "US").fields
    ).answer.fields
    assert fields["association_member"] == FieldAnswer(value="no", confidence=0.9, evidence=(
        Evidence(quote="Member of the AHLC", url="https://shop.example/about"),
    ))  # fmt: skip
    assert fields["competitor_brands"] == (FieldAnswer(value="", confidence=0.5),)


def test_a_field_that_is_not_checked_is_kept_as_given() -> None:
    ruleset, spec, model = spec_and_model()
    fields = dict(FitChecker(ruleset, "US").fields)
    del fields["segment"]
    parsed = to_answer(model.model_validate(ANSWER), spec, fields)
    assert "segment" not in parsed.answer.fields
    assert parsed.extras["market_positioning"] == ANSWER["market_positioning"]


def test_an_object_without_field_or_flag_has_a_text_value() -> None:
    data = wig_data()
    data["llm"]["response"]["answers"].append({"key": "note", "object": "NoteField"})
    ruleset, spec, model = spec_and_model(Ruleset.model_validate(data))
    note = model.model_json_schema()["$defs"]["NoteField"]["properties"]["value"]
    assert note == {"title": "Value", "type": "string"}
    given = ANSWER | {"note": {"value": "x", "confidence": 1, "evidence": []}}
    parsed = to_answer(model.model_validate(given), spec, FitChecker(ruleset, "US").fields)
    assert parsed.extras["note"] == {"value": "x", "confidence": 1.0, "evidence": []}
