import pytest

from openleadscore.enrich.fit.fetch.antibot import (
    HTML_MARKERS,
    PHRASE_MARKERS,
    URL_MARKERS,
    WEAK_MARKERS,
    WEAK_SIGN_MAX_TEXT_CHARS,
    AntiBotSign,
    Marker,
    find_anti_bot,
)
from openleadscore.enrich.fit.fetch.problems import page_problem

HOME = "https://shop.example/"
MENU = "".join(f'<a href="/{n}">{n.title()}</a>' for n in ("wigs", "toppers", "about", "contact"))
CONTENT = "".join(
    f"<p>Our studio fits medical and fashion wigs, toppers and hair pieces, visit {n}.</p>"
    for n in range(40)
)
CONTACT_FORM = (
    '<form action="/contact"><input name="email"><textarea name="message"></textarea>'
    '<div class="g-recaptcha"><label>I\'m not a robot</label></div><button>Send</button></form>'
)


def page(body: str) -> str:
    return (
        "<!DOCTYPE html><html><head><title>Wig Studio</title></head>"
        f"<body><nav>{MENU}</nav><main>{body}</main><footer>© Wig Studio</footer></body></html>"
    )


def challenge(body: str) -> str:
    return f"<html><head><title>Please wait</title></head><body>{body}</body></html>"


def scan(url: str, html: str) -> AntiBotSign | None:
    return find_anti_bot(url, html.lower())


@pytest.mark.parametrize("marker", URL_MARKERS, ids=lambda m: m.sign)
def test_each_url_marker_blocks(marker: Marker) -> None:
    url = f"https://shop.example/{marker.sign.strip('/')}/x?a=1"
    assert scan(url.upper(), page(CONTENT)) == AntiBotSign(marker.service, "url", marker.sign)


@pytest.mark.parametrize("marker", HTML_MARKERS, ids=lambda m: m.sign)
def test_each_html_marker_blocks_even_a_long_page(marker: Marker) -> None:
    html = page(CONTENT + f'<script src="https://x.example/{marker.sign}.js"></script>')
    assert scan(HOME, html) == AntiBotSign(marker.service, "html", marker.sign)


@pytest.mark.parametrize("marker", PHRASE_MARKERS, ids=lambda m: m.sign)
def test_each_strong_sentence_blocks(marker: Marker) -> None:
    html = challenge(f"<p>{marker.sign.capitalize()} because we detected a security issue.</p>")
    assert scan(HOME, html) == AntiBotSign(marker.service, "html", marker.sign)


@pytest.mark.parametrize("marker", WEAK_MARKERS, ids=lambda m: m.sign)
def test_each_weak_marker_blocks_a_short_page(marker: Marker) -> None:
    html = challenge(f"<p>Please confirm: {marker.sign.replace('&', '&amp;').upper()}.</p>")
    assert scan(HOME, html) == AntiBotSign(marker.service, "text", marker.sign)


def test_a_weak_marker_needs_short_visible_text() -> None:
    filler = "x" * (WEAK_SIGN_MAX_TEXT_CHARS - len("not a robot") - 1)
    assert scan(HOME, f"<p>not a robot {filler}</p>") is None
    assert scan(HOME, f"<p>not a robot {filler[:-1]}</p>") is not None


def test_a_weak_word_outside_the_visible_text_does_not_block() -> None:
    html = challenge("<script>var robot = 'not a robot';</script><p>Wig studio</p>")
    assert scan(HOME, html) is None


def test_a_long_page_with_a_recaptcha_contact_form_is_usable() -> None:
    html = page(CONTENT + CONTACT_FORM)
    assert scan(HOME, html) is None
    assert page_problem(200, html, HOME) is None


def test_an_article_about_bot_protection_is_usable() -> None:
    article = "".join(
        f"<p>Part {n}: shops use bot protection from vendors such as PerimeterX, Cloudflare, "
        "DataDome, Akamai and Imperva. A visitor may be asked to verify that they are not a robot "
        "or to press and hold a button; a human verification step costs some sales.</p>"
        for n in range(12)
    )
    html = page(f"<article><h1>How anti-bot challenges work</h1>{article}</article>")
    assert scan(HOME, html) is None
    assert page_problem(200, html, HOME) is None


def test_an_ordinary_page_is_usable() -> None:
    assert scan(HOME, page(CONTENT)) is None


def test_the_reason_names_service_place_and_marker() -> None:
    sign = AntiBotSign("perimeterx", "url", "px-show")
    assert sign.reason == "anti_bot perimeterx: url 'px-show'"


def test_page_problem_blocks_an_anti_bot_page_with_its_reason() -> None:
    url = "https://www.shop.example/on/demandware.store/Sites-X-Site/default/PX-Show?url=x"
    found = page_problem(200, challenge("<p>Wig studio</p>"), url)
    assert found is not None
    assert found == ("blocked", "anti_bot perimeterx: url 'px-show'")


def test_older_page_signs_come_first() -> None:
    found = page_problem(200, challenge("<p>This domain is for sale. Not a robot?</p>"), HOME)
    assert found is not None and found.code == "parked"
