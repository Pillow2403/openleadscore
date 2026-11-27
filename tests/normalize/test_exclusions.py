"""Domain exclusions of a ruleset (R-09): exact domain or subdomain, first rule wins."""

import pytest

from openleadscore.normalize.exclusions import domain_exclusion
from openleadscore.scoring.ruleset import DomainExclusion
from support import wig

RULES = (
    DomainExclusion(reason="internal", domains=("own-company.example",)),
    DomainExclusion(reason="competitor", domains=("rival.example", "own-company.example.org")),
)


@pytest.mark.parametrize(
    ("domains", "reason"),
    [
        (("rival.example",), "competitor"),
        (("shop.rival.example",), "competitor"),
        (("www.rival.example",), "competitor"),
        (("notrival.example",), None),
        (("rival.example.org",), None),
        (("rival.examples",), None),
        (("shop.example", "rival.example"), "competitor"),  # any of the lead's domains
        (("rival.example", "own-company.example"), "internal"),  # rule order, not domain order
        ((), None),
        (("",), None),
    ],
)
def test_domain_exclusion(domains: tuple[str, ...], reason: str | None) -> None:
    assert domain_exclusion(RULES, domains) == reason


@pytest.mark.parametrize(
    "domain",
    ["aderans.co.jp", "aderans.com", "aderans.se", "hairclub.com", "bosley.com",
     "ellen-wille.de", "jonrenau.com"],
)  # fmt: skip
def test_the_wig_ruleset_excludes_each_competitor_and_its_subdomains(domain: str) -> None:
    rules = wig().domain_exclusions
    assert domain_exclusion(rules, (domain,)) == "competitor"
    assert domain_exclusion(rules, (f"shop.{domain}",)) == "competitor"
    assert domain_exclusion(rules, (f"{domain}.example",)) is None
