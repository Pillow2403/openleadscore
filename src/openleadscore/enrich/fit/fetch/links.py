"""Choose the related pages of a website from the internal links of its home page.

Links are matched by kind (about, brands, shop, services) against words in many languages, in the
decoded URL path or in the link text (not English only). Each kind first
gives one page, then further pages are added. Without any match, the first internal links in
`<nav>` or `<header>` are used.
"""

from collections.abc import Mapping, Sequence
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

from openleadscore.enrich.fit.fetch.dom import parse_html, select
from openleadscore.enrich.fit.fetch.urls import same_site

MAX_RELATED_PAGES = 3
NAV_FALLBACK = True
SKIPPED_EXTENSIONS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".pdf",
    ".zip",
    ".mp4",
    ".svg",
    ".webp",
    ".css",
)

LinkWords = Mapping[str, Sequence[str]]
"""Page kind -> lower-case words; kinds are tried in this order."""


def internal_links(html: str, base_url: str, domain: str) -> list[tuple[str, str, bool]]:
    """(absolute URL, link text, inside nav/header) in page order, each URL once."""
    doc = parse_html(html)
    if doc is None:
        return []
    seen = {urldefrag(base_url)[0].rstrip("/")}
    links = []
    for anchor in select(doc, "//a[@href]"):
        url = urldefrag(urljoin(base_url, anchor.get("href", "").strip()))[0]
        key = url.rstrip("/")
        if not url.startswith("http") or key in seen or not same_site(url, domain):
            continue
        if urlsplit(url).path.lower().endswith(SKIPPED_EXTENSIONS):
            continue
        seen.add(key)
        in_nav = bool(anchor.xpath("ancestor::nav or ancestor::header"))
        links.append((url, " ".join(anchor.text_content().split()).lower(), in_nav))
    return links


def link_kind(url: str, label: str, words: LinkWords) -> str | None:
    """The first kind with a word in the decoded path or in the link text."""
    path = unquote(urlsplit(url).path).lower()
    for kind, kind_words in words.items():
        if any(word in path or word in label for word in kind_words):
            return kind
    return None


def pick_related(html: str, base_url: str, domain: str, words: LinkWords) -> list[str]:
    """At most MAX_RELATED_PAGES internal URLs worth reading."""
    links = internal_links(html, base_url, domain)
    by_kind: dict[str, list[str]] = {}
    for url, label, _ in links:
        kind = link_kind(url, label, words)
        if kind:
            by_kind.setdefault(kind, []).append(url)
    picked = [urls[0] for urls in by_kind.values()]
    extra = [url for urls in by_kind.values() for url in urls[1:]]
    picked += [url for url in extra if url not in picked]
    if not picked and NAV_FALLBACK:
        picked = [url for url, _, in_nav in links if in_nav]
    return picked[:MAX_RELATED_PAGES]
