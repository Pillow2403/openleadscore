"""Which found contacts and shop links readiness signals may trust (R-14).

The fetch keeps every address and every link of kind "shop" that the related-page picker sees
(ADR-0016); the picker matches words anywhere in a path or a link text, which is right for choosing
pages to read but not for deciding that a business sells online. These checks apply only to
readiness signals: page selection, the model input and Fit are unchanged.
"""

import re
from urllib.parse import unquote, urlsplit

from openleadscore.normalize.domains import FREE_EMAIL_DOMAINS

PLACEHOLDER_EMAIL_DOMAINS = frozenset(
    {
        "example.com",  # reserved for documentation (RFC 2606), like the two below
        "example.org",
        "example.net",
        "domain.com",  # website template placeholders seen on real sites (US-NY, 2026-11-26):
        "mysite.com",  # user@domain.com, info@mysite.com, yours@email.com
        "email.com",
        "yourdomain.com",
    }
)
"""Addresses at these domains are template text, not a way to reach the business."""

TRACKING_EMAIL_HOSTS = ("sentry.io", "sentry.wixpress.com", "sentry-next.wixpress.com")
"""Error-tracking keys in page scripts look like addresses (`<key>@sentry.wixpress.com` on every
Wix site); a subdomain matches too."""

PLACEHOLDER_LOCAL_PARTS = frozenset({"user", "name", "you", "your", "yourname", "email"})
"""Local parts of template addresses (user@, name@, you@). They mark an address as a placeholder
only together with a template-looking domain (`TEMPLATE_DOMAIN`), never at a real provider."""

TEMPLATE_DOMAIN = re.compile(r"^(your|my)[a-z]*\.[a-z]{2,}$|^(company|website|site|business)\.")
"""yourcompany.com, mysite.net, company.com: domains of example addresses in templates."""

GLUED_PHONE = re.compile(r"^(?:\(?\d{3}\)?[-. ]?)?\d{3}[-.]\d{4}(?=[a-z])|^\d{5,}(?=[a-z])")
"""A phone number (401-555-0123, 555-0123) or a ZIP code (10009) written right before the address
in the page text, so the address pattern took it into the local part: `555-0123info@x.com`."""

_ADDRESS = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")
_GLUED_TEXT = re.compile(r"[a-z]+|\.[a-z]{3,}")
"""Letters right after the domain (gmail.comtel) or a dotted part longer than a country code."""

STORE_PATH_SEGMENTS = frozenset(
    {"shop", "store", "cart", "checkout", "products", "product", "collections"}
)
"""A whole path segment (an extension such as .html aside) that shows pages for sale: Shopify's
/collections/ and /products/, /cart, /checkout, a /shop or /store page. Never part of a word:
/barbershop, /barber-shop and /our-shop do not count."""

COMMERCE_PATH_SEGMENTS = frozenset({"product-category", "product-page"})
"""Platform path segments of product pages: WooCommerce's default category base
(`product-category`) and Wix Stores product pages (`product-page`)."""

STORE_HOST_LABELS = frozenset({"shop", "store"})
"""A shop subdomain of the business's own domain: shop.example-salon.com."""

_PAGE_EXTENSION = re.compile(r"\.(html?|php|aspx?)$")


def clean_email(value: str) -> str | None:
    """The address to trust, or None for a placeholder, tracking key or malformed address. A
    phone number or ZIP code glued before the address is cut off."""
    address = GLUED_PHONE.sub("", value.strip().lower())
    if not _ADDRESS.fullmatch(address):
        return None
    local, host = address.rsplit("@", 1)
    if host in PLACEHOLDER_EMAIL_DOMAINS:
        return None
    if any(host == h or host.endswith(f".{h}") for h in TRACKING_EMAIL_HOSTS):
        return None
    if local in PLACEHOLDER_LOCAL_PARTS and TEMPLATE_DOMAIN.search(host):
        return None
    if _malformed_host(host):
        return None
    return address


def _malformed_host(host: str) -> bool:
    """A repeated top-level domain (gmail.com.com), or a free email provider's domain with text
    glued after it (gmail.comtel, gmail.com.como) that is not itself a known provider domain:
    a country code (yahoo.com.sg) is not glued text."""
    labels = host.split(".")
    if len(labels) >= 3 and labels[-1] == labels[-2]:
        return True
    if host in FREE_EMAIL_DOMAINS:
        return False
    return any(
        host[:cut] in FREE_EMAIL_DOMAINS and _GLUED_TEXT.fullmatch(host[cut:])
        for cut in range(len(host) - 1, 3, -1)
    )


def sells_online(url: str, site_domains: tuple[str, ...]) -> bool:
    """`url` is a page for sale on the business's own website: on one of `site_domains` (the
    domain and its redirect target; any host when empty) or a subdomain, with a store path segment
    or a shop subdomain."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    if site_domains and not any(host == d or host.endswith(f".{d}") for d in site_domains):
        return False
    if host.split(".", 1)[0] in STORE_HOST_LABELS and host not in site_domains:
        return True
    segments = [_PAGE_EXTENSION.sub("", s) for s in unquote(parts.path).lower().split("/")]
    return any(s in STORE_PATH_SEGMENTS or s in COMMERCE_PATH_SEGMENTS for s in segments)
