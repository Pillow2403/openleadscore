"""R-49, R-50: luxury_medical needs a price from 1200 USD or a concrete medical sign."""

import pytest

from fit_support import claim, outcome, page, wig_verifier


def segment_after(*quotes: str, region: str = "US", on_page: tuple[str, ...] | None = None) -> str:
    v = wig_verifier("segment", "luxury_medical_evidence", region)
    on = page(*(on_page if on_page is not None else quotes))
    return outcome(v, claim("luxury_medical", *quotes), on)


@pytest.mark.parametrize(
    ("quote", "value"),
    [
        ("Human hair wigs from $1,200.", "luxury_medical"),  # threshold is inclusive
        ("Human hair wigs from $1,199.", "neutral"),
        ("Custom pieces at 1,500 USD.", "luxury_medical"),  # any price, no product word needed
        ("Luxury salon experience.", "neutral"),  # generic advertising
    ],
)
def test_price_threshold(quote: str, value: str) -> None:
    assert segment_after(quote) == value


def test_prices_count_per_quote_and_only_when_found_on_the_page() -> None:
    assert segment_after("Wigs from $1,500.", on_page=("Wigs from $900.",)) == "neutral"
    assert segment_after("Wigs from $900.", "Toppers from $1,250.") == "luxury_medical"


@pytest.mark.parametrize(
    ("quotes", "value"),
    [
        (("A doctor's prescription is welcome.",), "luxury_medical"),
        (("We partner with the regional oncology center.",), "luxury_medical"),
        (("We accept insurance.",), "luxury_medical"),
        (("Cranial prosthesis covered by Medicare.",), "luxury_medical"),
        (("We are an approved provider for insurance.",), "luxury_medical"),
        (("Ask us about insurance.",), "neutral"),  # insurance without a concrete action
        (
            ("Insurance questions?", "We file the claims for you."),
            "luxury_medical",
        ),  # across quotes
    ],
)
def test_medical_signs(quotes: tuple[str, ...], value: str) -> None:
    assert segment_after(*quotes) == value


@pytest.mark.parametrize(
    ("medical", "insurance"),
    [
        ("Mit ärztlicher Verordnung.", "Zuschuss der Krankenkasse."),
        ("Sur ordonnance médicale.", "Remboursement par la sécurité sociale."),
        ("Con prescrizione medica.", "Rimborso dal servizio sanitario."),
        ("Con receta médica.", "Reembolso de la seguridad social."),
        ("Met doktersrecept.", "Vergoeding door de zorgverzekeraar."),
        ("Na receptę od lekarza.", "Refundacja z NFZ."),
    ],
    ids=["de", "fr", "it", "es", "nl", "pl"],
)
def test_european_languages(medical: str, insurance: str) -> None:
    assert segment_after(medical, region="EU") == "luxury_medical"
    assert segment_after(insurance, region="EU") == "luxury_medical"
    assert segment_after(insurance, region="US") == "neutral"


@pytest.mark.parametrize(
    ("quote", "value"),
    [("Perücken ab 1.075 €.", "luxury_medical"), ("Perücken ab 1.074 €.", "neutral")],
)
def test_european_prices_are_converted(quote: str, value: str) -> None:
    assert segment_after(quote, region="EU") == value


def test_other_values_are_not_checked() -> None:
    v = wig_verifier("segment", "luxury_medical_evidence")
    assert outcome(v, claim("discount_budget", "cheap"), page("x")) == "discount_budget"
