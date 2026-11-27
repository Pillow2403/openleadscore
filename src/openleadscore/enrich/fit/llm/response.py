"""The structured-output model built from the ruleset's answer shape, and its conversion to answers.

The model is a Pydantic class, created at run time, that the provider SDK turns into a strict JSON
schema and uses to parse the reply. Generic descriptions (confidence, evidence) are code; field
names, values and industry wording come from the ruleset.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, create_model

from openleadscore.enrich.fit import answers
from openleadscore.enrich.fit.answers import UNKNOWN, FieldAnswer, LlmAnswer
from openleadscore.enrich.fit.llm.config import LlmAnswerSpec, LlmResponseSpec
from openleadscore.scoring.ruleset import FieldType, FitField

CONFIDENCE = "Confidence from 0 to 1"


class AnswerModel(BaseModel):
    """Base of every structured-output class: unknown keys are an error."""

    model_config = ConfigDict(extra="forbid")


class Evidence(AnswerModel):
    quote: str = Field(description="Exact sentence copied verbatim from the page content")
    url: str = Field(description="URL of the page the quote comes from")


def response_model(spec: LlmResponseSpec, fields: Mapping[str, FitField]) -> type[AnswerModel]:
    """The class the model's JSON answer must match, keys in ruleset order."""
    keys = {answer.key: _key_type(answer, fields) for answer in spec.answers}
    return create_model(spec.name, __base__=AnswerModel, **keys)  # type: ignore[call-overload,no-any-return]


def _key_type(answer: LlmAnswerSpec, fields: Mapping[str, FitField]) -> tuple[Any, Any]:
    if answer.object is None:
        return str, Field(description=answer.description)
    field = fields[answer.field] if answer.field else None
    item = _object(answer.object, answer, field)
    if field is not None and field.type is FieldType.MULTI_ENUM:
        return list[item], Field(description=answer.description)  # type: ignore[valid-type]
    return item, Field(description=answer.description)


def _object(name: str, answer: LlmAnswerSpec, field: FitField | None) -> type[AnswerModel]:
    keys: dict[str, Any] = {}
    if answer.flag_key:
        keys[answer.flag_key] = (bool, Field(description=answer.flag_description))
    else:
        keys[answer.value_key] = (_value_type(field), Field(description=answer.value_description))
    if answer.detail_key:
        keys[answer.detail_key] = (str | None, Field())
    keys["confidence"] = (float, Field(description=CONFIDENCE))
    keys["evidence"] = (list[Evidence], Field())
    return create_model(name, __base__=AnswerModel, **keys)


def _value_type(field: FitField | None) -> Any:
    """An enum field offers its values and `unknown`; other values are free text."""
    if field is None or field.type is not FieldType.ENUM:
        return str
    values = tuple(field.values or ())
    return Literal[(*values, UNKNOWN) if UNKNOWN not in values else values]


@dataclass(frozen=True)
class ParsedAnswer:
    """One run's answer: field answers to check, and the keys kept as given (`extras`)."""

    answer: LlmAnswer
    extras: dict[str, JsonValue]


def to_answer(
    parsed: BaseModel, spec: LlmResponseSpec, fields: Mapping[str, FitField]
) -> ParsedAnswer:
    """Field answers in the form the verifiers read; a boolean flag becomes the field's value.

    `fields` are the fields to check (`FitChecker.fields`); keys of other fields are kept as given.
    """
    given: dict[str, FieldAnswer | tuple[FieldAnswer, ...]] = {}
    extras: dict[str, JsonValue] = {}
    for answer in spec.answers:
        raw = getattr(parsed, answer.key)
        if answer.field is None or answer.field not in fields:
            extras[answer.key] = raw.model_dump(mode="json") if isinstance(raw, BaseModel) else raw
            continue
        field = fields[answer.field]
        if field.type is FieldType.MULTI_ENUM:
            given[answer.field] = tuple(_field_answer(answer, field, item) for item in raw)
        else:
            given[answer.field] = _field_answer(answer, field, raw)
    return ParsedAnswer(LlmAnswer(fields=given), extras)


def _field_answer(answer: LlmAnswerSpec, field: FitField, raw: Any) -> FieldAnswer:
    if answer.flag_key:
        yes, no = field.values or ("", "")
        value = yes if getattr(raw, answer.flag_key) else no
    else:
        value = getattr(raw, answer.value_key)
    return FieldAnswer(
        value=value,
        confidence=raw.confidence,
        evidence=tuple(answers.Evidence(quote=e.quote, url=e.url) for e in raw.evidence),
        detail=getattr(raw, answer.detail_key) if answer.detail_key else None,
    )
