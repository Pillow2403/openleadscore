import pytest

from fit_support import SHOP, claim, ev, page, run, wig_verifier
from openleadscore.enrich.fit.answers import PageSignal
from openleadscore.enrich.fit.verifiers import Claim


def test_found_quote_naming_the_brand_passes() -> None:
    on = page("Home. We carry Jon Renau wigs.")
    step = run(
        wig_verifier("competitor_brands", "quote_in_page"),
        claim("Jon Renau", "we carry jon renau wigs"),
        on,
    )
    assert step is not None and step.reason is None
    assert step.claim.url == SHOP + "/"


@pytest.mark.parametrize("spelling", ["Ellen Wille", "Ellen-Wille", "ellen_willie", "ELLEN WILE"])
def test_brand_spellings(spelling: str) -> None:
    on = page(f"{spelling} wigs in stock")
    step = run(
        wig_verifier("competitor_brands", "quote_in_page"),
        claim("Ellen Wille", f"{spelling} wigs in stock"),
        on,
    )
    assert step is not None and step.reason is None


def test_found_quote_not_naming_the_brand_is_rejected() -> None:
    on = page("We carry the best wigs. Jon Renau.")
    step = run(
        wig_verifier("competitor_brands", "quote_in_page"),
        claim("Jon Renau", "we carry the best wigs"),
        on,
    )
    assert step is not None and step.reason == "quote_not_found"


def test_quote_missing_from_the_page_is_rejected() -> None:
    step = run(
        wig_verifier("competitor_brands", "quote_in_page"),
        claim("Aderans", "Aderans wigs"),
        page("Other text"),
    )
    assert step is not None
    assert (step.claim.value, step.reason) == ("unknown", "quote_not_found")


def test_association_yes_accepts_a_link_or_logo_signal() -> None:
    logo = PageSignal(kind="image", url=SHOP + "/about", detail="alt: Hair Loss Council member")
    yes = Claim("yes", 0.9, (ev("hair loss council member"),))
    step = run(
        wig_verifier("association_member", "quote_in_page"), yes, page("No text", signals=(logo,))
    )
    assert step is not None and step.reason is None
    assert step.claim.url == SHOP + "/about"


def test_association_yes_without_text_or_signal_is_rejected() -> None:
    step = run(
        wig_verifier("association_member", "quote_in_page"),
        claim("yes", "member of a council"),
        page("x"),
    )
    assert step is not None and step.reason == "quote_not_found"


def test_association_no_needs_no_quote() -> None:
    assert run(wig_verifier("association_member", "quote_in_page"), claim("no"), page("x")) is None


def test_found_quote_records_text_and_the_answer_detail() -> None:
    yes = Claim("yes", 0.9, (ev("proud member of the council"),), answer_detail="The Council")
    step = run(wig_verifier("association_member", "quote_in_page"), yes)
    assert step is not None
    assert (step.claim.kind, step.claim.detail) == ("text", "The Council")


@pytest.mark.parametrize("kind", ["link", "image"])
def test_signal_records_its_kind_and_the_answer_detail(kind: str) -> None:
    signal = PageSignal(kind=kind, url=SHOP + "/about", detail="https://council.example/")  # type: ignore[arg-type]
    yes = Claim("yes", 0.9, (ev("council.example"),), answer_detail="The Council")
    step = run(
        wig_verifier("association_member", "quote_in_page"), yes, page("x", signals=(signal,))
    )
    assert step is not None
    assert (step.claim.kind, step.claim.detail, step.claim.url) == (
        kind,
        "The Council",
        SHOP + "/about",
    )


def test_rejection_clears_the_recorded_evidence() -> None:
    yes = Claim("yes", 0.9, (ev("missing"),), url="u", answer_detail="X", kind="text", detail="X")
    step = run(wig_verifier("association_member", "quote_in_page"), yes, page("x"))
    assert step is not None
    assert (step.claim.url, step.claim.kind, step.claim.detail) == (None, None, None)
    assert step.claim.answer_detail == "X"
