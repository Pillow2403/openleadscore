from openleadscore.enrich.fit.fetch.signals import (
    AssociationHit,
    find_associations,
    find_mentions,
    scan_text,
)
from openleadscore.enrich.fit.page_scan import page_scan
from support import wig

URL = "https://shop.example/about"
SCAN = page_scan(wig(), "US")


def associations(html: str) -> list[AssociationHit]:
    return find_associations(
        html, URL, SCAN.association_domains, SCAN.association_patterns, SCAN.max_association_hits
    )


def test_scan_text_keeps_text_and_link_paths() -> None:
    html = (
        '<a href="/collections/jon-renau">Shop</a> &amp; more'
        "<script>hidden()</script><style>.x{}</style>"
    )
    assert scan_text(html) == "Shop & more /collections/jon-renau"


def test_mentions_with_snippets_in_pattern_order() -> None:
    html = "<p>We carry Jon Renau and Aderans wigs.</p>"
    found = find_mentions(html, URL, SCAN.mention_patterns, 5, 10)
    assert [(m.name, m.snippet) for m in found] == [
        ("Aderans", "Renau and Aderans wigs."),
        ("Jon Renau", "We carry Jon Renau and Adera"),
    ]
    assert {m.url for m in found} == {URL}


def test_mentions_are_case_insensitive_and_capped_per_name() -> None:
    html = " ".join(["ELLEN-WILLIE"] * 7)
    found = find_mentions(html, URL, SCAN.mention_patterns, 5, 0)
    assert [m.snippet for m in found] == ["ELLEN-WILLIE"] * 5


def test_mentions_in_link_paths() -> None:
    found = find_mentions('<a href="/brands/aderans">Brand</a>', URL, SCAN.mention_patterns, 5, 3)
    assert [m.name for m in found] == ["Aderans"]


def test_association_link_to_domain_or_subdomain() -> None:
    hits = associations(
        '<a href="https://www.ahlc.org/members">AHLC</a>'
        '<a href="https://find.transitionshair.org/x">Find</a>'
        '<a href="https://notahlc.org/">no</a>'
    )
    assert hits == [
        AssociationHit("American Hair Loss Council", "link", URL, "https://www.ahlc.org/members"),
        AssociationHit(
            "Transitions International Group", "link", URL, "https://find.transitionshair.org/x"
        ),
    ]


def test_association_logo_by_alt_title_or_file_name() -> None:
    hits = associations(
        '<img src="/img/x.png" alt="Proud member of the American Hair Loss Council">'
        '<img data-src="/img/transitions-hair-loss-logo.png">'
        '<img src="/img/logo.png" title="AHLC">'
        '<img src="/img/other.png" alt="Our team">'
    )
    assert [(h.name, h.kind, h.detail) for h in hits] == [
        (
            "American Hair Loss Council",
            "image",
            "alt: Proud member of the American Hair Loss Council; file: x.png",
        ),
        ("Transitions International Group", "image", "file: transitions-hair-loss-logo.png"),
        ("American Hair Loss Council", "image", "title: AHLC; file: logo.png"),
    ]


def test_links_come_before_images_and_hits_are_capped_per_page() -> None:
    html = '<img alt="AHLC">' * 4 + '<a href="https://ahlc.org/">x</a>' * 4
    hits = associations(html)
    assert [h.kind for h in hits] == ["link"] * 4 + ["image"]


def test_unparsable_html_has_no_association_hits() -> None:
    assert associations("") == []
