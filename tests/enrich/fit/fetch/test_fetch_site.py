from fetch_support import FakeWeb, html, redirect
from openleadscore.core.errors import BlockedError, NotFoundError
from openleadscore.enrich.fit.fetch.site import gather
from openleadscore.enrich.fit.page_scan import page_scan
from support import wig

US = page_scan(wig(), "US")
EU = page_scan(wig(), "EU")
TEXT = "We are a family wig studio. We carry Jon Renau wigs and fit every client in private. " * 4


def allow_all(target: str) -> str | None:
    return None


def home(*links: tuple[str, str]) -> str:
    nav = "".join(f'<a href="{href}">{label}</a>' for href, label in links)
    return f"<html><body><nav>{nav}</nav><p>{TEXT}</p></body></html>"


def test_home_and_related_pages() -> None:
    web = FakeWeb(
        {
            "https://shop.example/": html(
                home(("/about", "About"), ("/wigs", "Wigs"), ("/contact", "Contact"))
            ),
            "https://shop.example/about": html("<p>About our family studio since 1990.</p>"),
            "https://shop.example/wigs": html("<p>Human hair wigs.</p>"),
        }
    )
    result = gather(web.fetcher(), "shop.example", US, allow_all)
    assert result.problem is None and result.content is not None
    assert [url for url, _ in result.content.texts] == [
        "https://shop.example/",
        "https://shop.example/about",
        "https://shop.example/wigs",
    ]
    assert [m.name for m in result.content.mentions] == ["Jon Renau"] * 4  # TEXT names it 4 times
    assert "https://shop.example/contact" not in web.urls


def test_failed_related_pages_are_skipped() -> None:
    web = FakeWeb(
        {
            "https://shop.example/": html(home(("/about", "About"), ("/shop", "Shop"))),
            "https://shop.example/shop": html("<p>Access denied</p>", status=403),
        }
    )
    result = gather(web.fetcher(), "shop.example", US, allow_all)
    assert result.content is not None
    assert [url for url, _ in result.content.texts] == ["https://shop.example/"]


def test_home_problem_stops_with_its_typed_error() -> None:
    web = FakeWeb({"https://shop.example/robots.txt": html("User-agent: *\nDisallow: /")})
    result = gather(web.fetcher(), "shop.example", US, allow_all)
    assert result.content is None and isinstance(result.problem, BlockedError)
    assert result.problem.code == "robots_disallow"


def test_redirect_to_another_domain_is_followed() -> None:
    web = FakeWeb(
        {
            "https://shop.example/": redirect("https://www.newshop.example/"),
            "https://www.newshop.example/": html(
                home(("/about", "About"), ("https://shop.example/x", "Old"))
            ),
            "https://www.newshop.example/about": html("<p>About us.</p>"),
        }
    )
    result = gather(web.fetcher(), "shop.example", US, allow_all)
    assert result.content is not None and result.content.redirected_to == "newshop.example"
    assert [url for url, _ in result.content.texts] == [
        "https://www.newshop.example/",
        "https://www.newshop.example/about",
    ]
    assert "redirects to: newshop.example" in result.content.model_input


def test_rejected_redirect_target_stops() -> None:
    web = FakeWeb(
        {
            "https://shop.example/": redirect("https://market.example/shop/123"),
            "https://market.example/shop/123": html(home()),
        }
    )
    result = gather(
        web.fetcher(),
        "shop.example",
        US,
        lambda target: "redirect_to_platform" if target == "market.example" else None,
    )
    assert result.content is None and isinstance(result.problem, NotFoundError)
    assert (result.problem.code, result.problem.detail) == (
        "redirect_to_platform",
        "shop.example -> market.example",
    )


def test_nearly_empty_site_keeps_content_with_a_problem() -> None:
    web = FakeWeb({"https://shop.example/": html("<p>Welcome</p>")})
    result = gather(web.fetcher(), "shop.example", US, allow_all)
    assert result.content is not None
    assert isinstance(result.problem, NotFoundError) and result.problem.code == "near_empty"


def test_multilingual_site_in_the_eu_region() -> None:
    web = FakeWeb(
        {
            "https://perruques.example/": html(
                home(
                    ("/qui-sommes-nous", "Qui sommes-nous"),
                    ("/perruques", "Perruques"),
                    ("/blog", "Blog"),
                )
            ),
            "https://perruques.example/qui-sommes-nous": html("<p>Notre équipe à Lyon.</p>"),
            "https://perruques.example/perruques": html("<p>Perruques Ellen Wille, 1.450 €</p>"),
        }
    )
    eu = gather(web.fetcher(), "perruques.example", EU, allow_all)
    assert eu.content is not None
    assert [url for url, _ in eu.content.texts][1:] == [
        "https://perruques.example/qui-sommes-nous",
        "https://perruques.example/perruques",
    ]
    assert [m.name for m in eu.content.mentions] == ["Jon Renau"] * 4 + ["Ellen Wille"]
