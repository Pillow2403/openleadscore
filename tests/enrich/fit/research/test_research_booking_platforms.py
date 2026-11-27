"""Booking platforms that salons use instead of a website of their own (R-13). Nothing leaves the
process; the shops are fictional."""

import pytest

from fetch_support import html, redirect
from llm_support import PRICING
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.enrich.fit.research.run import Status
from openleadscore.normalize.domains import PLATFORM, not_company_website, website_domain
from research_support import DOMAINS, HOME, Clock, FakeOpenAI, make_run, migrated_store, web

BOOKING_PAGES = [
    "https://wigstudio.glossgenius.com/",
    "https://getsquire.com/booking/book/wig-studio-buffalo",
    "https://wigstudio.setmore.com/",
    "https://wigstudio.as.me/",
    "https://app.acuityscheduling.com/schedule.php?owner=123",
    "https://wigstudio.zenoti.com/webstoreNew/abc",
]


@pytest.mark.parametrize("target", BOOKING_PAGES)
def test_a_redirect_to_a_booking_platform_is_refused(target: str) -> None:
    store, site, ai, clock = migrated_store(), web(), FakeOpenAI(), Clock()
    site.routes[f"https://{DOMAINS[0]}/"] = redirect(target)
    site.routes[target] = html(HOME.format(name="Wig Studio"))  # the booking page is usable
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(
        [DomainInput(DOMAINS[0], "United States")]
    )
    (outcome,) = summary.outcomes
    assert (outcome.status, outcome.problem) == (Status.FAILED, "redirect_to_platform")
    assert ai.llm_calls == 0


@pytest.mark.parametrize("page", BOOKING_PAGES)
def test_a_booking_page_is_not_a_company_website(page: str) -> None:
    assert not_company_website(page) == PLATFORM
    assert website_domain(page) is None
    store, site, ai, clock = migrated_store(), web(), FakeOpenAI(), Clock()
    host = page.split("/")[2]
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(
        [DomainInput(host, "United States")]
    )
    assert summary.outcomes[0].status is Status.NO_COMPANY_WEBSITE
    assert site.requests == [] and ai.llm_calls == 0


@pytest.mark.parametrize(
    "own",
    [
        "wigstudio.example",
        "book.wigstudio.example",  # a shop's own subdomain pointing to its booking provider
        "glossgeniuswigs.com",  # only looks like a platform
        "mysetmore.com",
        "zenoti.com.wigstudio.example",
    ],
)
def test_a_shops_own_domain_is_kept(own: str) -> None:
    assert not_company_website(f"https://{own}/") is None
    assert website_domain(f"https://{own}/book") == own
