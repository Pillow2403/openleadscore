"""The discovery contract (ARCHITECTURE section 6, ADR-0004): a provider turns a query into the
places it found, and declares the terms of their data."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class StoragePolicy(StrEnum):
    """What the store may keep of a provider's results (ADR-0004)."""

    STORE_ALL = "store_all"
    IDS_ONLY = "ids_only"
    TTL_DAYS = "ttl_days"


@dataclass(frozen=True, slots=True)
class DiscoveryQuery:
    """Places of these business types in one area (an ISO 3166-2 code such as `US-RI`)."""

    area: str
    types: Mapping[str, tuple[Mapping[str, str], ...]]
    """Business type -> tag filters; a place matches a type when it has every tag of a filter."""


@dataclass(frozen=True, slots=True)
class DiscoveredCompany:
    """One place as the provider has it. `types` and `matched_tags` say which filters it matched."""

    element_type: str
    element_id: int
    name: str | None = None
    website: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    country: str | None = None
    state: str | None = None
    types: tuple[str, ...] = ()
    matched_tags: Mapping[str, str] = field(default_factory=dict)


class DiscoveryProvider(Protocol):
    name: str
    license_notes: str
    """Shown to the user: storage and attribution terms."""
    license: str
    """Stored with every place, for example `ODbL-1.0`."""
    attribution: str
    """Printed with every result and written in every export."""
    storage_policy: StoragePolicy

    def search(self, query: DiscoveryQuery) -> Iterator[DiscoveredCompany]: ...
