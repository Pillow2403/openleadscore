"""Exclusions by the user's company data for source leads (BL-069): internal, test and
existing_customer, in the original system's order with the domain exclusions and no_contact_info.
Fictional data only."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from openleadscore.cli import app
from openleadscore.core import Lead
from openleadscore.enrich.fit.llm.prompt import load_prompt_files
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.llm.version import fit_version
from openleadscore.normalize.exclusions import matches_pattern
from openleadscore.scoring import (
    Ruleset,
    RulesetError,
    load_ruleset,
    parse_ruleset,
    ruleset_version,
)
from openleadscore.scoring.ruleset import CompanyExclusions
from openleadscore.sources.leads import domain_inputs, prepare
from support import RIVAL_DOMAIN, WIG_PATH, wig, wig_with_rival

ROOT = Path(__file__).resolve().parents[2]
COFFEE = ROOT / "rulesets/examples/specialty_coffee_wholesale/ruleset.yaml"
OVERLAY = ROOT / "rulesets/local.example/my_company.yaml"

RULES = CompanyExclusions(
    internal_domains=("ourco.example",),
    test_names=("test *", "*demo*"),
    test_emails=("*@qa-team.example", "qa+*@*"),
    existing_customer_statuses=("Customer", "Closed Won"),
)


def ruleset(rules: CompanyExclusions = RULES) -> Ruleset:
    return wig().model_copy(update={"company_exclusions": rules})


def lead(**fields: object) -> Lead:
    return Lead.model_validate({"source": "csv", "source_id": "1", **fields})


def reason(**fields: object) -> str | None:
    return prepare(lead(**fields), ruleset()).exclusion_reason


def reason_with_rival(**fields: object) -> str | None:
    """`reason` with a fictional competitor among the ruleset's domain exclusions."""
    rules = wig_with_rival().model_copy(update={"company_exclusions": RULES})
    return prepare(lead(**fields), rules).exclusion_reason


@pytest.mark.parametrize(
    "fields",
    [
        {"emails": ("anna@ourco.example",)},
        {"emails": ("anna@shop.example", "b@sales.ourco.example")},  # a subdomain, any email
        {"website": "https://www.ourco.example/team"},
        {"domain": "ourco.example"},
    ],
)
def test_internal_by_any_domain_of_the_lead(fields: dict[str, object]) -> None:
    assert reason(**fields) == "internal"


def test_not_internal_on_a_lookalike_domain() -> None:
    assert reason(emails=("a@notourco.example",)) is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Test Cafe", "test"),
        ("  TEST cafe ", "test"),
        ("Demo account", "test"),
        ("The Big Demo Shop", "test"),
        ("Testa Rossa Cafe", None),  # "test *" needs the word and a space
        ("Contest Coffee", None),
        (None, None),
    ],
)
def test_test_by_company_name(name: str | None, expected: str | None) -> None:
    assert reason(company_name=name, emails=("a@shop.example",)) == expected


@pytest.mark.parametrize(
    ("emails", "expected"),
    [
        (("x@qa-team.example",), "test"),
        (("QA+1@shop.example", "y@qa-team.example"), "test"),  # every email matches
        (("x@qa-team.example", "real@shop.example"), None),  # one real email: not test
    ],
)
def test_test_when_every_email_matches(emails: tuple[str, ...], expected: str | None) -> None:
    assert reason(emails=emails) == expected


@pytest.mark.parametrize(
    ("status", "expected"),
    [("Customer", "existing_customer"), (" closed won ", "existing_customer"),
     ("Lead", None), (None, None)],
)  # fmt: skip
def test_existing_customer_by_status(status: str | None, expected: str | None) -> None:
    assert reason(status=status, emails=("a@shop.example",)) == expected


def test_reasons_follow_the_original_order() -> None:
    competitor = f"a@{RIVAL_DOMAIN}"  # a competitor in the domain_exclusions
    # internal before competitor
    assert reason_with_rival(emails=("a@ourco.example", competitor)) == "internal"
    # competitor before test and existing customer
    assert (
        reason_with_rival(emails=(competitor,), company_name="Test shop", status="Customer")
        == "competitor"
    )
    # no_contact_info before test and existing customer
    assert reason_with_rival(company_name="Test shop", status="Customer") == "no_contact_info"
    # test before existing customer
    assert (
        reason_with_rival(phones=("+14015550100",), company_name="Test shop", status="Customer")
        == "test"
    )


def test_empty_lists_exclude_nothing() -> None:
    plain = lead(emails=("a@ourco.example",), company_name="Test", status="Customer")
    assert prepare(plain, wig()).exclusion_reason is None
    assert CompanyExclusions().is_empty and not RULES.is_empty


def test_an_excluded_lead_brings_no_research_domain() -> None:
    leads = [lead(emails=("a@ourco.example",)), lead(source_id="2", website="shop.example")]
    prepared = [prepare(item, ruleset()) for item in leads]
    assert [i.domain for i in domain_inputs(prepared)] == ["shop.example"]


def test_patterns_have_only_the_star_wildcard() -> None:
    assert matches_pattern("Shop [1]", ["shop [1]"]) is False  # refused by the schema anyway
    assert matches_pattern("a.b", ["a*b"]) and not matches_pattern("ab", ["a?b"])


@pytest.mark.parametrize(
    ("section", "message"),
    [
        ("{internal_domains: [OurCo.example]}", "not lower-case domains"),
        ("{internal_domains: [a.example, a.example]}", "values must be unique"),
        ("{test_names: ['test?']}", "only '\\*' as a wildcard"),
        ("{test_names: ['[ab]*']}", "only '\\*' as a wildcard"),
        ("{test_emails: ['**']}", "need some text"),
        ("{existing_customer_statuses: ['  ']}", "statuses must not be empty"),
        ("{test_names: [x], other: 1}", "other"),
    ],
)
def test_the_schema_refuses_bad_values(section: str, message: str) -> None:
    text = WIG_PATH.read_text(encoding="utf-8") + f"\ncompany_exclusions: {section}\n"
    with pytest.raises(RulesetError, match=message):
        parse_ruleset(text)


def test_a_rule_with_values_needs_its_reason_in_exclusions() -> None:
    text = COFFEE.read_text(encoding="utf-8").replace(
        "exclusions: [internal, competitor, no_contact_info, test, existing_customer]",
        "exclusions: [competitor]",
    )
    text = text.replace("existing_customer_statuses: []", "existing_customer_statuses: [Customer]")
    text = text.replace("internal_domains: []", "internal_domains: [ourco.example]")
    with pytest.raises(RulesetError) as caught:
        parse_ruleset(text)
    assert "company_exclusions.internal_domains: reason 'internal'" in str(caught.value)
    assert "company_exclusions.existing_customer_statuses: reason 'existing_customer'" in str(
        caught.value
    )


def test_empty_lists_keep_the_ruleset_version_and_values_change_it() -> None:
    assert ruleset_version(wig()) == ruleset_version(ruleset(CompanyExclusions()))
    assert ruleset_version(ruleset()) != ruleset_version(wig())


def test_the_overlay_example_inherits_everything_but_its_values() -> None:
    base, overlay = load_ruleset(COFFEE), load_ruleset(OVERLAY)
    assert base.company_exclusions.is_empty
    assert overlay.company_exclusions.internal_domains == ("ourroastery.example",)
    inherited = {"company_exclusions": CompanyExclusions(), "extends": None}
    assert overlay.model_copy(update=inherited) == base
    assert ruleset_version(overlay) != ruleset_version(base)
    settings = LlmSettings()
    versions = [
        fit_version(r, "US", load_prompt_files(p.parent, r), settings.runs, settings.model)
        for r, p in ((base, COFFEE), (overlay, COFFEE))
    ]
    assert versions[0] == versions[1]  # company data changes scoring only, not research
    assert prepare(lead(emails=("me@ourroastery.example",)), overlay).exclusion_reason == "internal"


def test_leads_domains_with_the_overlay(tmp_path: Path) -> None:
    leads = tmp_path / "leads.csv"
    leads.write_text(
        "source_id,company,country,email,website,status\n"
        "1,Ember Cafe,US,hi@embercafe.example,,Lead\n"
        "2,Staff,US,me@ourroastery.example,,\n"
        "3,Test cafe,US,t@cafe-test.example,,\n"
        "4,Old Friend,US,owner@oldfriend.example,,customer\n"
        "5,QA,US,x@qa-testing.example,,\n",
        encoding="utf-8",
    )
    out = tmp_path / "domains.txt"
    result = CliRunner().invoke(
        app,
        ["leads", "domains", "--leads", str(leads), "--ruleset", str(OVERLAY), "--out", str(out)],
    )
    assert result.exit_code == 0, result.output
    assert out.read_text(encoding="utf-8") == "embercafe.example,US\n"
