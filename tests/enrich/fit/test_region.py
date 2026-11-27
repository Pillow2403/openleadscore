import pytest

from openleadscore.enrich.fit.region import region_for
from support import wig

REGIONS = wig().regions


@pytest.mark.parametrize(
    ("country", "ip_country", "region"),
    [
        ("United States", None, "US"),
        (" USA ", None, "US"),
        ("u.s.a.", None, "US"),
        (None, "us", "US"),
        ("", "US", "US"),
        ("Germany", None, "EU"),
        ("DE", None, "EU"),
        ("deutschland", None, "EU"),
        ("Holland", None, "EU"),
        ("UKIR", None, "EU"),
        ("Norway", None, "EU"),
        ("Canada", None, None),
        ("California", None, None),  # the original matched US leads by exact values only
        ("Europe", None, None),
        ("Germany", "US", "EU"),  # the country field wins over the IP country
        ("   ", "fr", "EU"),
        (None, None, None),
        ("Atlantis", None, None),
    ],
)
def test_region_for(country: str | None, ip_country: str | None, region: str | None) -> None:
    assert region_for(REGIONS, country, ip_country) == region
