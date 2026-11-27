"""Assemble the content of a website: page texts for the model, the corpus for quote checks,
signals, and the hash of the exact model input (`content_hash`).

Website content is wrapped in delimited blocks labelled as untrusted data, and fake delimiters
inside the content are removed, so a page cannot break out of its block (prompt injection).
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from openleadscore.enrich.fit.answers import Page, PageSignal
from openleadscore.enrich.fit.fetch.extract import page_text, truncate
from openleadscore.enrich.fit.fetch.signals import (
    AssociationHit,
    Mention,
    find_associations,
    find_mentions,
    scan_text,
)
from openleadscore.enrich.fit.page_scan import PageScan

OPEN = "<<<UNTRUSTED_WEB_CONTENT"
CLOSE = "<<<END_UNTRUSTED_WEB_CONTENT>>>"
_DELIMITER = re.compile(r"<<<\s*(END_)?UNTRUSTED_WEB_CONTENT\s*(>>>)?", re.I)
MIN_TEXT_CHARS = 200
"""Fewer characters over all page texts means the website is nearly empty."""


@dataclass(frozen=True, slots=True)
class HtmlPage:
    """A downloaded page: its final URL (after redirects) and its HTML."""

    url: str
    html: str


@dataclass(frozen=True, slots=True)
class SiteContent:
    """Everything the fit stage uses from one website."""

    domain: str
    texts: tuple[tuple[str, str], ...]
    """(URL, text cut to the token budget) per page, for the model."""
    methods: tuple[str, ...]
    """How each text was extracted: "trafilatura" or "visible"."""
    mentions: tuple[Mention, ...]
    associations: tuple[AssociationHit, ...]
    page: Page
    """Full texts and scan texts, normalized, with association signals: for the quote checks."""
    redirected_to: str | None = None
    model_input: str = field(init=False)
    content_hash: str = field(init=False)

    def __post_init__(self) -> None:
        text = build_model_input(
            self.domain, self.texts, self.mentions, self.redirected_to, self.associations
        )
        object.__setattr__(self, "model_input", text)
        object.__setattr__(self, "content_hash", content_hash(text))

    @property
    def nearly_empty(self) -> bool:
        return sum(len(text) for _, text in self.texts) < MIN_TEXT_CHARS


def sanitize(text: str) -> str:
    """Replace fake delimiters in website content."""
    return _DELIMITER.sub("[removed delimiter]", text)


def build_model_input(
    domain: str,
    texts: Sequence[tuple[str, str]],
    mentions: Sequence[Mention],
    redirected_to: str | None = None,
    associations: Sequence[AssociationHit] = (),
) -> str:
    """The data sent to the model: the domain, each page in an untrusted block, the mentions found
    in the raw HTML, and association links and images (only when there are any)."""
    parts = [f"Domain being researched: {domain}"]
    if redirected_to:
        parts.append(f"The website of {domain} redirects to: {redirected_to}")
    parts.append("")
    for url, text in texts:
        parts += [f"{OPEN} url={url}>>>", sanitize(text), CLOSE, ""]
    parts.append("Brand mentions found in the raw HTML (also untrusted data):")
    if mentions:
        parts += [
            f"{OPEN} url={m.url}>>>\n[{m.name}] {sanitize(m.snippet)}\n{CLOSE}" for m in mentions
        ]
    else:
        parts.append("(none)")
    if associations:
        parts.append(
            "Association signals found in the raw HTML, links and images (also untrusted):"
        )
        parts += [
            f"{OPEN} url={a.url}>>>\n[{a.kind}] {a.name}: {sanitize(a.detail)}\n{CLOSE}"
            for a in associations
        ]
    return "\n".join(parts)


def content_hash(model_input: str) -> str:
    """SHA-256 of the exact model input: the same hash means the model saw the same website."""
    return hashlib.sha256(model_input.encode("utf-8")).hexdigest()


def assemble(
    domain: str, pages: Sequence[HtmlPage], scan: PageScan, redirected_to: str | None = None
) -> SiteContent:
    """Extract and scan the downloaded pages of `domain` (home page first)."""
    texts: list[tuple[str, str]] = []
    methods: list[str] = []
    mentions: list[Mention] = []
    associations: list[AssociationHit] = []
    corpus: list[str] = []
    for page in pages:
        text, method = page_text(page.html, page.url)
        texts.append((page.url, truncate(text)))
        methods.append(method)
        mentions += find_mentions(
            page.html, page.url, scan.mention_patterns, scan.max_mentions, scan.snippet_chars
        )
        associations += find_associations(
            page.html,
            page.url,
            scan.association_domains,
            scan.association_patterns,
            scan.max_association_hits,
        )
        corpus += [text, scan_text(page.html)]
    signals = [PageSignal(kind=hit.kind, url=hit.url, detail=hit.detail) for hit in associations]
    return SiteContent(
        domain=domain,
        texts=tuple(texts),
        methods=tuple(methods),
        mentions=tuple(mentions),
        associations=tuple(associations),
        page=Page.from_texts(corpus, signals),
        redirected_to=redirected_to,
    )
