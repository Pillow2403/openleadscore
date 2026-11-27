"""Ruleset validation of verifiers, keywords, regions and currencies."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from openleadscore.enrich.fit.config import VerifierCall
from openleadscore.scoring import Ruleset
from support import wig_data

Data = dict[str, Any]


def segment_verifiers(d: Data) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = d["fit_fields"]["segment"]["verifiers"]
    return found


def verifier_params(d: Data, field: str, name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(v[name] for v in d["fit_fields"][field]["verifiers"] if name in v)
    return found


CASES: list[tuple[str, Callable[[Data], None], str]] = [
    (
        "unknown verifier",
        lambda d: segment_verifiers(d).append({"no_such_check": {}}),
        "verifier 'no_such_check' does not exist",
    ),
    (
        "two verifiers in one item",
        lambda d: segment_verifiers(d).append({"min_confidence": {"min": 0.5}, "x": {}}),
        "write each verifier as {verifier_name: {params}}",
    ),
    (
        "param of the wrong type",
        lambda d: verifier_params(d, "segment", "luxury_medical_evidence").update(min_price="high"),
        "verifier 'luxury_medical_evidence': min_price: Input should be a valid integer",
    ),
    (
        "unknown param",
        lambda d: verifier_params(d, "business_type", "min_confidence").update(max=1),
        "verifier 'min_confidence': max: Extra inputs are not permitted",
    ),
    (
        "confidence out of range",
        lambda d: verifier_params(d, "business_type", "min_confidence").update(min=1.5),
        "min: Input should be less than or equal to 1",
    ),
    (
        "missing keywords_ref",
        lambda d: verifier_params(d, "segment", "reject_seasonal_sale").update(sale_ref="promo"),
        "keywords_ref 'promo' is not defined in 'keywords'",
    ),
    (
        "keyword set removed",
        lambda d: d["keywords"].pop("medical_words"),
        "keywords_ref 'medical_words' is not defined",
    ),
    (
        "invalid keyword regex",
        lambda d: d["keywords"]["sale_words"].append({"lang": "en", "pattern": "(sale"}),
        "invalid regular expression '(sale'",
    ),
    (
        "keyword entry without a language",
        lambda d: d["keywords"]["sale_words"].append({"pattern": "sale"}),
        "lang",
    ),
    (
        "empty keyword set",
        lambda d: d["keywords"].update(sale_words=[]),
        "keyword set 'sale_words' is empty",
    ),
    (
        "undeclared value in a verifier",
        lambda d: verifier_params(d, "segment", "other_neutral").update(set_to="calm"),
        "values ['calm'] are not declared for field 'segment'",
    ),
    (
        "condition field declared later",
        lambda d: verifier_params(d, "segment", "other_neutral").update(field="google_rating"),
        "field 'google_rating' must be declared before 'segment'",
    ),
    (
        "condition field not an enum",
        lambda d: verifier_params(d, "segment", "default_when_known").update(
            field="competitor_brands"
        ),
        "field 'competitor_brands' must be an enum",
    ),
    (
        "brand without a name pattern",
        lambda d: verifier_params(d, "competitor_brands", "quote_in_page")["name_patterns"].pop(
            "Aderans"
        ),
        "name_patterns has no pattern for ['Aderans']",
    ),
    (
        "invalid name pattern",
        lambda d: verifier_params(d, "competitor_brands", "quote_in_page")["name_patterns"].update(
            Aderans="(aderans"
        ),
        "invalid regular expression '(aderans'",
    ),
    (
        "verifier on a non-LLM field",
        lambda d: d["fit_fields"]["google_rating"].update(verifiers=[{"require_evidence": {}}]),
        "verifiers apply only to fields the LLM answers",
    ),
    (
        "no region",
        lambda d: d.update(regions={}),
        "must declare at least one region",
    ),
    (
        "multi_currency without currencies",
        lambda d: d.pop("currencies"),
        "'multi_currency' prices need a 'currencies' section",
    ),
    (
        "unknown price reader",
        lambda d: d["regions"]["US"].update(prices="yen_only"),
        "Input should be 'us_dollar' or 'multi_currency'",
    ),
    (
        "currencies without USD",
        lambda d: d["currencies"]["per_eur"].pop("USD"),
        "per_eur must include USD",
    ),
    (
        "currency words without a rate",
        lambda d: d["currencies"]["words"].update(JPY=["yen"]),
        "words for currencies without a rate: ['JPY']",
    ),
]


@pytest.mark.parametrize(("change", "message"), [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_invalid_fit_config_is_rejected(change: Callable[[Data], None], message: str) -> None:
    data = wig_data()
    change(data)
    with pytest.raises(ValidationError) as excinfo:
        Ruleset.model_validate(data)
    assert message in str(excinfo.value)


def test_a_verifier_without_params_may_be_written_bare() -> None:
    data = wig_data()
    data["fit_fields"]["business_type"]["verifiers"][1] = {"require_evidence": None}
    assert Ruleset.model_validate(data).fit_fields["business_type"].verifiers[1].params == {}


def test_the_example_declares_keywords_in_seven_languages() -> None:
    data = wig_data()
    languages: set[str] = set()
    for entries in data["keywords"].values():
        for entry in entries:
            lang = entry["lang"]
            languages |= {lang} if isinstance(lang, str) else set(lang)
    assert languages == {"en", "de", "fr", "it", "es", "nl", "pl"}


def test_a_verifier_call_round_trips_through_its_dump() -> None:
    call = VerifierCall.model_validate({"min_confidence": {"min": 0.6}})
    assert VerifierCall.model_validate(call.model_dump()) == call
