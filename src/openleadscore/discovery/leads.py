"""From discovered places to research domains (ADR-0015).

Each place's domain comes from its website. A place gives no domain when it has no website, when
the website is a platform or a personal email domain (R-10, the filter of `ols research`), or
when its host name is not valid; such places are kept with the reason. Places of one domain are
counted, and the one with the smallest OSM id (then node, way, relation) is the domain's key, so
the result does not depend on the order the provider returned them in.
"""

from collections import defaultdict
from dataclasses import dataclass

from openleadscore.discovery.models import DiscoveredCompany
from openleadscore.normalize.domains import not_company_website, website_domain

NO_WEBSITE = "no_website"
INVALID_WEBSITE = "invalid_website"
_ELEMENT_ORDER = {"node": 0, "way": 1, "relation": 2}


@dataclass(frozen=True, slots=True)
class Place:
    company: DiscoveredCompany
    domain: str | None
    skip_reason: str | None
    is_key: bool = False
    location_count: int = 0
    """Places of this domain in the run (0 for a place without a domain)."""


def _domain(website: str | None) -> tuple[str | None, str | None]:
    """(domain, None) or (None, why there is none)."""
    if website is None:
        return None, NO_WEBSITE
    first = website.split(";")[0]  # OSM separates several values with ";"
    if reason := not_company_website(first):
        return None, reason
    domain = website_domain(first)
    return (domain, None) if domain is not None else (None, INVALID_WEBSITE)


def _stable(company: DiscoveredCompany) -> tuple[int, int]:
    return company.element_id, _ELEMENT_ORDER[company.element_type]


def settle(companies: list[DiscoveredCompany]) -> tuple[Place, ...]:
    """Every place with its domain or skip reason, key and count; ordered by domain (places
    without a domain last), then by OSM id."""
    by_domain: dict[str, list[DiscoveredCompany]] = defaultdict(list)
    skipped: list[Place] = []
    for company in companies:
        domain, reason = _domain(company.website)
        if domain is None:
            skipped.append(Place(company, None, reason))
        else:
            by_domain[domain].append(company)
    places: list[Place] = []
    for domain in sorted(by_domain):
        group = sorted(by_domain[domain], key=_stable)
        places += [Place(c, domain, None, c is group[0], len(group)) for c in group]
    return (*places, *sorted(skipped, key=lambda p: _stable(p.company)))


def domains(places: tuple[Place, ...]) -> list[Place]:
    """The key place of each domain, by domain."""
    return [p for p in places if p.is_key]
