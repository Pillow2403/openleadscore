"""Choose the fit region of a lead from its country (BL-030).

Regions are tried in ruleset order; a lead in none of them gets no region and is not researched.
"""

from collections.abc import Mapping

from openleadscore.enrich.fit.config import Region
from openleadscore.normalize.country import iso_country, lead_country


def region_for(
    regions: Mapping[str, Region], country: str | None, ip_country: str | None = None
) -> str | None:
    """The first region whose country names or ISO codes match the lead's country value."""
    value = lead_country(country, ip_country)
    if not value:
        return None
    code = iso_country(value)
    for name, region in regions.items():
        if value.lower() in region.country_names or (code is not None and code in region.countries):
            return name
    return None
