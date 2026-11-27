"""competitor_site on the wig ruleset: the original system's `_flag` check and majority vote
(R-08)."""

import pytest

from fit_support import SHOP, answer, checker, fa, page
from openleadscore.core import FitStatus
from openleadscore.enrich.fit.answers import FieldAnswer, PageSignal
from openleadscore.enrich.fit.consensus import combine
from openleadscore.enrich.fit.verify import VerifiedAnswer

TEXT = "Example Hair is the official site of the manufacturer. We sell wigs to salons."
OWN = "Example Hair is the official site of the manufacturer."


def verify(site: FieldAnswer) -> VerifiedAnswer:
    return checker().verify(answer(competitor_site=site), page(TEXT))


def value(site: FieldAnswer) -> str:
    return str(verify(site).values["competitor_site"].value)


def test_yes_with_a_quote_on_the_page_is_kept_with_its_url() -> None:
    result = verify(fa("yes", OWN, path="/about"))
    assert result.values["competitor_site"].value == "yes"
    assert result.values["competitor_site"].urls == {"yes": SHOP + "/about"}
    assert result.rejections == ()


@pytest.mark.parametrize(
    ("site", "reason"),
    [
        (fa("yes", "Example Hair is our own affiliate."), "quote_not_found"),
        (fa("yes"), "quote_not_found"),
        (fa("yes", OWN, confidence=0.59), "low_confidence"),
        (fa("no", confidence=0.59), "low_confidence"),
        (fa("yes", OWN, confidence=1.01), "low_confidence"),
    ],
    ids=["quote_not_on_page", "no_quote", "low_confidence", "low_confidence_no", "above_one"],
)
def test_an_unchecked_answer_is_unknown(site: FieldAnswer, reason: str) -> None:
    result = verify(site)
    assert result.values["competitor_site"].value == "unknown"
    assert [(r.field, r.reason) for r in result.rejections] == [("competitor_site", reason)]


def test_no_needs_no_quote() -> None:
    assert value(fa("no", confidence=0.6)) == "no"


def test_a_logo_or_link_is_not_enough() -> None:
    signals = (PageSignal(kind="image", url=SHOP + "/", detail="alt: official manufacturer"),)
    result = checker().verify(
        answer(competitor_site=fa("yes", "official manufacturer")), page("Wigs.", signals=signals)
    )
    assert result.values["competitor_site"].value == "unknown"


def vote(*sites: FieldAnswer | None) -> str:
    runs = [None if s is None else verify(s) for s in sites]
    result = combine(runs, checker())
    assert result is not None
    return str(result.fields["competitor_site"].value)


YES, NO, UNCHECKED = fa("yes", OWN), fa("no"), fa("yes", "Example Hair is its affiliate.")


@pytest.mark.parametrize(
    ("sites", "voted"),
    [
        ((YES, YES, NO), "yes"),
        ((YES, YES, None), "yes"),
        ((YES, NO, NO), "no"),
        ((YES, UNCHECKED, NO), "unknown"),  # the hairclub.com run f97811f7: 1 of 3, no majority
        ((YES, None, None), "unknown"),
        ((UNCHECKED, UNCHECKED, YES), "unknown"),
    ],
)
def test_only_a_majority_of_planned_runs_counts(
    sites: tuple[FieldAnswer | None, ...], voted: str
) -> None:
    assert vote(*sites) == voted


def test_the_voted_result_is_ok_only_for_a_known_value() -> None:
    runs = [verify(YES), verify(YES), verify(NO)]
    result = combine(runs, checker())
    assert result is not None
    statuses = {r.field: r.status for r in result.fit_results()}
    assert statuses["competitor_site"] is FitStatus.OK
