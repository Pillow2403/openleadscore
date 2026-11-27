"""Every rule of the wig_wholesale ruleset, its thresholds and the label order.

Expected values come from the original production rules (docs/rule_changes.md R-01).
"""

from datetime import timedelta

import pytest

from openleadscore.core import Event, FitResult, FitStatus, LeadScoringInput, Score
from openleadscore.scoring import ScoringError, ruleset_version, score_lead, score_leads
from support import AS_OF, LEAD_ID, event, lead, ok, unknown, wig, wig_with_rating


def score(subject: LeadScoringInput) -> Score:
    return score_lead(subject, wig(), AS_OF)


def fit_only(*results: FitResult) -> int:
    return score(lead(*results)).fit


# F-TYPE -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("business_type", "points"),
    [
        ("wig_specialist", 25),
        ("full_service_salon", 10),
        ("barbershop", 10),
        ("beauty_supply", 10),
        ("hair_loss_clinic", 10),
        ("mens_hair_system", 0),
        ("other", 0),
    ],
)
def test_business_type_points(business_type: str, points: int) -> None:
    assert fit_only(ok("business_type", business_type)) == points


def test_unknown_business_type_gives_no_points() -> None:
    assert fit_only(unknown("business_type")) == 0


# F-BRAND ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("brands", "points"),
    [
        ((), 0),
        (("Aderans",), 15),
        (("Aderans", "Jon Renau"), 25),
        (("Aderans", "Ellen Wille", "Jon Renau"), 25),
    ],
)
def test_competitor_brand_count_points(brands: tuple[str, ...], points: int) -> None:
    assert fit_only(ok("competitor_brands", brands)) == points


def test_unlisted_brands_are_not_counted() -> None:
    assert fit_only(ok("competitor_brands", ("Brand Not Listed",))) == 0
    assert fit_only(ok("competitor_brands", ("Brand Not Listed", "Ellen Wille"))) == 15


# F-ASSOC ------------------------------------------------------------------------------------


def test_association_member_gives_20_once() -> None:
    # A shop in two associations is still `association_member = yes`: +20, not +40.
    assert fit_only(ok("association_member", "yes")) == 20


@pytest.mark.parametrize("result", [ok("association_member", "no"), unknown("association_member")])
def test_no_or_unknown_association_gives_nothing(result: FitResult) -> None:
    assert fit_only(result) == 0


# F-RATING -----------------------------------------------------------------------------------


def test_rating_is_ignored_while_disabled() -> None:
    assert fit_only(ok("google_rating", 5.0)) == 0


@pytest.mark.parametrize(("rating", "points"), [(4.4, 0), (4.5, 0), (4.51, 10), (5.0, 10)])
def test_rating_must_be_strictly_above_4_5_when_enabled(rating: float, points: int) -> None:
    result = score_lead(lead(ok("google_rating", rating)), wig_with_rating(), AS_OF)
    assert result.fit == points


# F-SEGMENT ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("segment", "points"), [("luxury_medical", 10), ("discount_budget", -15), ("neutral", 0)]
)
def test_segment_points(segment: str, points: int) -> None:
    assert fit_only(ok("segment", segment)) == points


def test_segment_counts_for_other_business_type_at_scoring_level() -> None:
    # "other => neutral" is a fit-stage rule; the scorer applies the segment value it receives.
    assert fit_only(ok("business_type", "other"), ok("segment", "discount_budget")) == -15


def test_maximum_fit_is_80_without_rating_and_90_with_rating() -> None:
    best = (
        ok("business_type", "wig_specialist"),
        ok("competitor_brands", ("Aderans", "Ellen Wille")),
        ok("association_member", "yes"),
        ok("segment", "luxury_medical"),
        ok("google_rating", 4.9),
    )
    assert score(lead(*best)).fit == 80
    assert score_lead(lead(*best), wig_with_rating(), AS_OF).fit == 90


# Engagement ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("event_type", "points"),
    [
        ("wholesale_form", 30),
        ("pricing_page", 20),
        ("catalog_download", 15),
        ("email_click", 10),
        ("email_open", 5),
    ],
)
def test_engagement_points_per_type(event_type: str, points: int) -> None:
    assert score(lead(events=(event(event_type, 1),))).engagement == points


def test_each_type_counts_once() -> None:
    clicks = tuple(event("email_click", days) for days in (1, 2, 3))
    assert score(lead(events=clicks)).engagement == 10


def test_all_types_together() -> None:
    types = ("wholesale_form", "pricing_page", "catalog_download", "email_click", "email_open")
    assert score(lead(events=tuple(event(t, 5) for t in types))).engagement == 80


def test_window_includes_the_90_day_mark() -> None:
    assert score(lead(events=(event("email_click", 90),))).engagement == 10


def test_window_excludes_anything_older_than_90_days() -> None:
    just_outside = Event(
        lead_id=LEAD_ID,
        type="email_click",
        occurred_at=AS_OF - timedelta(days=90, microseconds=1),
    )
    assert score(lead(events=(just_outside,))).engagement == 0


def test_event_exactly_at_as_of_counts() -> None:
    assert score(lead(events=(event("email_open", 0),))).engagement == 5


def test_event_one_second_after_as_of_does_not_count() -> None:
    one_second_later = Event(
        lead_id=LEAD_ID, type="email_open", occurred_at=AS_OF + timedelta(seconds=1)
    )
    assert score(lead(events=(one_second_later,))).engagement == 0


def test_events_after_as_of_do_not_count() -> None:
    assert score(lead(events=(event("wholesale_form", -2),))).engagement == 0


def test_undated_events_count() -> None:
    assert score(lead(events=(event("catalog_download", None),))).engagement == 15


def test_unknown_event_types_are_ignored() -> None:
    assert score(lead(events=(event("webinar_signup", 1),))).engagement == 0


# Score bounds -------------------------------------------------------------------------------


def test_total_is_capped_at_100_but_parts_are_not() -> None:
    subject = lead(
        ok("business_type", "wig_specialist"),
        ok("competitor_brands", ("Aderans", "Ellen Wille")),
        ok("association_member", "yes"),
        ok("segment", "luxury_medical"),
        events=(event("wholesale_form", 1), event("pricing_page", 1)),
    )
    result = score(subject)
    assert (result.fit, result.engagement, result.total) == (80, 50, 100)


def test_total_never_goes_below_0() -> None:
    result = score(lead(ok("business_type", "other"), ok("segment", "discount_budget")))
    assert (result.fit, result.total, result.label) == (-15, 0, "Cold")


# Labels -------------------------------------------------------------------------------------


def hair_lead_with_total(total: int) -> LeadScoringInput:
    """wig_specialist (25) plus engagement events adding up to `total`."""
    combos = {
        35: ("email_click",),
        40: ("catalog_download",),
        55: ("wholesale_form",),
        60: ("wholesale_form", "email_open"),
    }
    return lead(
        ok("business_type", "wig_specialist"), events=tuple(event(t, 1) for t in combos[total])
    )


@pytest.mark.parametrize(
    ("total", "label"), [(35, "Cold"), (40, "Warm"), (55, "Warm"), (60, "Hot")]
)
def test_label_thresholds(total: int, label: str) -> None:
    result = score(hair_lead_with_total(total))
    assert (result.total, result.label) == (total, label)


@pytest.mark.parametrize(
    "business_type",
    ["wig_specialist", "full_service_salon", "barbershop", "beauty_supply", "hair_loss_clinic"],
)
def test_hair_businesses_can_be_hot(business_type: str) -> None:
    events = (event("wholesale_form", 1), event("pricing_page", 1), event("catalog_download", 1))
    assert score(lead(ok("business_type", business_type), events=events)).label == "Hot"


@pytest.mark.parametrize("business_type", ["mens_hair_system", "other"])
def test_non_hair_businesses_at_60_or_more_are_warm(business_type: str) -> None:
    events = (event("wholesale_form", 1), event("pricing_page", 1), event("catalog_download", 1))
    result = score(lead(ok("business_type", business_type), events=events))
    assert (result.total, result.label) == (65, "Warm")


@pytest.mark.parametrize(
    "business_type_result",
    [
        None,
        unknown("business_type"),
        unknown("business_type", FitStatus.REJECTED),
        unknown("business_type", FitStatus.ERROR),
    ],
)
def test_unknown_business_type_needs_review_even_with_a_high_score(
    business_type_result: FitResult | None,
) -> None:
    fit = [ok("competitor_brands", ("Aderans", "Jon Renau")), ok("association_member", "yes")]
    if business_type_result is not None:
        fit.append(business_type_result)
    result = score(lead(*fit, events=(event("wholesale_form", 1),)))
    assert (result.total, result.label) == (75, "Needs Review")


def test_excluded_comes_before_needs_review_and_scores_zero() -> None:
    subject = lead(
        ok("competitor_brands", ("Aderans",)),
        events=(event("wholesale_form", 1),),
        exclusion_reason="duplicate",
    )
    result = score(subject)
    assert (result.total, result.fit, result.engagement) == (0, 0, 0)
    assert (result.label, result.exclusion_reason, result.breakdown) == (
        "Excluded",
        "duplicate",
        (),
    )


@pytest.mark.parametrize("reason", list(wig().exclusions))
def test_every_declared_exclusion_is_excluded(reason: str) -> None:
    assert score(lead(ok("business_type", "wig_specialist"), exclusion_reason=reason)).label == (
        "Excluded"
    )


def test_undeclared_exclusion_reason_is_an_error() -> None:
    with pytest.raises(ScoringError, match="not declared"):
        score(lead(exclusion_reason="unsubscribed"))


# Score metadata -----------------------------------------------------------------------------


def test_breakdown_lists_every_rule_that_gave_points() -> None:
    subject = lead(
        ok("business_type", "full_service_salon"),
        ok("competitor_brands", ("Jon Renau",)),
        ok("segment", "discount_budget"),
        events=(event("email_click", 3),),
    )
    result = score(subject)
    assert [(item.rule_id, item.points) for item in result.breakdown] == [
        ("F-TYPE", 10),
        ("F-BRAND", 15),
        ("F-SEGMENT", -15),
        ("E-EMAIL-CLICK", 10),
    ]
    assert result.total == sum(item.points for item in result.breakdown) == 20


def test_score_carries_ruleset_version_and_lead_id() -> None:
    result = score(lead())
    assert result.ruleset_version == ruleset_version(wig())
    assert result.lead_id == LEAD_ID


def test_score_leads_matches_score_lead() -> None:
    subjects = [hair_lead_with_total(total) for total in (35, 40, 60)]
    assert score_leads(subjects, wig(), AS_OF) == [score(s) for s in subjects]


def test_as_of_must_be_timezone_aware() -> None:
    with pytest.raises(ScoringError, match="timezone-aware"):
        score_lead(lead(), wig(), AS_OF.replace(tzinfo=None))
