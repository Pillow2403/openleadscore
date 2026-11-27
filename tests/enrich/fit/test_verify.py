"""The verify engine on the wig ruleset: field order, undeclared values, multi_enum, URLs."""

import pytest

from fit_support import SHOP, answer, checker, ev, fa, page
from openleadscore.enrich.fit.answers import FieldAnswer
from openleadscore.enrich.fit.verify import FitChecker
from openleadscore.scoring import Ruleset
from support import wig, wig_data

TEXT = (
    "Hair Studio Example. We are a wig specialist. We carry Jon Renau and Aderans wigs. "
    "Proud member of the Hair Loss Council. Human hair wigs from $1,450."
)


def verified(**fields: FieldAnswer | tuple[FieldAnswer, ...]) -> dict[str, object]:
    result = checker().verify(answer(**fields), page(TEXT))
    return {name: verdict.value for name, verdict in result.values.items()}


def test_a_clean_answer_passes_every_field() -> None:
    result = checker().verify(
        answer(
            business_type=fa("wig_specialist", "We are a wig specialist.", path="/about"),
            competitor_brands=(
                fa("Jon Renau", "We carry Jon Renau and Aderans wigs.", path="/brands"),
                fa("Aderans", "We carry Jon Renau and Aderans wigs.", path="/brands"),
            ),
            association_member=fa("yes", "Proud member of the Hair Loss Council."),
            segment=fa("luxury_medical", "Human hair wigs from $1,450."),
        ),
        page(TEXT),
    )
    assert {n: v.value for n, v in result.values.items()} == {
        "business_type": "wig_specialist",
        "competitor_brands": ("Jon Renau", "Aderans"),
        "association_member": "yes",
        "competitor_site": "unknown",
        "segment": "luxury_medical",
    }
    assert result.values["business_type"].urls == {"wig_specialist": SHOP + "/about"}
    assert result.values["competitor_brands"].urls == {
        "Jon Renau": SHOP + "/brands",
        "Aderans": SHOP + "/brands",
    }
    assert result.rejections == ()


def test_undeclared_values_are_rejected() -> None:
    result = checker().verify(
        answer(
            business_type=fa("nail_salon", "We are a wig specialist."),
            competitor_brands=(fa("Rene of Paris", "We carry Jon Renau and Aderans wigs."),),
        ),
        page(TEXT),
    )
    assert result.values["business_type"].value == "unknown"
    assert result.values["competitor_brands"].value == ()
    assert [(r.field, r.verifier, r.reason) for r in result.rejections] == [
        ("business_type", "allowed", "not_allowed"),
        ("competitor_brands", "allowed", "not_allowed"),
    ]


def test_missing_fields_are_unknown_and_the_segment_follows_the_business_type() -> None:
    assert verified(business_type=fa("barbershop", "We are a wig specialist.")) == {
        "business_type": "barbershop",
        "competitor_brands": (),
        "association_member": "unknown",
        "competitor_site": "unknown",
        "segment": "neutral",  # default_when_known: business type known, no positioning
    }


def test_later_fields_see_the_verified_value_of_earlier_ones() -> None:
    values = verified(
        business_type=fa("other", "We are a wig specialist."),
        segment=fa("luxury_medical", "Human hair wigs from $1,450."),
    )
    assert values["segment"] == "neutral"  # other_neutral


def test_low_confidence_business_type_does_not_trigger_the_segment_default() -> None:
    values = verified(business_type=fa("barbershop", "We are a wig specialist.", confidence=0.3))
    assert (values["business_type"], values["segment"]) == ("unknown", "unknown")


def test_neutral_without_evidence_skips_the_confidence_check() -> None:
    values = verified(
        business_type=fa("unknown"), segment=FieldAnswer(value="neutral", confidence=0.1)
    )
    assert values["segment"] == "neutral"


def test_a_brand_answered_twice_is_kept_once() -> None:
    twice = (
        fa("Aderans", "We carry Jon Renau and Aderans wigs."),
        fa("Aderans", "not on the page"),
    )
    result = checker().verify(answer(competitor_brands=twice), page(TEXT))
    assert result.values["competitor_brands"].value == ("Aderans",)
    assert [r.reason for r in result.rejections] == ["quote_not_found"]


def test_a_brand_with_a_wrong_quote_is_dropped() -> None:
    values = verified(competitor_brands=(fa("Ellen Wille", "We carry Ellen Wille wigs."),))
    assert values["competitor_brands"] == ()


def test_fields_from_other_sources_are_not_checked() -> None:
    assert "google_rating" not in checker().fields


def test_unknown_region_is_an_error() -> None:
    with pytest.raises(ValueError, match="region 'APAC' is not declared"):
        FitChecker(wig(), "APAC")


def test_multi_currency_region_without_currencies_is_an_error() -> None:
    broken = wig().model_copy(update={"currencies": None})  # bypasses validation on purpose
    with pytest.raises(ValueError, match="needs a 'currencies' section"):
        FitChecker(broken, "EU")


def test_kept_values_without_a_confirmed_quote_have_no_url() -> None:
    data = wig_data()
    data["fit_fields"]["competitor_brands"]["verifiers"] = [{"min_confidence": {"min": 0.6}}]
    del data["page_scan"]["mentions"]  # mentions use the quote_in_page name patterns
    lenient = FitChecker(Ruleset.model_validate(data), "US")
    result = lenient.verify(answer(competitor_brands=(fa("Aderans", "anything"),)), page(TEXT))
    assert result.values["competitor_brands"].value == ("Aderans",)
    assert result.values["competitor_brands"].urls == {}


def test_multi_enum_keeps_the_kind_and_detail_of_the_first_confirmed_item() -> None:
    renau = FieldAnswer(
        value="Jon Renau", confidence=0.9, evidence=(ev("we carry jon renau wigs"),), detail="d1"
    )
    again = FieldAnswer(
        value="Jon Renau", confidence=0.9, evidence=(ev("we carry jon renau wigs"),), detail="d2"
    )
    verdict = (
        checker()
        .verify(answer(competitor_brands=(renau, again)), page("We carry Jon Renau wigs."))
        .values["competitor_brands"]
    )
    assert (verdict.kinds, verdict.details) == ({"Jon Renau": "text"}, {"Jon Renau": "d1"})
