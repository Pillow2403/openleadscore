"""From source leads to scoring leads: the research domain, the exclusion and the domains file
(ADR-0018).

The research domain follows the original system's contact cleaning: the first company email domain
(not a personal email provider), else the website's domain, else the `domain` value; a platform
(social network, directory, marketplace) or a personal email domain is never one (R-10). The
ruleset's `domain_exclusions` are checked against every domain of the lead (its emails, website
and domain), as the original checked competitors. A lead with no email, website, domain or phone
is `no_contact_info` when the ruleset lists that reason. `company_exclusions` adds `internal`,
`test` and `existing_customer` from the user's company data (BL-069); the order of all reasons is
the original system's (`_reason`).

Leads that share a research domain share its research (Fit is cached per domain). In the domains
file each domain appears once, with the country of its first lead in the stable order of
ARCHITECTURE section 9: earliest `created_at` (a lead without one last), then smallest source id.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from openleadscore.core.models import Lead
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.normalize.domains import is_personal_domain, website_domain
from openleadscore.normalize.exclusions import (
    EXISTING_CUSTOMER,
    INTERNAL,
    TEST,
    domain_exclusion,
    is_existing_customer,
    is_internal,
    is_test,
)
from openleadscore.scoring.ruleset import Ruleset

NO_CONTACT_INFO = "no_contact_info"
_EMAIL = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")
_EMAIL_SEPARATORS = re.compile(r"[,\s;]+")


@dataclass(frozen=True, slots=True)
class PreparedLead:
    lead: Lead
    emails: tuple[str, ...]
    """Valid addresses, lower case, each once, in the source's order."""
    research_domain: str | None
    exclusion_reason: str | None

    @property
    def item(self) -> DomainInput | None:
        if self.research_domain is None:
            return None
        return DomainInput(self.research_domain, self.lead.country)


def emails_of(values: Iterable[str]) -> tuple[str, ...]:
    """The valid addresses in `values` (a cell may hold several, separated by commas, spaces or
    semicolons), lower case, each once."""
    found: dict[str, None] = {}
    for value in values:
        for part in _EMAIL_SEPARATORS.split(value.strip().lower()):
            part = part.strip("<>\"'")
            if _EMAIL.match(part):
                found.setdefault(part)
    return tuple(found)


def prepare(lead: Lead, ruleset: Ruleset) -> PreparedLead:
    emails = emails_of(lead.emails)
    email_domains = [e.rsplit("@", 1)[1] for e in emails]
    company_domains = [d for d in email_domains if not is_personal_domain(d)]
    site = [website_domain(lead.website), website_domain(lead.domain)]
    candidates = [d for d in (*company_domains, *site) if d and not is_personal_domain(d)]
    research_domain = candidates[0] if candidates else None
    all_domains = [*email_domains, *(d for d in site if d)]
    return PreparedLead(lead, emails, research_domain, _reason(lead, ruleset, emails, all_domains))


def _reason(
    lead: Lead, ruleset: Ruleset, emails: tuple[str, ...], domains: list[str]
) -> str | None:
    """The first reason that holds, in the original system's order: internal, the domain exclusions
    (competitor), no contact info, test; then existing customer, which the original decided
    after cleaning (by its dedupe step)."""
    rules = ruleset.company_exclusions
    if is_internal(rules, domains):
        return INTERNAL
    if reason := domain_exclusion(ruleset.domain_exclusions, domains):
        return reason
    has_contact = emails or lead.website or lead.domain or lead.phones
    if not has_contact and NO_CONTACT_INFO in ruleset.exclusions:
        return NO_CONTACT_INFO
    if is_test(rules, lead.company_name, emails):
        return TEST
    if is_existing_customer(rules, lead.status):
        return EXISTING_CUSTOMER
    return None


def _order(prepared: PreparedLead) -> tuple[bool, datetime | None, str]:
    created = prepared.lead.created_at
    return (created is None, created, prepared.lead.source_id)


def domain_inputs(leads: Iterable[PreparedLead]) -> tuple[DomainInput, ...]:
    """Each research domain once, with the country of its first lead in the stable order; an
    excluded lead brings no domain (its website is not researched)."""
    usable = [(_order(p), item) for p in leads if p.exclusion_reason is None and (item := p.item)]
    found: dict[str, DomainInput] = {}
    for _, item in sorted(usable, key=lambda pair: pair[0]):
        found.setdefault(item.domain, item)
    return tuple(sorted(found.values(), key=lambda i: i.domain))


def domains_file(items: Iterable[DomainInput]) -> str:
    """The domains file of `ols research`: `domain` or `domain,country` per line."""
    return "".join(f"{i.domain},{i.country}\n" if i.country else f"{i.domain}\n" for i in items)
