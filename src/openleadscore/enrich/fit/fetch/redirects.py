"""Which redirect targets the fit fetch refuses to follow (BL-033 here, R-09), as in the original.

A home page that redirects to another domain is followed unless the target is on a domain the
ruleset excludes (`redirect_to_<reason>_site`, for example `redirect_to_competitor_site`), or is
not a shop's own website: a platform, an invalid host name or a personal email provider
(`redirect_to_platform`). Either way the domain fails with that problem and is not asked about.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from openleadscore.normalize.domains import is_personal_domain, matches_suffix, website_domain

if TYPE_CHECKING:
    from openleadscore.enrich.fit.fetch.site import RedirectCheck
    from openleadscore.scoring.ruleset import DomainExclusion

PLATFORM = "redirect_to_platform"


def redirect_check(rules: Sequence[DomainExclusion]) -> RedirectCheck:
    """The redirect check of a ruleset's domain exclusions."""

    def problem(target: str) -> str | None:
        for rule in rules:
            if matches_suffix(target, rule.domains):
                return f"redirect_to_{rule.reason}_site"
        if website_domain(f"https://{target}/") is None or is_personal_domain(target):
            return PLATFORM
        return None

    return problem
