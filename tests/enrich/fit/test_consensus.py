"""Voting over three runs on the wig ruleset."""

from fit_support import SHOP, answer, checker, ev, fa, page
from openleadscore.core import FitStatus, Votes
from openleadscore.enrich.fit.answers import FieldAnswer
from openleadscore.enrich.fit.consensus import Consensus, combine
from openleadscore.enrich.fit.verify import VerifiedAnswer

TEXT = "We are a wig specialist. We cut hair. We carry Jon Renau and Aderans wigs. Lowest prices."


def run(**fields: FieldAnswer | tuple[FieldAnswer, ...]) -> VerifiedAnswer:
    return checker().verify(answer(**fields), page(TEXT))


def bt(value: str, path: str = "/") -> FieldAnswer:
    return fa(value, "We are a wig specialist.", path=path)


def voted(*runs: VerifiedAnswer | None) -> Consensus:
    result = combine(list(runs), checker())
    assert result is not None
    return result


def test_majority_wins_and_the_url_comes_from_the_first_agreeing_run() -> None:
    result = voted(
        run(business_type=bt("barbershop", "/a")),
        run(business_type=bt("wig_specialist", "/b")),
        run(business_type=bt("wig_specialist", "/c")),
    )
    vote = result.fields["business_type"]
    assert (vote.value, vote.agree, vote.has_majority, vote.unanimous) == (
        "wig_specialist",
        2,
        True,
        False,
    )
    assert vote.urls == {"wig_specialist": SHOP + "/b"}


def test_no_majority_is_unknown() -> None:
    result = voted(
        run(business_type=bt("barbershop")),
        run(business_type=bt("wig_specialist")),
        run(business_type=bt("other")),
    )
    vote = result.fields["business_type"]
    assert (vote.value, vote.has_majority) == ("unknown", False)


def test_failed_runs_count_against_every_value() -> None:
    result = voted(run(business_type=bt("barbershop")), None, None)
    assert result.fields["business_type"].value == "unknown"
    assert voted(run(business_type=bt("barbershop")), run(business_type=bt("barbershop")), None)


def test_all_runs_failed_gives_no_consensus() -> None:
    assert combine([None, None, None], checker()) is None


def test_segment_without_majority_becomes_neutral_when_business_type_is_known() -> None:
    # Segments: discount, neutral (no concrete luxury sign), unknown (no business type in run 3).
    result = voted(
        run(business_type=bt("barbershop"), segment=fa("discount_budget", "Lowest prices.")),
        run(business_type=bt("barbershop"), segment=fa("luxury_medical", "We cut hair.")),
        run(business_type=fa("unknown"), segment=fa("unknown")),
    )
    assert [result.fields[f].value for f in ("business_type", "segment")] == [
        "barbershop",
        "neutral",
    ]
    assert not result.fields["segment"].has_majority


def test_brands_need_a_majority_each() -> None:
    jon = fa("Jon Renau", "We carry Jon Renau and Aderans wigs.")
    aderans = fa("Aderans", "We carry Jon Renau and Aderans wigs.")
    result = voted(
        run(competitor_brands=(jon, aderans)),
        run(competitor_brands=(aderans,)),
        run(competitor_brands=()),
    )
    vote = result.fields["competitor_brands"]
    assert (vote.value, vote.agree) == (("Aderans",), 1)


def test_rejections_are_numbered_by_run() -> None:
    result = voted(run(), run(business_type=fa("barbershop", confidence=0.9)), run())
    assert [(n, r.field, r.reason) for n, r in result.rejections] == [
        (2, "business_type", "no_evidence")
    ]


def test_fit_results() -> None:
    result = voted(
        run(business_type=bt("wig_specialist")),
        run(business_type=bt("wig_specialist")),
        run(business_type=bt("wig_specialist")),
    )
    by_field = {r.field: r for r in result.fit_results()}
    assert by_field["business_type"].value == "wig_specialist"
    assert by_field["business_type"].votes == Votes(agree=3, runs=3)
    assert by_field["business_type"].evidence_urls == {"wig_specialist": SHOP + "/"}
    assert by_field["association_member"].status is FitStatus.UNKNOWN
    assert by_field["competitor_brands"].value == ()


def member(name: str | None, quote: str = "We cut hair.") -> FieldAnswer:
    return FieldAnswer(value="yes", confidence=0.9, evidence=(ev(quote),), detail=name)


def test_association_name_and_kind_come_from_the_first_agreeing_run() -> None:
    result = voted(
        run(association_member=fa("no")),
        run(association_member=member("First Council")),
        run(association_member=member("Second Council")),
    )
    vote = result.fields["association_member"]
    assert vote.value == "yes"
    assert (vote.kinds, vote.details) == ({"yes": "text"}, {"yes": "First Council"})
    by_field = {r.field: r for r in result.fit_results()}
    assert by_field["association_member"].evidence_kinds == {"yes": "text"}
    assert by_field["association_member"].details == {"yes": "First Council"}


def test_no_detail_when_the_value_is_not_confirmed_on_the_page() -> None:
    result = voted(
        *(run(association_member=FieldAnswer(value="no", confidence=0.9, detail="X")),) * 3
    )
    vote = result.fields["association_member"]
    assert (vote.value, vote.kinds, vote.details) == ("no", {}, {})


def test_an_empty_answer_detail_is_kept() -> None:
    result = voted(*(run(association_member=member("")),) * 2, None)
    assert result.fields["association_member"].details == {"yes": ""}


def test_brand_kinds_come_from_the_first_run_naming_the_brand() -> None:
    renau = fa("Jon Renau", "We carry Jon Renau and Aderans wigs.")
    result = voted(
        run(competitor_brands=()), run(competitor_brands=(renau,)), run(competitor_brands=(renau,))
    )
    vote = result.fields["competitor_brands"]
    assert (vote.value, vote.kinds, vote.details) == (("Jon Renau",), {"Jon Renau": "text"}, {})
