"""What readiness signals need from a downloaded website (ADR-0016): the home page's links to shop
pages, and the email addresses and phone numbers on the pages.

Computed from the same pages as the fit content, but kept apart from it: nothing here changes the
texts, the model input or the content hash.
"""

import re
from dataclasses import dataclass
from urllib.parse import unquote

from openleadscore.enrich.fit.fetch.content import HtmlPage
from openleadscore.enrich.fit.fetch.dom import parse_html, select
from openleadscore.enrich.fit.fetch.links import LinkWords, internal_links, link_kind

SHOP = "shop"
_EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", re.IGNORECASE)
_NOT_EMAIL = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
"""Image names such as logo@2x.png look like addresses."""


@dataclass(frozen=True, slots=True)
class Found:
    value: str
    url: str
    """The page it was found on."""


@dataclass(frozen=True, slots=True)
class SiteContacts:
    shop_pages: tuple[str, ...] = ()
    emails: tuple[Found, ...] = ()
    phones: tuple[Found, ...] = ()


def shop_pages(home: HtmlPage, site: str, words: LinkWords) -> tuple[str, ...]:
    """Internal links of the home page whose link kind (as the related-page picker sees it) is
    `shop`, in page order."""
    links = internal_links(home.html, home.url, site)
    return tuple(url for url, label, _ in links if link_kind(url, label, words) == SHOP)


def _emails(doc_text: str, hrefs: list[str]) -> list[str]:
    found = [unquote(h[7:]).split("?")[0].strip() for h in hrefs if h.lower().startswith("mailto:")]
    found += _EMAIL.findall(doc_text)
    return [e.lower() for e in found if _EMAIL.fullmatch(e) and not e.lower().endswith(_NOT_EMAIL)]


def site_contacts(
    home: HtmlPage, pages: list[HtmlPage], site: str, words: LinkWords
) -> SiteContacts:
    """Shop links of the home page, and every email address (mailto: links and addresses in the
    text) and phone number (tel: links, the same digits once) of the usable pages, in page order."""
    emails: dict[str, Found] = {}
    phones: dict[str, Found] = {}
    for page in pages:
        doc = parse_html(page.html)
        if doc is None:
            continue
        hrefs = [a.get("href", "").strip() for a in select(doc, "//a[@href]")]
        for email in _emails(doc.text_content(), hrefs):
            emails.setdefault(email, Found(email, page.url))
        for href in hrefs:
            number = unquote(href[4:]).strip() if href.lower().startswith("tel:") else ""
            if digits := re.sub(r"\D", "", number):
                phones.setdefault(digits, Found(number, page.url))
    return SiteContacts(
        shop_pages(home, site, words), tuple(emails.values()), tuple(phones.values())
    )
