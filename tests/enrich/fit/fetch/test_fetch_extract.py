import pytest

from openleadscore.enrich.fit.fetch import extract
from openleadscore.enrich.fit.fetch.extract import page_text, truncate, visible_text

ARTICLE = (
    "<html><head><title>Wig studio</title><style>p{}</style></head><body>"
    "<nav>Home Shop About</nav><article>"
    + "".join(
        f"<p>Paragraph {i}: we fit custom human hair wigs for every client.</p>" for i in range(30)
    )
    + "</article><footer>Contact</footer><script>var x = 1;</script></body></html>"
)


def test_visible_text_drops_scripts_and_styles_and_collapses_spaces() -> None:
    text = visible_text(
        "<p>Hello\n  <b>wig</b> world</p><script>bad()</script><style>.x{}</style>"
        "<noscript>no</noscript><template>t</template>"
    )
    assert text == "Hello wig world"


def test_visible_text_of_unparsable_html_is_empty() -> None:
    assert visible_text("") == ""


@pytest.mark.parametrize("bad", ["\x0b", "\x0c", "\x1f", "\ufffe", "\uffff"])
def test_xml_unsafe_characters_are_removed_when_they_break_parsing(bad: str) -> None:
    assert visible_text(f"<p>Wigs<script>x</script>{bad} Toppers</p>") == "Wigs Toppers"


def test_other_parse_errors_give_no_text(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*args: object) -> list[object]:
        raise ValueError("not XML compatible")

    monkeypatch.setattr(extract, "select", broken)
    assert visible_text("<p>clean</p>") == ""


def test_main_text_from_trafilatura_when_it_keeps_enough() -> None:
    text, method = page_text(ARTICLE, "https://shop.example/")
    assert method == "trafilatura"
    assert "Paragraph 0" in text and "var x" not in text


def test_visible_text_when_trafilatura_keeps_too_little() -> None:
    menu = "".join(f'<li><a href="/m{i}">Wig model {i}</a></li>' for i in range(60))
    article = (
        "<article><p>" + "We fit custom human hair wigs in our studio. " * 3 + "</p></article>"
    )
    text, method = page_text(f"<html><body><nav><ul>{menu}</ul></nav>{article}</body></html>")
    assert method == "visible"
    assert text.startswith("Wig model 0Wig model 1")  # list items are joined as lxml reads them


def test_truncate_keeps_short_text() -> None:
    assert truncate("short text", max_tokens=10) == "short text"


def test_truncate_cuts_at_a_late_space() -> None:
    assert truncate("a" * 11 + " bbbb", max_tokens=3) == "a" * 11


def test_truncate_cuts_mid_word_without_a_late_space() -> None:
    assert truncate("a " + "b" * 20, max_tokens=3) == "a " + "b" * 10
