import codecs

import pytest

from openleadscore.enrich.fit.fetch.decode import (
    body_charset,
    bom_charset,
    decode_body,
    header_charset,
    is_html,
    known,
    meta_charset,
)

TEXT = "Perücken für Damen: 1.250 € (Größe M)"
UTF8 = TEXT.encode()


@pytest.mark.parametrize(
    ("header", "charset"),
    [
        ("text/html; charset=utf-8", "utf-8"),
        ('text/html; Charset="UTF-8"', "UTF-8"),
        ("text/html;charset='windows-1252'", "windows-1252"),
        ("text/html; format=flowed; charset=latin-1", "latin-1"),
        ("text/html", None),
        ("text/html; charset=", None),
        ("text/html; charset", None),
        ("application/json", None),
        ("", None),
        (None, None),
    ],
)
def test_header_charset(header: str | None, charset: str | None) -> None:
    assert header_charset(header) == charset


@pytest.mark.parametrize(
    ("body", "charset"),
    [
        (b'<meta charset="windows-1252">', "windows-1252"),
        (b"<META CHARSET=utf-8>", "utf-8"),
        (b"<meta charset = ' iso-8859-2 '>", "iso-8859-2"),
        (b'<meta http-equiv="Content-Type" content="text/html; charset=shift_jis">', "shift_jis"),
        (b'<meta name="x" content="y">', None),
        (b"<p>charset=utf-8</p>", None),
        (b" " * 2048 + b'<meta charset="windows-1252">', None),
    ],
)
def test_meta_charset_in_the_first_2_kb(body: bytes, charset: str | None) -> None:
    assert meta_charset(body) == charset


@pytest.mark.parametrize(
    ("bom", "charset"),
    [
        (codecs.BOM_UTF8, "utf-8-sig"),
        (codecs.BOM_UTF16_LE, "utf-16"),
        (codecs.BOM_UTF16_BE, "utf-16"),
        (codecs.BOM_UTF32_LE, "utf-32"),
        (codecs.BOM_UTF32_BE, "utf-32"),
        (b"", None),
    ],
)
def test_bom(bom: bytes, charset: str | None) -> None:
    assert bom_charset(bom + b"<p>x</p>") == charset


def test_known_charsets() -> None:
    assert known("utf-8") == "utf-8"
    assert known("no-such-charset") is None
    assert known("") is None and known(None) is None


def test_bom_wins_over_header_and_meta() -> None:
    body = codecs.BOM_UTF8 + b'<meta charset="latin-1">' + UTF8
    assert decode_body(body, "text/html; charset=latin-1") == '<meta charset="latin-1">' + TEXT


def test_utf_16_with_bom() -> None:
    assert decode_body(TEXT.encode("utf-16"), "text/html; charset=latin-1") == TEXT


@pytest.mark.parametrize("codec", ["utf-8-sig", "utf-16", "utf-16-be", "utf-32", "utf-32-be"])
def test_the_byte_order_mark_is_not_content(codec: str) -> None:
    body = ("\ufeff" if codec.endswith("-be") else "") + TEXT
    assert decode_body(body.encode(codec), "text/html; charset=utf-8") == TEXT


def test_header_charset_wins_over_meta() -> None:
    body = b'<meta charset="utf-8">' + TEXT.encode("cp1252")
    assert decode_body(body, "text/html; charset=cp1252") == '<meta charset="utf-8">' + TEXT


def test_meta_charset_when_the_header_has_none() -> None:
    body = b'<meta charset="windows-1252">' + TEXT.encode("cp1252")
    assert decode_body(body, "text/html") == '<meta charset="windows-1252">' + TEXT


def test_unknown_header_charset_falls_through_to_meta() -> None:
    body = b'<meta charset="windows-1252">' + TEXT.encode("cp1252")
    assert body_charset(body, "text/html; charset=bogus") == "windows-1252"


def test_unknown_meta_charset_falls_through_to_detection() -> None:
    body = (
        b'<meta charset="bogus">' + ("<p>Perücken für Damen und Herren, Größen</p>" * 20).encode()
    )
    assert "Perücken" in decode_body(body, "text/html")


def test_detection_without_any_declaration() -> None:
    body = ("<p>Perücken für Damen und Herren, Größen und Farben</p>" * 20).encode()
    assert decode_body(body, "text/html") == body.decode()


def test_utf_8_when_detection_finds_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    from openleadscore.enrich.fit.fetch import decode

    monkeypatch.setattr(decode, "detect", lambda content: {"encoding": None})
    assert body_charset("für".encode(), None) == "utf-8"
    assert decode_body("für".encode(), None) == "für"


def test_accented_utf_8_without_charset_is_no_longer_latin_1() -> None:
    assert decode_body(UTF8, "text/html") == TEXT


def test_undecodable_bytes_become_replacement_characters() -> None:
    assert decode_body(b"caf\xe9", "text/html; charset=utf-8") == "caf�"


def test_empty_body() -> None:
    assert decode_body(b"", "text/html") == ""


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("text/html", True),
        ("application/xhtml+xml", True),
        (None, True),
        ("", False),
        ("application/pdf", False),
    ],
)
def test_is_html(header: str | None, expected: bool) -> None:
    assert is_html(header) is expected
