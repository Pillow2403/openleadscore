"""Page text for the model: trafilatura's main content, or all visible text when it keeps too
little (shop pages and menus); cut to a token budget."""

import re
import warnings

with warnings.catch_warnings():
    # trafilatura imports urllib3's optional SOCKS support, which warns when PySocks is missing.
    # Its downloader is never used here: pages come from `fetch.http`.
    warnings.simplefilter("ignore")
    import trafilatura

from openleadscore.enrich.fit.fetch.dom import parse_html, select

MAIN_TEXT_MIN_RATIO = 0.4
"""trafilatura must keep at least this share of the visible text, else visible text is used."""
CHARS_PER_TOKEN = 4
"""Rough estimate; real token counts come from the LLM response."""
PAGE_TOKEN_CAP = 3000
"""Each page is cut to about this many tokens (12,000 characters)."""
XML_UNSAFE = re.compile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\ufffe\\uffff]")
"""Characters lxml refuses in text; removed only when parsing fails because of them."""


def visible_text(html: str) -> str:
    """All visible text (menus and footer included) without script, style, noscript or template;
    whitespace collapsed."""
    doc = parse_html(html)
    if doc is None:
        return ""
    try:
        for bad in select(doc, "//script|//style|//noscript|//template"):
            bad.drop_tree()
    except ValueError:
        cleaned = XML_UNSAFE.sub("", html)
        return visible_text(cleaned) if cleaned != html else ""
    return " ".join(doc.text_content().split())


def page_text(html: str, url: str = "") -> tuple[str, str]:
    """(text, method): method is "trafilatura" or "visible"."""
    visible = visible_text(html)
    main = trafilatura.extract(html, url=url or None) or ""
    if len(main) >= MAIN_TEXT_MIN_RATIO * len(visible) and main:
        return main, "trafilatura"
    return visible, "visible"


def truncate(text: str, max_tokens: int = PAGE_TOKEN_CAP) -> str:
    """Cut to the token budget, at a space when one is in the last tenth."""
    limit = max_tokens * CHARS_PER_TOKEN
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    return cut[:space] if space > limit * 0.9 else cut
