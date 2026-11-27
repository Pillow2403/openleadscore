"""Typed helpers around lxml for parsing HTML and selecting elements."""

from typing import cast

import lxml.etree
import lxml.html


def parse_html(html: str) -> lxml.html.HtmlElement | None:
    """The parsed document, or None when lxml cannot read it (empty, or an encoding declaration
    in a text string)."""
    try:
        return cast(lxml.html.HtmlElement, lxml.html.fromstring(html))
    except (ValueError, lxml.etree.ParserError):
        return None


def select(element: lxml.html.HtmlElement, path: str) -> list[lxml.html.HtmlElement]:
    """The elements an XPath expression selects."""
    found = element.xpath(path)
    nodes = found if isinstance(found, list) else []
    return [node for node in nodes if isinstance(node, lxml.html.HtmlElement)]
