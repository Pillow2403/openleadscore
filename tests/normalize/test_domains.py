"""Platform and personal email domains (ported from the original, R-09, R-10)."""

import pytest

from openleadscore.normalize.domains import (
    FREE_EMAIL_DOMAINS,
    FREE_EMAIL_DOMAINS_EXTRA,
    PERSONAL_EMAIL,
    PLATFORM,
    PLATFORM_DOMAINS,
    is_personal_domain,
    load_free_email_domains,
    matches_suffix,
    not_company_website,
    website_domain,
)


def test_the_kikobeats_list_is_loaded_without_comments() -> None:
    loaded = load_free_email_domains()
    assert len(loaded) == 14_340
    assert not any(d.startswith("#") or d != d.strip() for d in loaded)
    assert loaded | FREE_EMAIL_DOMAINS_EXTRA == FREE_EMAIL_DOMAINS
    assert "otenet.gr" not in loaded and "otenet.gr" in FREE_EMAIL_DOMAINS


@pytest.mark.parametrize(
    ("domain", "personal"),
    [
        ("gmail.com", True),  # project addition
        ("0-mail.com", True),  # Kikobeats list
        ("rochester.rr.com", True),  # ISP suffix, subdomain
        ("rr.com", True),
        ("mail.gmail.com", False),  # free email domains match exactly
        ("err.com", False),  # a suffix needs a dot before it
        ("wigs.example", False),
    ],
)
def test_personal_domains(domain: str, personal: bool) -> None:
    assert is_personal_domain(domain) is personal


def test_matches_suffix_needs_the_whole_label() -> None:
    assert matches_suffix("m.facebook.com", ("facebook.com",))
    assert not matches_suffix("notfacebook.com", ("facebook.com",))
    assert not matches_suffix("facebook.com.example", ("facebook.com",))


@pytest.mark.parametrize("platform", PLATFORM_DOMAINS)
def test_every_platform_and_its_subdomains_is_not_a_website(platform: str) -> None:
    assert website_domain(f"https://{platform}/") is None
    assert website_domain(f"http://shop.{platform}/page") is None


@pytest.mark.parametrize(
    ("url", "domain"),
    [
        ("https://www.Wig-Studio.example:8443/path?q=1#top", "wig-studio.example"),
        ("wig-studio.example", "wig-studio.example"),
        ("  HTTP://shop.wig-studio.example/  ", "shop.wig-studio.example"),
        ("https://192.168.1.10/", None),  # no letters in the last label
        ("https://localhost/", None),
        ("https://wig_studio.example/", None),
        ("", None),
        (None, None),
    ],
)
def test_website_domain(url: str | None, domain: str | None) -> None:
    assert website_domain(url) == domain


@pytest.mark.parametrize(
    ("website", "reason"),
    [
        ("facebook.com", PLATFORM),
        ("m.facebook.com", PLATFORM),  # a subdomain of a platform
        ("www.instagram.com", PLATFORM),
        ("HTTPS://WWW.Facebook.COM/wig-studio?ref=map", PLATFORM),  # upper case, path, query
        ("facebook.com/wig-studio", PLATFORM),  # a path without a scheme
        ("http://linktr.ee:443/wig-studio", PLATFORM),  # a port
        ("gmail.com", PERSONAL_EMAIL),
        ("www.Gmail.com", PERSONAL_EMAIL),
        ("https://rochester.rr.com/~shop", PERSONAL_EMAIL),  # an internet provider's subdomain
        ("notfacebook.com", None),  # a suffix needs a dot before it
        ("facebook.com.example", None),
        ("mail.gmail.com", None),  # free email domains match exactly
        ("https://www.wig-studio.example/about", None),
    ],
)
def test_not_company_website(website: str, reason: str | None) -> None:
    assert not_company_website(website) == reason


@pytest.mark.parametrize("platform", PLATFORM_DOMAINS)
def test_every_platform_is_not_a_company_website(platform: str) -> None:
    assert not_company_website(f"https://shop.{platform}/page") == PLATFORM
