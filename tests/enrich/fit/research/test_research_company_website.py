"""Input domains that are not a shop's own website (R-10). Nothing leaves the process."""

import pytest

from llm_support import PRICING
from openleadscore.enrich.fit.research.domains import DomainInput, read_domains
from openleadscore.enrich.fit.research.report import summary_text
from openleadscore.enrich.fit.research.run import Status
from research_support import DOMAINS, Clock, FakeOpenAI, make_run, migrated_store, web

NOT_COMPANY = ["facebook.com", "m.facebook.com", "www.instagram.com", "gmail.com", "cox.net"]


@pytest.mark.parametrize("domain", NOT_COMPANY)
def test_a_platform_or_personal_domain_is_not_fetched_asked_or_stored(domain: str) -> None:
    store, site, ai, clock = migrated_store(), web(), FakeOpenAI(), Clock()
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(
        [DomainInput(domain, "United States")]
    )
    (outcome,) = summary.outcomes
    assert (outcome.status, outcome.problem, outcome.region) == (
        Status.NO_COMPANY_WEBSITE,
        None,
        None,
    )
    assert site.requests == [] and ai.llm_calls == 0
    assert store.fit_history(domain) == () and store.snapshots(domain) == ()
    assert store.fetch_calls(summary.run_id) == ()
    assert summary.counts() == {"no_company_website": 1}


def test_upper_case_lines_of_the_domains_file_are_filtered_too() -> None:
    leads = read_domains("WWW.Facebook.com,United States\nGMAIL.COM\n")
    store, site, clock = migrated_store(), web(), Clock()
    summary = make_run(store, site.fetcher(), PRICING, clock).run(leads)
    assert [(o.domain, o.status) for o in summary.outcomes] == [
        ("www.facebook.com", Status.NO_COMPANY_WEBSITE),
        ("gmail.com", Status.NO_COMPANY_WEBSITE),
    ]


def test_the_check_comes_after_the_exclusions_and_before_the_region() -> None:
    store, site, clock = migrated_store(), web(), Clock()
    summary = make_run(store, site.fetcher(), PRICING, clock).run(
        [DomainInput("hairclub.com", "Atlantis"), DomainInput("yelp.com", "Atlantis")]
    )
    assert [o.status for o in summary.outcomes] == [Status.EXCLUDED, Status.NO_COMPANY_WEBSITE]


def test_a_shop_domain_that_only_looks_like_a_platform_is_researched() -> None:
    store, site, ai, clock = migrated_store(), web("notfacebook.com"), FakeOpenAI(), Clock()
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(
        [DomainInput("notfacebook.com", "United States")]
    )
    assert summary.outcomes[0].status is Status.OK


def test_the_summary_has_its_own_line() -> None:
    store, site, ai, clock = migrated_store(), web(DOMAINS[0]), FakeOpenAI(), Clock()
    leads = [DomainInput(d, "us") for d in (DOMAINS[0], "facebook.com", "hotmail.com")]
    summary = make_run(store, site.fetcher(), PRICING, clock, ai.provider()).run(leads)
    lines = summary_text(summary, [], None).splitlines()
    assert "No company website (platform or personal email domain, not fetched): 2" in lines
    assert "Websites fetched: 1; no region: 0" in lines
    assert "Failures by problem: none" in lines
