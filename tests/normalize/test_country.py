import pytest

from openleadscore.normalize.country import iso_country, lead_country


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("Germany", "DE"),
        ("de", "DE"),
        ("DEU", "DE"),
        ("The Netherlands", "NL"),
        ("españa", "ES"),
        ("Scotland", "GB"),
        ("ukir", "GB"),
        ("Isreal", "IL"),
        ("California", "US"),
        ("United States of America", "US"),
        ("Europe", None),
        ("Atlantis", None),
    ],
)
def test_iso_country(value: str, code: str | None) -> None:
    assert iso_country(value) == code


def test_lead_country_prefers_the_country_field() -> None:
    assert lead_country(" France ", "US") == "France"
    assert lead_country("  ", " US ") == "US"
    assert lead_country(None, None) == ""
