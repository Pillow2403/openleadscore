"""Research domain, exclusion and domains file of source leads (ADR-0018). Fictional data."""

from datetime import UTC, datetime

import pytest

from openleadscore.core import Lead
from openleadscore.enrich.fit.research.domains import DomainInput, read_domains
from openleadscore.sources.leads import (
    NO_CONTACT_INFO,
    domain_inputs,
    domains_file,
    emails_of,
    prepare,
)
from support import RIVAL_DOMAIN, freemail, wig, wig_discovery, wig_with_rival  # noqa: F401


def lead(source_id: str, **fields: object) -> Lead:
    return Lead.model_validate({"source": "csv", "source_id": source_id, **fields})


def test_emails_are_split_cleaned_and_kept_once() -> None:
    assert emails_of(["A@Shop.example, <b@shop.example>; a@shop.example not-an-address"]) == (
        "a@shop.example",
        "b@shop.example",
    )


@pytest.mark.parametrize(
    ("fields", "domain"),
    [
        # a company email domain comes first, as in the original system's contact cleaning
        ({"emails": ("info@wig-studio.example",), "website": "other.example"},
         "wig-studio.example"),
        # a personal email domain is skipped for the website
        ({"emails": ("wigstudio@freemail.example",), "website": "https://www.Wig-Studio.example/x"},
         "wig-studio.example"),
        ({"website": "https://facebook.com/wigstudio", "domain": "wig-studio.example"},
         "wig-studio.example"),  # a platform is never a research domain
        ({"domain": "gmail.com"}, None),
        ({"emails": ("wigstudio@freemail.example",)}, None),
        ({"website": "not a website"}, None),
        ({}, None),
    ],
)  # fmt: skip
@pytest.mark.usefixtures("freemail")
def test_the_research_domain(fields: dict[str, object], domain: str | None) -> None:
    assert prepare(lead("L-1", **fields), wig()).research_domain == domain


def test_a_competitor_domain_among_any_of_the_leads_domains_excludes_it() -> None:
    by_email = prepare(
        lead("L-1", emails=(f"jane@{RIVAL_DOMAIN}",), website="wig-studio.example"),
        wig_with_rival(),
    )
    assert by_email.exclusion_reason == "competitor"
    by_site = prepare(lead("L-1", website="https://shop.hairclub.com/"), wig())
    assert by_site.exclusion_reason == "competitor"
    assert prepare(lead("L-1", website="wig-studio.example"), wig()).exclusion_reason is None


def test_a_lead_without_any_contact_is_no_contact_info_when_the_ruleset_lists_it() -> None:
    assert NO_CONTACT_INFO in wig().exclusions
    assert prepare(lead("L-1", company_name="A"), wig()).exclusion_reason == NO_CONTACT_INFO
    assert prepare(lead("L-1", phones=("401 555 0100",)), wig()).exclusion_reason is None
    assert NO_CONTACT_INFO not in wig_discovery().exclusions
    assert prepare(lead("L-1", company_name="A"), wig_discovery()).exclusion_reason is None


@pytest.mark.usefixtures("freemail")
def test_each_domain_once_with_the_country_of_its_first_lead_in_the_stable_order() -> None:
    day = datetime(2026, 11, 20, tzinfo=UTC)
    leads = [
        lead("L-9", website="shared.example", country="Canada"),  # no date: last
        lead("L-5", website="shared.example", country="US", created_at=day),
        lead("L-3", website="shared.example", country="Mexico", created_at=day),  # same day: id
        lead("L-1", website="other.example"),
        lead("L-2", website="hairclub.com"),  # excluded: not researched
        lead("L-4", emails=("a@freemail.example",)),  # no research domain
    ]
    items = domain_inputs(prepare(p, wig()) for p in leads)
    assert items == (DomainInput("other.example"), DomainInput("shared.example", "Mexico"))


def test_the_domains_file_reads_back_as_the_same_domains() -> None:
    items = (DomainInput("a.example", "US"), DomainInput("b.example"))
    text = domains_file(items)
    assert text == "a.example,US\nb.example\n"
    assert read_domains(text) == items
