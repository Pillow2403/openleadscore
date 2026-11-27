"""Shop links, emails and phones of a downloaded website, for readiness (ADR-0016). They never
change the model input or the content hash."""

import httpx

from fetch_support import FakeWeb, html
from openleadscore.enrich.fit.fetch.contacts import Found, SiteContacts, site_contacts
from openleadscore.enrich.fit.fetch.content import HtmlPage, assemble
from openleadscore.enrich.fit.fetch.site import gather
from openleadscore.enrich.fit.page_scan import page_scan
from support import wig

US = page_scan(wig(), "US")
TEXT = "We are a family wig studio and fit every client in private, by appointment only. " * 4
HOME = (
    "<html><body><nav><a href='/about-us'>About</a><a href='/collections/wigs'>Our wigs</a>"
    "<a href='/store'>Online store</a><a href='https://other.example/shop'>Partner</a>"
    "<a href='mailto:Hello@Wig-Studio.example?subject=Hi'>Write</a>"
    "<a href='tel:+1%20401%20555%200100'>Call</a><a href='tel:'>empty</a>"
    "<a href='tel:call-us'>x</a>"
    f"</nav><p>{TEXT}</p><img src='logo@2x.png'><p>Orders: orders@wig-studio.example</p>"
    "</body></html>"
)
CONTACT = (
    "<p>Write to hello@wig-studio.example or wigstudio@freemail.example, call "
    "<a href='tel:+14015550100'>401 555 0100</a> or <a href='tel:(401) 555-0199'>us</a>.</p>"
)


def test_shop_links_emails_and_phones() -> None:
    home = HtmlPage("https://wig-studio.example/", HOME)
    contact = HtmlPage("https://wig-studio.example/about-us", CONTACT)
    found = site_contacts(home, [home, contact], "wig-studio.example", US.link_words)
    assert found.shop_pages == (
        "https://wig-studio.example/collections/wigs",
        "https://wig-studio.example/store",
    )  # about-us is kind "about"; other.example is not the same site
    assert found.emails == (
        Found("hello@wig-studio.example", "https://wig-studio.example/"),
        Found("orders@wig-studio.example", "https://wig-studio.example/"),
        Found("wigstudio@freemail.example", "https://wig-studio.example/about-us"),
    )  # lower case, once each, no "logo@2x.png"
    assert found.phones == (
        Found("+1 401 555 0100", "https://wig-studio.example/"),
        Found("(401) 555-0199", "https://wig-studio.example/about-us"),
    )  # the same digits once; tel: links without digits are skipped


def test_unreadable_pages_and_no_links() -> None:
    home = HtmlPage("https://wig-studio.example/", "")
    assert site_contacts(home, [home], "wig-studio.example", US.link_words) == SiteContacts()


def test_gather_keeps_contacts_apart_from_the_model_input() -> None:
    web = FakeWeb(
        {
            "https://wig-studio.example/": html(HOME),
            "https://wig-studio.example/about-us": html(CONTACT),
            "https://wig-studio.example/collections/wigs": html("<p>Human hair wigs.</p>"),
            "https://wig-studio.example/store": html("<p>Shop online.</p>", status=404),
        }
    )
    result = gather(web.fetcher(), "wig-studio.example", US, lambda target: None)
    assert result.content is not None and result.contacts is not None
    assert [e.value for e in result.contacts.emails] == [
        "hello@wig-studio.example", "orders@wig-studio.example", "wigstudio@freemail.example",
    ]  # fmt: skip
    assert len(result.contacts.shop_pages) == 2
    routes = {url: r for url, r in web.routes.items() if isinstance(r, httpx.Response)}
    pages = [
        HtmlPage(url, route.text)
        for url, route in routes.items()
        if route.status_code == 200
    ]  # fmt: skip
    alone = assemble("wig-studio.example", pages, US, None)
    assert (result.content.model_input, result.content.content_hash) == (
        alone.model_input, alone.content_hash,
    )  # fmt: skip


def test_no_contacts_without_a_home_page() -> None:
    result = gather(FakeWeb({}).fetcher(), "gone.example", US, lambda target: None)
    assert result.contacts is None
