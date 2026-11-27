from openleadscore.enrich.fit.fetch.links import internal_links, link_kind, pick_related
from openleadscore.enrich.fit.page_scan import page_scan
from support import wig

BASE = "https://shop.example/"
US = page_scan(wig(), "US").link_words
EU = page_scan(wig(), "EU").link_words


def html(*anchors: str, nav: str = "") -> str:
    return f"<html><body><nav>{nav}</nav><main>{''.join(anchors)}</main></body></html>"


def a(href: str, text: str = "link") -> str:
    return f'<a href="{href}">{text}</a>'


def test_internal_links_absolute_unique_and_ordered() -> None:
    page = html(
        a("/about-us", "About  Us"),
        a("https://shop.example/about-us/"),
        a("https://www.shop.example/shop#top", "Shop"),
        a("https://other.example/about"),
        a("mailto:info@shop.example"),
        a("/"),
        a("/catalog.pdf"),
        a("/Logo.PNG"),
        a("  /services  ", "Services"),
    )
    assert internal_links(page, BASE, "shop.example") == [
        ("https://shop.example/about-us", "about us", False),
        ("https://www.shop.example/shop", "shop", False),
        ("https://shop.example/services", "services", False),
    ]


def test_links_in_nav_or_header_are_marked() -> None:
    page = f"<header>{a('/a')}</header>{html(a('/b'), nav=a('/c'))}"
    assert [in_nav for *_, in_nav in internal_links(page, BASE, "shop.example")] == [
        True,
        True,
        False,
    ]


def test_unparsable_html_has_no_links() -> None:
    assert internal_links("", BASE, "shop.example") == []
    assert (
        internal_links('<?xml version="1.0" encoding="utf-8"?><a href="/x">x</a>', BASE, "x") == []
    )


def test_kind_matches_decoded_path_or_text_in_kind_order() -> None:
    assert link_kind("https://shop.example/%C3%BCber-uns", "", US) == "about"
    assert link_kind("https://shop.example/x", "our brands", US) == "brands"
    assert link_kind("https://shop.example/about-our-wigs", "", US) == "about"
    assert link_kind("https://shop.example/x", "contact", US) is None


def test_industry_words_from_the_ruleset_apply_in_every_region() -> None:
    assert link_kind("https://shop.example/perücke", "", US) == "shop"
    assert link_kind("https://shop.example/x", "ウィッグ", US) == "shop"


def test_language_words_apply_only_in_regions_with_that_language() -> None:
    for path, label in [("/x", "über uns"), ("/haarteil", ""), ("/x", "usługi"), ("/x", "marchi")]:
        assert link_kind("https://shop.example" + path, label, US) is None
        assert link_kind("https://shop.example" + path, label, EU) is not None


def test_one_page_per_kind_first_then_more() -> None:
    page = html(
        a("/shop/wigs"),
        a("/shop/toppers"),
        a("/about"),
        a("/brands"),
        a("/services"),
    )
    assert pick_related(page, BASE, "shop.example", US) == [
        "https://shop.example/shop/wigs",
        "https://shop.example/about",
        "https://shop.example/brands",
    ]


def test_extra_pages_fill_up_to_the_limit() -> None:
    page = html(a("/shop/a"), a("/shop/b"), a("/shop/c"), a("/about"))
    assert pick_related(page, BASE, "shop.example", US) == [
        "https://shop.example/shop/a",
        "https://shop.example/about",
        "https://shop.example/shop/b",
    ]


def test_nav_fallback_without_any_match() -> None:
    page = html(a("/contact"), nav=a("/kontakt") + a("/impressum"))
    assert pick_related(page, BASE, "shop.example", US) == [
        "https://shop.example/kontakt",
        "https://shop.example/impressum",
    ]


def test_multilingual_menu_in_the_eu_region() -> None:
    page = html(
        a("/fr/accueil", "Accueil"),
        a("/fr/qui-sommes-nous", "Qui sommes-nous"),
        a("/fr/perruques", "Perruques"),
        a("/fr/nos-marques", "Nos marques"),
    )
    assert pick_related(page, BASE, "shop.example", EU) == [
        "https://shop.example/fr/qui-sommes-nous",
        "https://shop.example/fr/perruques",
        "https://shop.example/fr/nos-marques",
    ]
