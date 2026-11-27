# Writing a connector

A connector reads leads, and their engagement events, from a system you already use (a CRM, a
spreadsheet export, a database). The core never imports a vendor SDK: it talks to two small
protocols in [`src/openleadscore/sources/base.py`](../src/openleadscore/sources/base.py). The CSV
source ([`csv_source.py`](../src/openleadscore/sources/csv_source.py)) is the reference
implementation.

## The interface

```python
class SourceConnector(Protocol):
    name: str                      # stored as Lead.source, for example "csv" or "hubspot"

    def iter_leads(self, since: datetime | None = None) -> Iterator[Lead]:
        """Every lead, or those created at or after `since` (a lead without
        `created_at` is always given)."""

class EventSource(Protocol):
    def iter_events(self, lead_ids: Sequence[str]) -> Iterator[Event]:
        """Every event of the given leads. The scorer applies the engagement window,
        so a source need not filter by date."""
```

A `Lead` (`core/models.py`) is the record as the source has it, before any cleaning:

| Field | Notes |
|---|---|
| `source`, `source_id` | Required. `source_id` must be unique within the source; events refer to it |
| `company_name`, `website`, `domain`, `country`, `status` | As written in the source; `None` when empty |
| `emails`, `phones` | Tuples; a cell may hold several addresses, cleaned later |
| `created_at` | Timezone-aware; used for the stable order (earliest first) |

An `Event` has `lead_id` (the lead's `source_id`), `type` (one of the ruleset's
`engagement.points` keys; map your system's activity names to them) and `occurred_at`
(timezone-aware, or `None` when unknown).

Do not clean the data in the connector. The research domain, the platform and personal email
filters and every exclusion are applied afterwards by `sources/leads.py`, so they are the same
for every source.

## A minimal connector

```python
"""Leads from a JSON Lines export: one {"id", "company", "website", "country", ...} per line."""

import json
from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path

from openleadscore.core.models import Event, Lead


class JsonLinesLeads:
    name = "jsonl"

    def __init__(self, path: Path) -> None:
        self.path = path

    def iter_leads(self, since: datetime | None = None) -> Iterator[Lead]:
        for line in self.path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            created = datetime.fromisoformat(row["created"]) if row.get("created") else None
            if since is not None and created is not None and created < since:
                continue
            yield Lead(
                source=self.name,
                source_id=str(row["id"]),
                company_name=row.get("company"),
                website=row.get("website"),
                country=row.get("country"),
                status=row.get("status"),
                emails=tuple(row.get("emails", ())),
                phones=tuple(row.get("phones", ())),
                created_at=created,
            )


class JsonLinesEvents:
    def __init__(self, path: Path) -> None:
        self.path = path

    def iter_events(self, lead_ids: Sequence[str]) -> Iterator[Event]:
        wanted = set(lead_ids)
        for line in self.path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["lead"] in wanted:
                yield Event(lead_id=row["lead"], type=row["type"],
                            occurred_at=datetime.fromisoformat(row["at"]))
```

Use it with the rest of the pipeline from Python:

```python
from pathlib import Path

from openleadscore.scoring import load_ruleset
from openleadscore.sources.leads import domain_inputs, domains_file, prepare

ruleset = load_ruleset(Path("rulesets/examples/specialty_coffee_wholesale/ruleset.yaml"))
prepared = [prepare(lead, ruleset) for lead in JsonLinesLeads(Path("leads.jsonl")).iter_leads()]
Path("reports/raw/domains.txt").write_text(domains_file(domain_inputs(prepared)))
# then: uv run ols research --domains-file reports/raw/domains.txt --ruleset ... --dry-run
```

Today the `ols` commands read leads from CSV only (`--leads`). Connectors get an entry point
group, so `ols` can find an installed connector, with the first CRM connector (BL-004). Until then
the simplest route is to export to the CSV format described in the README.

## Rules for every connector

- **Secrets**: read tokens from environment variables named in `.env.example`, never from
  arguments, and never log them. Use a read-only token: writing to a CRM is a separate component
  with its own token and safety model (ADR-0007).
- **Typed errors** (`core/errors.py`): raise `AuthError` or `QuotaError` (stop the run),
  `TransientError` (may be retried), `NotFoundError`. Do not swallow errors.
- **Data**: a connector reads the user's own data. Never commit any of it; tests use fictional
  fixtures (`*.example` domains, `555` phone numbers).
- **Tests**: test against recorded, fictional responses (an `httpx.MockTransport` for an HTTP API),
  never a live account. Check that `since` and `iter_events` behave as the protocol says.
- **Dependencies**: a connector that needs a vendor SDK goes in its own extra (for example
  `pip install openleadscore[hubspot]`), so the core stays free of it.
