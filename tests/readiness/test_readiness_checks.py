"""R-14: which found addresses and shop links readiness trusts. Fictional data shaped like the
cases seen on real websites (US-NY, 2026-11-26)."""

import pytest

from openleadscore.core import Contact, ReadinessFacts
from openleadscore.readiness.checks import clean_email, sells_online
from openleadscore.readiness.signals import NoParams, has_email, has_online_store
from support import freemail  # noqa: F401  (fixture: freemail.example is a free provider)

pytestmark = pytest.mark.usefixtures("freemail")

SITE = ("fade-studio.example",)


@pytest.mark.parametrize(
    "found",
    [
        "user@domain.com",  # template placeholder
        "email@example.com",
        "example@domain.com",
        "john@example.com",
        "info@mysite.com",
        "yours@email.com",
        "info@yourdomain.com",
        "you@yourcompany.com",  # placeholder local part with a template domain
        "name@company.com",
        "0f3a9c2e5b7d41e6a8c9d0e1f2a3b4c5@sentry.wixpress.com",  # Wix error tracking key
        "0f3a9c2e5b7d41e6a8c9d0e1f2a3b4c5@sentry-next.wixpress.com",
        "0f3a9c2e5b7d41e6a8c9d0e1f2a3b4c5@sentry.io",
        "0f3a9c2e5b7d41e6a8c9d0e1f2a3b4c5@o1234.ingest.sentry.io",
        "fadestudio@freemail.example.example",  # repeated top-level domain
        "fadestudio@freemail.example.como",  # text glued after a provider's domain
        "10009fadestudio@freemail.exampletel",  # ZIP before, "Tel" after
        "not-an-address",
    ],
)
def test_placeholder_tracking_and_malformed_addresses_are_not_trusted(found: str) -> None:
    assert clean_email(found) is None


@pytest.mark.parametrize(
    ("found", "trusted"),
    [
        ("555-0123info@fade-studio.example", "info@fade-studio.example"),  # phone glued before
        ("(401) 555-0123info@fade-studio.example", "info@fade-studio.example"),
        ("401.555.0123hello@fade-studio.example", "hello@fade-studio.example"),
        ("02903booking@fade-studio.example", "booking@fade-studio.example"),  # ZIP code
        ("HELLO@Fade-Studio.example", "hello@fade-studio.example"),
        ("1900fades@freemail.example", "1900fades@freemail.example"),  # 4 digits: part of the name
        ("123wigs@freemail.example", "123wigs@freemail.example"),
        (
            "fadestudio@freemail.example.sg",
            "fadestudio@freemail.example.sg",
        ),  # a country code, not glued text
        ("fadestudio@freemail.example.co.uk", "fadestudio@freemail.example.co.uk"),
        (
            "you@freemail.example",
            "you@freemail.example",
        ),  # a real provider, whatever the local part
        ("user@fade-studio.example", "user@fade-studio.example"),
    ],
)
def test_real_addresses_are_kept_and_a_glued_phone_number_is_cut_off(
    found: str, trusted: str
) -> None:
    assert clean_email(found) == trusted


def test_has_email_skips_untrusted_addresses_and_shows_the_first_trusted_one() -> None:
    page = "https://fade-studio.example/"
    emails = (
        Contact(value="user@domain.com", source=page),
        Contact(value="5d17aa@sentry.wixpress.com", source=page),
        Contact(value="555-0123info@fade-studio.example", source=page),
    )
    assert has_email(ReadinessFacts(emails=emails), NoParams()) == (
        f"info@fade-studio.example ({page})"
    )
    only_fake = ReadinessFacts(emails=emails[:2])
    assert has_email(only_fake, NoParams()) is None


@pytest.mark.parametrize(
    "url",
    [
        "https://fade-studio.example/barbershop-brooklyn",  # "shop" inside another word
        "https://fade-studio.example/barber-shop",
        "https://fade-studio.example/hot-towel-shave-in-the-village-barber-shop/",
        "https://fade-studio.example/barbershopinnewyork10012.htm",
        "https://fade-studio.example/our-shop",  # about the shop, not a store
        "https://fade-studio.example/pages/barbershop-chelsea",
        "https://fade-studio.example/2026/09/18/upper-east-side-barbershop/",
        "https://fade-studio.example/shopping",
        "https://fade-studio.example/store-policy",
        "https://fade-studio.example/policies/shipping-policy",
        "https://fade-studio.example/home.htm",
        "https://fade-studio.example/wigs",
        "https://fade-studio.example/",
        "https://booking-platform.example/shop",  # not the business's own website
        "https://fade-studio.example.other.example/shop",
    ],
)
def test_links_without_a_store_sign_do_not_count(url: str) -> None:
    assert not sells_online(url, SITE)


@pytest.mark.parametrize(
    "url",
    [
        "https://fade-studio.example/shop",
        "https://www.fade-studio.example/shop/",
        "https://fade-studio.example/store",
        "https://fade-studio.example/products",
        "https://fade-studio.example/products.html",  # a page extension aside
        "https://fade-studio.example/product.asp",
        "https://fade-studio.example/collections/all",  # Shopify
        "https://fade-studio.example/collections/lace-front-wigs",
        "https://fade-studio.example/products/human-hair-topper?variant=1",
        "https://fade-studio.example/cart",
        "https://fade-studio.example/checkout",
        "https://fade-studio.example/product-category/wigs/",  # WooCommerce
        "https://fade-studio.example/product-page/beard-oil",  # Wix Stores
        "https://fade-studio.example/shop/p/beard-oil",  # Squarespace
        "https://shop.fade-studio.example/",  # a shop subdomain
        "http://store.fade-studio.example/hair-care",
    ],
)
def test_store_pages_on_the_own_website_count(url: str) -> None:
    assert sells_online(url, SITE)


def test_the_redirect_target_is_the_business_website_too_and_no_domain_means_any_host() -> None:
    url = "https://fade-studio-nyc.example/collections/all"
    assert sells_online(url, (*SITE, "fade-studio-nyc.example"))
    assert not sells_online(url, SITE)
    assert sells_online(url, ())
    assert not sells_online("https://shop.example/", ("shop.example",))  # the domain itself


def test_has_online_store_shows_the_first_link_with_a_store_sign() -> None:
    pages = (
        "https://fade-studio.example/barber-shop",
        "https://fade-studio.example/our-shop",
        "https://fade-studio.example/shop",
    )
    facts = ReadinessFacts(shop_pages=pages, site_domains=SITE)
    assert has_online_store(facts, NoParams()) == "https://fade-studio.example/shop"
    none = ReadinessFacts(shop_pages=pages[:2], site_domains=SITE)
    assert has_online_store(none, NoParams()) is None
