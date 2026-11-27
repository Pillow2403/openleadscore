"""The ruleset's `discovery` section: which places of each business type to look for (ADR-0015).

Tags must come from the OSM wiki and taginfo, never be guessed; each type records where and when
its tags were checked (`source`).
"""

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

_TAG = re.compile(r"^[A-Za-z0-9_:.\-]+$")
"""OSM tag keys and values a filter may use: they are written inside quoted Overpass QL strings,
so quotes, backslashes and spaces are refused."""


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class OsmFilter(_Strict):
    """An OSM element (node, way or relation) matches when it has every one of these tags."""

    tags: dict[str, str] = Field(min_length=1, description="OSM key -> exact value.")

    @field_validator("tags")
    @classmethod
    def _plain(cls, tags: dict[str, str]) -> dict[str, str]:
        bad = [f"{k}={v}" for k, v in tags.items() if not (_TAG.match(k) and _TAG.match(v))]
        if bad:
            raise ValueError(f"tags may use letters, digits and _ : . - only: {bad}")
        return tags


class DiscoveryType(_Strict):
    """One business type to discover: an element matches when it matches any of its filters."""

    osm: tuple[OsmFilter, ...] = Field(min_length=1)
    source: str = Field(
        min_length=1, description="Where the tags were checked (OSM wiki, taginfo) and when."
    )
