"""Country values as found in CRMs (free text, any language, typos) to ISO 3166-1 alpha-2 codes."""

from functools import lru_cache

import pycountry

COUNTRY_ALIASES = {
    # European names pycountry does not know. "ukir" (United Kingdom and Ireland) cannot be split
    # and counts as GB.
    "holland": "NL",
    "the netherlands": "NL",
    "nederland": "NL",
    "england": "GB",
    "scotland": "GB",
    "wales": "GB",
    "great britain": "GB",
    "northern ireland": "GB",
    "czech republic": "CZ",
    "deutschland": "DE",
    "espana": "ES",
    "españa": "ES",
    "swiss": "CH",
    "suisse": "CH",
    "schweiz": "CH",
    "österreich": "AT",
    "belgie": "BE",
    "belgië": "BE",
    "polska": "PL",
    "sverige": "SE",
    "norge": "NO",
    # Other names, abbreviations and common misspellings seen in CRM data. Regions such as
    # "Europe" or "LATAM" are deliberately not mapped.
    "ukir": "GB",
    "uk": "GB",
    "italia": "IT",
    "turkey": "TR",
    "turley": "TR",
    "istanbul": "TR",
    "czech": "CZ",
    "korea": "KR",
    "russia": "RU",
    "st petersburg": "RU",
    "dubai": "AE",
    "uae": "AE",
    "belarut": "BY",
    "north mecedonia": "MK",
    "purtugal": "PT",
    "switzeland": "CH",
    "california": "US",
    "cayman island": "KY",
    "arabia saudi": "SA",
    "isreal": "IL",
    "isarel": "IL",
    "trinidad & tobago": "TT",
}
"""Lower-case value -> ISO code, tried before pycountry's names and codes."""


@lru_cache(maxsize=512)
def iso_country(value: str) -> str | None:
    """The ISO code of one country value; None when it is not recognised."""
    code = COUNTRY_ALIASES.get(value.lower())
    if code:
        return code
    try:
        return str(pycountry.countries.lookup(value).alpha_2)
    except LookupError:
        return None


def lead_country(country: str | None, ip_country: str | None) -> str:
    """The country value to use: the country field, or the IP country when it is empty."""
    return (country or "").strip() or (ip_country or "").strip()
