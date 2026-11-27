"""Signs in the raw HTML besides the page text: value mentions (such as brand names) and
association links or logos.

Mentions are searched in the raw HTML, menus and link paths included, because extracted main text
drops menus. A link or logo does not prove membership (it may be a "learn more" link): it is data
for the model and for the quote check, which still decide.
"""

import html as html_lib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal
from urllib.parse import unquote, urljoin, urlsplit

import lxml.html

from openleadscore.enrich.fit.fetch.dom import parse_html, select
from openleadscore.enrich.fit.fetch.urls import registrable

_TAG = re.compile(r"<script.*?</script>|<style.*?</style>|<[^>]+>", re.S | re.I)
_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.I)


@dataclass(frozen=True, slots=True)
class Mention:
    """A value named in the raw HTML of a page, with the text around it."""

    name: str
    url: str
    snippet: str


@dataclass(frozen=True, slots=True)
class AssociationHit:
    """A link to an association's domain, or an image naming an association.

    `detail` is the link target, or the image's alt text, title and file name.
    """

    name: str
    kind: Literal["link", "image"]
    url: str
    detail: str


def scan_text(html: str) -> str:
    """Text to scan: visible text (tags removed) plus every `href` path.

    A path such as /collections/jon-renau also shows a brand in the product menu.
    """
    text = html_lib.unescape(_TAG.sub(" ", html))
    hrefs = " ".join(_HREF.findall(html))
    return " ".join(f"{text} {hrefs}".split())


def find_mentions(
    html: str, url: str, patterns: Mapping[str, str], max_per_name: int, snippet_chars: int
) -> list[Mention]:
    """Each match of each pattern (case-insensitive, at most `max_per_name` each), in pattern order,
    with `snippet_chars` characters on each side."""
    text = scan_text(html)
    mentions = []
    for name, pattern in patterns.items():
        for match in list(re.finditer(pattern, text, re.I))[:max_per_name]:
            start = max(0, match.start() - snippet_chars)
            mentions.append(Mention(name, url, text[start : match.end() + snippet_chars]))
    return mentions


def _association_of_host(host: str, domains: Mapping[str, str]) -> str | None:
    host = registrable(host)
    for domain, name in domains.items():
        if host == domain or host.endswith(f".{domain}"):
            return name
    return None


def _association_of_text(text: str, name_patterns: Mapping[str, str]) -> str | None:
    for name, pattern in name_patterns.items():
        if re.search(pattern, text, re.I):
            return name
    return None


def _image_detail(img: lxml.html.HtmlElement) -> str:
    src = img.get("src") or img.get("data-src") or ""
    filename = unquote(PurePosixPath(urlsplit(src).path).name)
    parts = [f"alt: {img.get('alt', '')}", f"title: {img.get('title', '')}", f"file: {filename}"]
    return "; ".join(part for part in parts if not part.endswith(": "))


def find_associations(
    html: str,
    page_url: str,
    domains: Mapping[str, str],
    name_patterns: Mapping[str, str],
    max_hits: int,
) -> list[AssociationHit]:
    """Links to an association domain, then images naming an association (at most `max_hits`)."""
    doc = parse_html(html)
    if doc is None:
        return []
    hits = []
    for anchor in select(doc, "//a[@href]"):
        target = urljoin(page_url, anchor.get("href", "").strip())
        if name := _association_of_host(urlsplit(target).hostname or "", domains):
            hits.append(AssociationHit(name, "link", page_url, target))
    for img in select(doc, "//img"):
        detail = _image_detail(img)
        if name := _association_of_text(detail, name_patterns):
            hits.append(AssociationHit(name, "image", page_url, detail))
    return hits[:max_hits]
