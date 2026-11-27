"""Fit exclusions: a verified fit value excludes the lead (R-08, the original system's R-21)."""

import pytest

from openleadscore.core import FitResult, FitStatus, Score
from openleadscore.scoring import Ruleset, ScoringError, score_lead
from support import AS_OF, event, lead, ok, unknown, wig, wig_data

WIG_SHOP = ok("business_type", "wig_specialist")


def score(*results: FitResult, exclusion_reason: str | None = None) -> Score:
    form = (event("wholesale_form", 3),)
    subject = lead(*results, events=form, exclusion_reason=exclusion_reason)
    return score_lead(subject, wig(), AS_OF)


def test_a_verified_competitor_site_is_excluded_as_competitor() -> None:
    result = score(WIG_SHOP, ok("competitor_site", "yes"))
    assert (result.label, result.exclusion_reason) == ("Excluded", "competitor")
    assert (result.total, result.fit, result.engagement, result.breakdown) == (0, 0, 0, ())


@pytest.mark.parametrize(
    "competitor_site",
    [
        ok("competitor_site", "no"),
        unknown("competitor_site"),
        unknown("competitor_site", FitStatus.ERROR),
    ],
    ids=["no", "unknown", "error"],
)
def test_no_or_unknown_competitor_site_is_scored(competitor_site: FitResult) -> None:
    result = score(WIG_SHOP, competitor_site)
    assert (result.label, result.exclusion_reason, result.total) == ("Warm", None, 25 + 30)


def test_a_missing_competitor_site_is_scored() -> None:
    assert score(WIG_SHOP).exclusion_reason is None


def test_the_leads_own_exclusion_wins() -> None:
    result = score(WIG_SHOP, ok("competitor_site", "yes"), exclusion_reason="internal")
    assert (result.label, result.exclusion_reason) == ("Excluded", "internal")


def test_competitor_site_gives_no_points() -> None:
    assert score(WIG_SHOP, ok("competitor_site", "no")).fit == score(WIG_SHOP).fit


def test_a_disabled_field_does_not_exclude() -> None:
    data = wig_data()
    data["fit_fields"]["competitor_site"]["enabled"] = False
    ruleset = Ruleset.model_validate(data)
    subject = lead(WIG_SHOP, ok("competitor_site", "yes"))
    assert score_lead(subject, ruleset, AS_OF).exclusion_reason is None


def test_the_first_matching_fit_exclusion_gives_the_reason() -> None:
    data = wig_data()
    data["fit_exclusions"] = [
        {"reason": "test", "when": {"field_in": {"business_type": ["other"]}}},
        {"reason": "competitor", "when": {"field_in": {"competitor_site": ["yes"]}}},
    ]
    ruleset = Ruleset.model_validate(data)
    both = lead(ok("business_type", "other"), ok("competitor_site", "yes"))
    only_site = lead(WIG_SHOP, ok("competitor_site", "yes"))
    assert score_lead(both, ruleset, AS_OF).exclusion_reason == "test"
    assert score_lead(only_site, ruleset, AS_OF).exclusion_reason == "competitor"


def test_an_undeclared_reason_cannot_reach_scoring() -> None:
    fake = wig().model_copy(update={"exclusions": ("internal",)})
    with pytest.raises(ScoringError, match="'competitor' is not declared"):
        score_lead(lead(ok("competitor_site", "yes")), fake, AS_OF)
