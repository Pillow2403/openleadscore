"""The source contracts of ARCHITECTURE section 6."""

from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Protocol

from openleadscore.core.models import Event, Lead


class SourceConnector(Protocol):
    name: str

    def iter_leads(self, since: datetime | None = None) -> Iterator[Lead]:
        """Every lead, or those created at or after `since` (a lead without `created_at` is
        always given)."""
        ...


class EventSource(Protocol):
    def iter_events(self, lead_ids: Sequence[str]) -> Iterator[Event]:
        """Every event of the given leads. The scorer applies the engagement window, so a source
        need not filter by date."""
        ...
