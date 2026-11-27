"""Exclusions decided from a lead's own data before any research: its domains (R-09) and the
user's company data (BL-069)."""

from __future__ import annotations

from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import TYPE_CHECKING

from openleadscore.normalize.domains import matches_suffix

if TYPE_CHECKING:
    from openleadscore.scoring.ruleset import CompanyExclusions, DomainExclusion

INTERNAL = "internal"
TEST = "test"
EXISTING_CUSTOMER = "existing_customer"


def domain_exclusion(rules: Iterable[DomainExclusion], domains: Iterable[str]) -> str | None:
    """The reason of the first rule that lists one of `domains` or a parent domain of one."""
    found = tuple(domains)
    return next(
        (rule.reason for rule in rules if any(matches_suffix(d, rule.domains) for d in found)),
        None,
    )


def is_internal(rules: CompanyExclusions, domains: Iterable[str]) -> bool:
    """One of the lead's domains (emails, website, domain) is the user's own company."""
    return any(matches_suffix(d, rules.internal_domains) for d in domains)


def matches_pattern(text: str, patterns: Iterable[str]) -> bool:
    """`text` matches one of `patterns`, ignoring case; `*` is the only wildcard (patterns with
    `?` or `[` are refused by the ruleset schema). `fnmatch` matches in linear time."""
    folded = text.casefold()
    return any(fnmatchcase(folded, pattern.casefold()) for pattern in patterns)


def is_test(rules: CompanyExclusions, company_name: str | None, emails: tuple[str, ...]) -> bool:
    """The company name matches a test pattern, or every email does (the original excluded a
    contact whose email domains were all test domains)."""
    if company_name and matches_pattern(company_name.strip(), rules.test_names):
        return True
    return bool(emails and rules.test_emails) and all(
        matches_pattern(e, rules.test_emails) for e in emails
    )


def is_existing_customer(rules: CompanyExclusions, status: str | None) -> bool:
    wanted = {s.strip().casefold() for s in rules.existing_customer_statuses}
    return status is not None and status.strip().casefold() in wanted
