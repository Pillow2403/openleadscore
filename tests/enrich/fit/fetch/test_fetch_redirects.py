"""Redirect targets the fit fetch refuses (BL-033, R-09)."""

import pytest

from openleadscore.enrich.fit.fetch.redirects import PLATFORM, redirect_check
from openleadscore.scoring.ruleset import DomainExclusion
from support import wig

RULES = (
    DomainExclusion(reason="competitor", domains=("rival.example",)),
    DomainExclusion(reason="internal", domains=("instagram.com",)),
)


@pytest.mark.parametrize(
    ("target", "problem"),
    [
        ("new-home.example", None),
        ("rival.example", "redirect_to_competitor_site"),
        ("eu.rival.example", "redirect_to_competitor_site"),
        ("instagram.com", "redirect_to_internal_site"),  # ruleset rules come first
        ("m.facebook.com", PLATFORM),
        ("linktr.ee", PLATFORM),
        ("etsy.com", PLATFORM),
        ("gmail.com", PLATFORM),  # personal email provider
        ("rochester.rr.com", PLATFORM),
        ("10.0.0.7", PLATFORM),  # not a host name
        ("", PLATFORM),
    ],
)
def test_redirect_check(target: str, problem: str | None) -> None:
    assert redirect_check(RULES)(target) == problem


def test_the_wig_ruleset_refuses_a_redirect_to_a_subsidiary() -> None:
    check = redirect_check(wig().domain_exclusions)
    assert check("hairclub.com") == "redirect_to_competitor_site"
    assert check("uk.bosley.com") == "redirect_to_competitor_site"
    assert check("wig-outlet.example") is None
