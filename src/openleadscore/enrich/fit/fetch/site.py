"""Download one company website: the home page, then up to three related pages.

A home page that redirects to another domain is followed unless the
caller's `redirect_problem` rejects the target, for example a marketplace or a competitor's site.
"""

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from openleadscore.core.errors import PipelineError
from openleadscore.enrich.fit.fetch.contacts import SiteContacts, site_contacts
from openleadscore.enrich.fit.fetch.content import HtmlPage, SiteContent, assemble
from openleadscore.enrich.fit.fetch.http import Fetcher
from openleadscore.enrich.fit.fetch.links import pick_related
from openleadscore.enrich.fit.fetch.problems import fetch_error
from openleadscore.enrich.fit.fetch.urls import registrable
from openleadscore.enrich.fit.page_scan import PageScan

RedirectCheck = Callable[[str], str | None]
"""Target domain of a redirect -> None to follow it, or a problem code (such as
"redirect_to_platform") to stop."""


@dataclass(frozen=True, slots=True)
class SiteResult:
    """The downloaded website. `content` is None when nothing usable was downloaded; `problem`
    says why the website cannot be researched (also set for a nearly empty website)."""

    domain: str
    content: SiteContent | None
    problem: PipelineError | None
    contacts: SiteContacts | None = None
    """Shop links, emails and phones of the downloaded pages, for readiness (not model input)."""


def gather(
    fetcher: Fetcher, domain: str, scan: PageScan, redirect_problem: RedirectCheck
) -> SiteResult:
    """Download and assemble the website of `domain`."""
    home = fetcher.homepage(domain)
    if home.error is not None:
        return SiteResult(domain, None, home.error)
    site, redirected_to = domain, None
    if home.other_domain:
        target = registrable(urlsplit(home.final_url).hostname or "")
        if rejected := redirect_problem(target):
            return SiteResult(domain, None, fetch_error(rejected, f"{domain} -> {target}"))
        site = redirected_to = target
    urls = pick_related(home.html, home.final_url, site, scan.link_words)
    downloaded = [home, *(fetcher.fetch(url, site) for url in urls)]
    pages = [HtmlPage(p.final_url, p.html) for p in downloaded if not p.problem and p.html]
    content = assemble(domain, pages, scan, redirected_to)
    problem = fetch_error("near_empty", domain) if content.nearly_empty else None
    contacts = site_contacts(HtmlPage(home.final_url, home.html), pages, site, scan.link_words)
    return SiteResult(domain, content, problem, contacts)
