"""R-48: a brand counts only when its wigs or toppers are sold. One case per language."""

import pytest

from fit_support import claim, run, wig_verifier


def check(quote: str, region: str = "US") -> str | None:
    """The rejection reason, or None when the quote shows a sale."""
    step = run(wig_verifier("competitor_brands", "brand_sold", region), claim("Ellen Wille", quote))
    assert step is not None
    return step.reason


@pytest.mark.parametrize(
    "quote",
    [
        "We carry Ellen Wille wigs and toppers.",
        "Authorized Ellen Wille retailer.",
        "We are certified Ellen Wille stylists and carry the full collection.",
        "Ellen Wille wig care spray and Ellen Wille wigs.",
        "Ellen Wille",  # a bare mention is neither training nor care: left to the quote check
    ],
)
def test_selling_quotes_pass(quote: str) -> None:
    assert check(quote) is None


@pytest.mark.parametrize(
    "quote",
    [
        "Certified Ellen Wille stylist.",
        "Ellen Wille training course for stylists.",
        "Ellen Wille shampoo and conditioner.",
        "Ellen Wille wig care spray.",  # "wig care" is not a wig product
        "Ellen Wille brushes, combs and stands.",
    ],
)
def test_training_care_and_accessory_quotes_are_rejected(quote: str) -> None:
    assert check(quote) == "not_sold"


@pytest.mark.parametrize(
    ("sold", "not_sold"),
    [
        ("Wir führen Perücken von Ellen Wille.", "Ellen Wille Pflegeshampoo und Bürste."),
        ("Nous proposons les perruques Ellen Wille.", "Ellen Wille soins et brosses."),
        ("Collezione di parrucche Ellen Wille.", "Ellen Wille balsamo e spazzole."),
        ("Vendemos pelucas Ellen Wille.", "Champú y cepillos Ellen Wille."),
        ("Wij verkopen pruiken van Ellen Wille.", "Ellen Wille verzorging en borstels."),
        ("Oferujemy peruki Ellen Wille.", "Szampon i szczotki Ellen Wille."),
    ],
    ids=["de", "fr", "it", "es", "nl", "pl"],
)
def test_european_languages(sold: str, not_sold: str) -> None:
    assert check(sold, "EU") is None
    assert check(not_sold, "EU") == "not_sold"


@pytest.mark.parametrize(
    "quote",
    ["Zertifizierte Ellen Wille Schulung.", "Ellen Wille certificazione e corsi."],
    ids=["de", "it"],
)
def test_european_training_words(quote: str) -> None:
    assert check(quote, "EU") == "not_sold"
    assert check(quote, "US") is None  # US region knows English words only


def test_care_quotes_are_dropped_when_another_quote_shows_a_sale() -> None:
    mixed = claim("Ellen Wille", "Ellen Wille shampoo.", "We carry Ellen Wille wigs.")
    step = run(wig_verifier("competitor_brands", "brand_sold"), mixed)
    assert step is not None and step.reason is None
    assert [e.quote for e in step.claim.evidence] == ["We carry Ellen Wille wigs."]


def test_unknown_is_left_alone() -> None:
    assert run(wig_verifier("competitor_brands", "brand_sold"), claim("unknown", "shampoo")) is None
