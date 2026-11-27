"""Anti-bot challenge pages served with HTTP 200 (R-07).

Industry-agnostic, so the markers live in code, not in a ruleset. Strong markers are enough on
their own: they name a challenge URL, the markup of a vendor's challenge or block page, or a
sentence only such a page uses. Weak markers are phrases that a real page can also show (a
contact form with a reCAPTCHA box says "I'm not a robot"), so they count only when the page has
little visible text, as a challenge page does.

Provenance. Seen on real websites in this project (dry run, 2026-11-21): PerimeterX, the
`PX-Show` URL and the sentence "access to this page has been denied". Not yet verified on a real
website in this project: the Cloudflare, DataDome, Akamai and Imperva markers, which come from
those vendors' known challenge and block pages; review them on the first large run (BACKLOG).
"""

from dataclasses import dataclass
from typing import Literal

from openleadscore.enrich.fit.fetch.extract import visible_text

Where = Literal["url", "html", "text"]


@dataclass(frozen=True, slots=True)
class Marker:
    """A lowercase string that gives away a challenge page, and the service it belongs to."""

    service: str
    sign: str


@dataclass(frozen=True, slots=True)
class AntiBotSign:
    """Why a page counts as an anti-bot page: the service, where the marker was and the marker."""

    service: str
    where: Where
    sign: str

    @property
    def reason(self) -> str:
        return f"anti_bot {self.service}: {self.where} {self.sign!r}"


URL_MARKERS = (
    # Salesforce Commerce Cloud's PerimeterX integration redirects the home page to its
    # `PX-Show` challenge pipeline. Verified: seen on real websites (dry run, 2026-11-21).
    Marker("perimeterx", "px-show"),
    # Cloudflare's challenge platform path. Not yet verified on a real website in this project.
    Marker("cloudflare", "/cdn-cgi/challenge-platform/"),
    # Akamai Bot Manager's crypto challenge path. Not yet verified in this project.
    Marker("akamai", "/_sec/cp_challenge/"),
    # DataDome serves its challenge from this host. Not yet verified in this project.
    Marker("datadome", "captcha-delivery.com"),
)
"""Searched in the final URL after redirects."""

HTML_MARKERS = (
    # PerimeterX block page: the captcha container and the captcha script host. Not yet verified
    # in this project (the real pages seen were caught by the URL first).
    Marker("perimeterx", "px-captcha"),
    Marker("perimeterx", "captcha.px-cdn.net"),
    # Cloudflare challenge page ("Just a moment..."): its options object and error element.
    # Not yet verified in this project.
    Marker("cloudflare", "_cf_chl_opt"),
    Marker("cloudflare", "challenge-error-text"),
    # DataDome challenge page: the iframe or script from its challenge host. Not yet verified.
    Marker("datadome", "captcha-delivery.com"),
    # Akamai: the challenge script path and the error host of its "Reference #" block page.
    # Not yet verified in this project.
    Marker("akamai", "/_sec/cp_challenge/"),
    Marker("akamai", "errors.edgesuite.net"),
    # Imperva (Incapsula): the block page text and the challenge iframe query parameter.
    # Not yet verified in this project.
    Marker("imperva", "incapsula incident id"),
    Marker("imperva", "_incapsula_resource?cwudnsai"),
)
"""Searched in the raw HTML (its scanned start, lowercase)."""

PHRASE_MARKERS = (
    # The PerimeterX block page sentence. Verified: seen on a real website (dry run, 2026-11-21).
    Marker("perimeterx", "access to this page has been denied"),
)
"""Strong sentences, searched in the raw HTML."""

WEAK_MARKERS = (
    # The PerimeterX block page ("If you're a human and not a robot", seen on a real website on
    # 2026-11-21) and reCAPTCHA boxes. The other weak phrases are not yet verified in this project.
    Marker("unknown", "not a robot"),
    Marker("unknown", "are you a robot"),
    Marker("unknown", "are you a human"),
    # PerimeterX "Press & Hold" human challenge.
    Marker("perimeterx", "press & hold"),
    Marker("unknown", "human verification"),
    Marker("unknown", "verify you are human"),
)
"""Searched in the visible text, and only when that text is short."""

WEAK_SIGN_MAX_TEXT_CHARS = 1_500
"""A weak marker counts only below this many characters of visible text.

A challenge page shows one short notice (the PerimeterX page seen live had 693 characters of main
text). A real page carries its menu, content and footer as well, which together go well beyond
this; a page under the nearly-empty limit (200 characters) is rejected anyway.
"""


def find_anti_bot(url: str, scanned_html: str) -> AntiBotSign | None:
    """The first marker found: URL, then HTML, then strong sentences, then weak phrases.

    `scanned_html` is the lowercase start of the page that the other page signs search.
    """
    lowered_url = url.lower()
    for marker in URL_MARKERS:
        if marker.sign in lowered_url:
            return AntiBotSign(marker.service, "url", marker.sign)
    for marker in (*HTML_MARKERS, *PHRASE_MARKERS):
        if marker.sign in scanned_html:
            return AntiBotSign(marker.service, "html", marker.sign)
    # The last word survives HTML escaping ("press &amp; hold"), so it is a cheap first filter.
    if not any(marker.sign.split()[-1] in scanned_html for marker in WEAK_MARKERS):
        return None
    text = visible_text(scanned_html)
    if len(text) >= WEAK_SIGN_MAX_TEXT_CHARS:
        return None
    for marker in WEAK_MARKERS:
        if marker.sign in text:
            return AntiBotSign(marker.service, "text", marker.sign)
    return None
