"""Turn a downloaded body into text (R-05).

The charset is the first of:

1. a byte order mark (UTF-8, UTF-16 or UTF-32);
2. a non-empty, known charset in the Content-Type header;
3. a known charset in a `<meta charset>` or `<meta http-equiv="Content-Type">` tag within the
   first 2 KB;
4. detection from the bytes (charset-normalizer);
5. UTF-8.

A byte order mark comes first, before the header, as in the HTML standard; it is not part of the
text (the leading U+FEFF is dropped). Undecodable bytes become U+FFFD. The original system decoded
`text/html` without a header charset as ISO-8859-1 (the `requests` default), which garbled accented
text and made quotes fail.
"""

import codecs
import re

from charset_normalizer import detect

META_SCAN_BYTES = 2048
_STRIP = "\"' "
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)
_META_CHARSET = re.compile(rb"""<meta\s[^>]*?charset\s*=\s*["']?\s*([A-Za-z0-9._:-]+)""", re.I)


def known(charset: str | None) -> str | None:
    """`charset` when Python can decode it; otherwise None."""
    if not charset:
        return None
    try:
        codecs.lookup(charset)
    except LookupError:
        return None
    return charset


def bom_charset(content: bytes) -> str | None:
    """The codec named by a byte order mark at the start of `content`."""
    return next((name for bom, name in _BOMS if content.startswith(bom)), None)


def header_charset(content_type: str | None) -> str | None:
    """The `charset` parameter of a Content-Type header, as written (None when absent or empty)."""
    if not content_type:
        return None
    for param in content_type.split(";")[1:]:
        key, equals, value = param.strip().partition("=")
        if equals and key.strip(_STRIP).lower() == "charset":
            return value.strip(_STRIP) or None
    return None


def meta_charset(content: bytes) -> str | None:
    """The charset declared by a `<meta>` tag in the first META_SCAN_BYTES bytes."""
    match = _META_CHARSET.search(content[:META_SCAN_BYTES])
    return match.group(1).decode("ascii") if match else None


def body_charset(content: bytes, content_type: str | None) -> str:
    """The charset to decode `content` with, following the order above."""
    return (
        bom_charset(content)
        or known(header_charset(content_type))
        or known(meta_charset(content))
        or known(detect(content)["encoding"])
        or "utf-8"
    )


def decode_body(content: bytes, content_type: str | None) -> str:
    """The body as text."""
    if not content:
        return ""
    return str(content, body_charset(content, content_type), errors="replace")


def is_html(content_type: str | None) -> bool:
    """The body is read as HTML unless the header names another type (a missing header is HTML)."""
    return "html" in (content_type if content_type is not None else "html")
