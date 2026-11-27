import pytest

from openleadscore.enrich.fit.fetch.urls import registrable, same_site


def test_registrable_lowers_and_drops_www() -> None:
    assert registrable("WWW.Shop.Example") == "shop.example"
    assert registrable("") == ""


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://shop.example/about", True),
        ("https://www.shop.example/", True),
        ("https://blog.shop.example/", True),
        ("https://othershop.example/", False),
        ("https://shop.example.evil.example/", False),
        ("mailto:info@shop.example", False),
    ],
)
def test_same_site(url: str, expected: bool) -> None:
    assert same_site(url, "shop.example") is expected
