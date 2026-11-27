"""Domains from discovered places: skip reasons, dedupe with a stable key, place counts."""

import random

import pytest

from openleadscore.discovery.leads import INVALID_WEBSITE, NO_WEBSITE, domains, settle
from openleadscore.discovery.models import DiscoveredCompany
from openleadscore.normalize.domains import PERSONAL_EMAIL, PLATFORM


def place(number: int, website: str | None, kind: str = "node") -> DiscoveredCompany:
    return DiscoveredCompany(kind, number, website=website, country="United States")


@pytest.mark.parametrize(
    ("website", "domain", "reason"),
    [
        ("https://www.Wig-Studio.example/about", "wig-studio.example", None),
        ("wig-studio.example", "wig-studio.example", None),
        ("https://one.example;https://two.example", "one.example", None),  # OSM list: the first
        (None, None, NO_WEBSITE),
        ("https://www.facebook.com/wigstudio", None, PLATFORM),
        ("https://m.facebook.com/wigstudio", None, PLATFORM),
        ("HTTPS://LINKTR.EE/wigstudio", None, PLATFORM),
        ("http://gmail.com", None, PERSONAL_EMAIL),
        ("https://wig_studio.example", None, INVALID_WEBSITE),
        ("https://10.0.0.7/", None, INVALID_WEBSITE),
    ],
)
def test_the_domain_of_a_website(
    website: str | None, domain: str | None, reason: str | None
) -> None:
    (only,) = settle([place(1, website)])
    assert (only.domain, only.skip_reason) == (domain, reason)
    assert (only.is_key, only.location_count) == ((True, 1) if domain else (False, 0))


def test_places_of_one_domain_are_counted_and_the_smallest_id_is_the_key() -> None:
    companies = [
        place(30, "https://chain.example/store-30"),
        place(7, "https://www.chain.example/", kind="way"),
        place(7, "https://chain.example", kind="node"),
        place(12, "https://solo.example"),
        place(5, None),
        place(2, "https://facebook.com/x"),
    ]
    places = settle(companies)
    assert [(p.domain, p.company.element_type, p.company.element_id, p.is_key, p.location_count)
            for p in places] == [
        ("chain.example", "node", 7, True, 3),
        ("chain.example", "way", 7, False, 3),
        ("chain.example", "node", 30, False, 3),
        ("solo.example", "node", 12, True, 1),
        (None, "node", 2, False, 0),
        (None, "node", 5, False, 0),
    ]  # fmt: skip
    assert [p.domain for p in domains(places)] == ["chain.example", "solo.example"]
    for seed in range(20):  # the provider's order does not matter
        shuffled = companies[:]
        random.Random(seed).shuffle(shuffled)  # noqa: S311 - a repeatable order
        assert settle(shuffled) == places
