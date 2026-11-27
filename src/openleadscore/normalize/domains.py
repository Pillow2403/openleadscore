"""Domains that are not a shop's own website: platforms and personal email providers.

Industry-agnostic, so the lists live in code, not in a ruleset. Ported 1:1 from the original
(`cleaning.py` and `config.py`); the original used them to choose the research domain of a contact
and to refuse a website that redirects to such a domain (R-09). R-13 adds booking platforms whose
pages salons use instead of a website of their own.
"""

import re
from importlib import resources

PLATFORM_DOMAINS = (
    # Social networks
    "instagram.com",
    "facebook.com",
    "fb.com",
    "fb.me",
    "tiktok.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "youtu.be",
    "linkedin.com",
    "pinterest.com",
    "vk.com",
    "naver.com",
    "line.me",
    "wa.me",
    "whatsapp.com",
    # Maps, search
    "google.com",
    "goo.gl",
    "g.page",
    "bing.com",
    # Directories, reviews
    "yelp.com",
    "hotpepper.jp",
    "yellowpages.com",
    "tripadvisor.com",
    "nextdoor.com",
    "mapquest.com",
    # Booking, marketplaces
    "styleseat.com",
    "vagaro.com",
    "booksy.com",
    "fresha.com",
    "schedulicity.com",
    "etsy.com",
    "amazon.com",
    "ebay.com",
    # Booking pages on a platform's own domain (R-13, sources checked 2026-11-24). Only domains
    # where a shop's page is the platform's subdomain or path; a shop's own domain pointing to
    # one of them never matches. Website builders (Wix, Squarespace, Square Online) are not here.
    # GlossGenius booking sites, <name>.glossgenius.com (https://glossgenius.com/online-booking;
    # three US-NY OpenStreetMap places, 2026-11-24).
    "glossgenius.com",
    # Squire barbershop booking, getsquire.com/booking/book/<shop> (https://getsquire.com/; a
    # US-NY OpenStreetMap place, 2026-11-24).
    "getsquire.com",
    # Setmore booking pages, <name>.setmore.com; custom domains are not supported
    # (https://support.setmore.com/en/articles/6205357-your-booking-page-url).
    "setmore.com",
    # Acuity Scheduling pages, <name>.as.me or app.acuityscheduling.com
    # (https://help.acuityscheduling.com/hc/articles/47575509977997).
    "as.me",
    "acuityscheduling.com",
    # Zenoti webstore booking, <org>.zenoti.com/webstoreNew (https://help.zenoti.com/en/
    # consumer-experience/webstore/admin-tasks-for-deep-linking.html).
    "zenoti.com",
    # Link-in-bio
    "linktr.ee",
    "linkin.bio",
    "beacons.ai",
)
"""Social networks, maps, directories, booking sites, marketplaces and link-in-bio pages. A domain
matches when it is one of these or a subdomain ("facebook.com" matches "m.facebook.com")."""

ISP_DOMAIN_SUFFIXES = (
    "rr.com",
    "roadrunner.com",
    "twc.com",
    "charter.net",
    "comcast.net",
    "att.net",
    "sbcglobal.net",
    "bellsouth.net",
    "pacbell.net",
    "swbell.net",
    "ameritech.net",
    "prodigy.net",
    "flash.net",
    "verizon.net",
    "cox.net",
    "earthlink.net",
    "mindspring.com",
    "optonline.net",
    "optimum.net",
    "frontier.com",
    "frontiernet.net",
    "centurylink.net",
    "centurytel.net",
    "embarqmail.com",
    "q.com",
    "qwest.net",
    "windstream.net",
    "suddenlink.net",
    "mediacombb.net",
    "wowway.com",
    "cableone.net",
    "juno.com",
    "netzero.net",
    "netzero.com",
)
"""US internet-provider email domains, matched with their subdomains ("rr.com" matches
"rochester.rr.com")."""

FREE_EMAIL_DOMAINS_EXTRA = frozenset(
    {
        # Google
        "gmail.com",
        "googlemail.com",
        # Yahoo
        "yahoo.com",
        "yahoo.co.uk",
        "yahoo.ca",
        "yahoo.com.au",
        "yahoo.co.in",
        "yahoo.in",
        "yahoo.fr",
        "yahoo.de",
        "yahoo.es",
        "yahoo.it",
        "yahoo.com.mx",
        "yahoo.com.br",
        "yahoo.co.jp",
        "ymail.com",
        "rocketmail.com",
        # Microsoft
        "hotmail.com",
        "hotmail.co.uk",
        "hotmail.ca",
        "hotmail.com.au",
        "hotmail.fr",
        "hotmail.de",
        "hotmail.it",
        "hotmail.es",
        "outlook.com",
        "outlook.co.uk",
        "outlook.fr",
        "outlook.de",
        "outlook.es",
        "live.com",
        "live.co.uk",
        "live.ca",
        "live.com.au",
        "live.fr",
        "windowslive.com",
        "msn.com",
        # Others
        "aol.com",
        "aim.com",
        "icloud.com",
        "me.com",
        "mac.com",
        "protonmail.com",
        "proton.me",
        "gmx.com",
        "gmx.de",
        "web.de",
        "mail.com",
        "qq.com",
        "163.com",
        "126.com",
        "naver.com",
        "yandex.ru",
        "mail.ru",
        # Public email providers that the original found missing from the list
        "t-online.de",
        "libero.it",
        "orange.fr",
        "virgilio.it",
        "btinternet.com",
        "hanmail.net",
        "wp.pl",
        "bk.ru",
        "skynet.be",
        "freenet.de",
        "telenet.be",
        "alice.it",
        "bluewin.ch",
        "arcor.de",
        "otenet.gr",  # not in the Kikobeats list
        "yahoo.com.sg",
        "outlook.be",
        "inbox.lv",
        "outlook.it",
    }
)
"""Free email domains added by the original on top of the Kikobeats list (exact match)."""


def load_free_email_domains() -> frozenset[str]:
    """The packaged Kikobeats list (blank lines and `#` comments skipped)."""
    text = resources.files(__package__).joinpath("data/free_email_domains.txt").read_text("utf-8")
    lines = (line.strip().lower() for line in text.splitlines())
    return frozenset(line for line in lines if line and not line.startswith("#"))


FREE_EMAIL_DOMAINS = load_free_email_domains() | FREE_EMAIL_DOMAINS_EXTRA

DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*$")
"""A lower-case domain name, as written in a domains file or a ruleset."""

_HOST = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")


def matches_suffix(domain: str, suffixes: tuple[str, ...]) -> bool:
    """`domain` is one of `suffixes` or a subdomain of one."""
    return any(domain == suffix or domain.endswith("." + suffix) for suffix in suffixes)


def is_personal_domain(domain: str) -> bool:
    """A free email or internet-provider domain: no business behind it."""
    return domain in FREE_EMAIL_DOMAINS or matches_suffix(domain, ISP_DOMAIN_SUFFIXES)


def website_domain(url: str | None) -> str | None:
    """The domain of a website URL (no scheme, "www.", path, query or port).

    None when it is not a valid host name or belongs to a platform (`PLATFORM_DOMAINS`).
    """
    host = _host(url)
    if not _HOST.match(host) or matches_suffix(host, PLATFORM_DOMAINS):
        return None
    return host


PLATFORM = "platform"
PERSONAL_EMAIL = "personal_email"


def not_company_website(website: str) -> str | None:
    """Why a website (a URL or a bare domain) is not a shop's own (R-10): `PLATFORM` when its host
    is a platform or a subdomain of one, `PERSONAL_EMAIL` when it is a personal email domain; None
    otherwise. The original never chose such a domain to research."""
    host = _host(website)
    if matches_suffix(host, PLATFORM_DOMAINS):
        return PLATFORM
    if is_personal_domain(host):
        return PERSONAL_EMAIL
    return None


def _host(url: str | None) -> str:
    """The lower-case host of a URL or domain, without scheme, "www.", path, query or port."""
    host = re.sub(r"^[a-z][a-z0-9+.-]*://", "", str(url or "").strip().lower())
    return re.split(r"[/?#:]", host, maxsplit=1)[0].removeprefix("www.")
