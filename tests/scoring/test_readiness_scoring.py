"""Readiness in the scorer: points, exclusive groups, the cap, flags (ADR-0016, R-11)."""

from typing import Any

import pytest

from openleadscore.core import Contact, LeadScoringInput, ReadinessFacts, Score
from openleadscore.scoring import Ruleset, score_lead
from support import AS_OF, LEAD_ID, event, ok, wig_discovery

EMAIL = Contact(value="hello@wig-studio.example", source="osm")
PHONE = Contact(value="+1 401 555 0100", source="osm")
SHOP = ("https://wig-studio.example/shop",)
WIG_SHOP = ok("business_type", "wig_specialist")


def score(ruleset: Ruleset | None = None, **facts: Any) -> Score:
    subject = LeadScoringInput(
        lead_id=LEAD_ID,
        fit=(WIG_SHOP,),
        readiness=ReadinessFacts(**facts),
        events=(event("wholesale_form", 3),),  # never counted by a readiness ruleset
    )
    return score_lead(subject, ruleset or wig_discovery(), AS_OF)


def items(result: Score) -> list[tuple[str, int]]:
    return [(b.rule_id, b.points) for b in result.breakdown if b.rule_id.startswith("R-")]


def test_every_signal_with_its_points() -> None:
    result = score(shop_pages=SHOP, emails=(EMAIL,), location_count=3)
    assert items(result) == [("R-ONLINE-STORE", 8), ("R-EMAIL", 6), ("R-LOCATIONS", 6)]
    assert (result.fit, result.readiness, result.engagement, result.total) == (25, 20, 0, 45)
    assert result.label == "Warm" and result.flags == ()
    reasons = [b.reason for b in result.breakdown if b.rule_id.startswith("R-")]
    assert reasons == [
        "has_online_store: https://wig-studio.example/shop",
        "has_email: hello@wig-studio.example (osm)",
        "location_count_gte: 3 places",
    ]


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"emails": (EMAIL,), "phones": (PHONE,)}, [("R-EMAIL", 6)]),  # email, not both
        ({"phones": (PHONE,)}, [("R-PHONE", 3)]),  # phone only without an email
        ({"emails": (EMAIL,)}, [("R-EMAIL", 6)]),
        ({}, []),
    ],
)
def test_email_or_phone_counts_once(facts: dict[str, Any], expected: list[tuple[str, int]]) -> None:
    assert items(score(**facts)) == expected


def test_needs_contact_flags_but_never_excludes() -> None:
    result = score(shop_pages=SHOP)
    assert result.flags == ("needs_contact",)
    assert result.exclusion_reason is None and result.label == "Cold"
    assert score(phones=(PHONE,)).flags == ()


def test_an_excluded_lead_keeps_its_flags() -> None:
    subject = LeadScoringInput(lead_id=LEAD_ID, exclusion_reason="competitor")
    result = score_lead(subject, wig_discovery(), AS_OF)
    assert (result.label, result.total, result.flags) == ("Excluded", 0, ("needs_contact",))


def ruleset_with(readiness: dict[str, Any]) -> Ruleset:
    data = wig_discovery().model_dump(mode="json")
    data["readiness"] = readiness
    return Ruleset.model_validate(data)


def test_the_cap_cuts_the_last_items() -> None:
    capped = ruleset_with(
        {
            "max_points": 10,
            "signals": [
                {"id": "R-A", "type": "has_online_store", "points": 8},
                {"id": "R-B", "type": "has_email", "points": 6},
                {"id": "R-C", "type": "has_phone", "points": 3},
            ],
        }
    )
    result = score(capped, shop_pages=SHOP, emails=(EMAIL,), phones=(PHONE,))
    assert items(result) == [("R-A", 8), ("R-B", 2)]  # R-C gets 0 and is not listed
    assert result.readiness == 10


def test_a_group_tie_keeps_the_first_and_no_cap_means_the_sum() -> None:
    tied = ruleset_with(
        {
            "signals": [
                {"id": "R-B", "type": "has_email", "points": 5, "group": "contact"},
                {"id": "R-C", "type": "has_phone", "points": 5, "group": "contact"},
                {"id": "R-A", "type": "has_online_store", "points": 30},
            ]
        }
    )
    result = score(tied, shop_pages=SHOP, emails=(EMAIL,), phones=(PHONE,))
    assert items(result) == [("R-B", 5), ("R-A", 30)]
    assert (result.readiness, result.total, result.label) == (35, 60, "Hot")
