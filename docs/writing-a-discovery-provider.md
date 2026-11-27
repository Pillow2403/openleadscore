# Writing a discovery provider

A discovery provider turns "these business types in this area" into places that can become
leads. The contract is in
[`src/openleadscore/discovery/models.py`](../src/openleadscore/discovery/models.py); the
reference implementation is the OpenStreetMap provider
([`discovery/osm.py`](../src/openleadscore/discovery/osm.py), ADR-0015). The order in which
providers were evaluated, with their terms, is in ADR-0004 and
[`docs/research/discovery-providers.md`](research/discovery-providers.md).

## The interface

```python
class DiscoveryProvider(Protocol):
    name: str                      # stored with every place, e.g. "osm_overpass"
    license_notes: str             # shown to the user: what the terms allow
    license: str                   # stored with every place, e.g. "ODbL-1.0"
    attribution: str               # printed and written in every export
    storage_policy: StoragePolicy  # store_all / ids_only / ttl_days

    def search(self, query: DiscoveryQuery) -> Iterator[DiscoveredCompany]: ...
```

- `DiscoveryQuery` has `area` (an ISO 3166-2 code such as `US-RI`, or a country code such as
  `US`) and `types`: business type → tag filters, from the ruleset's `discovery` section. A place
  matches a type when it has every tag of one filter. Translate the filters to your provider's
  categories.
- `DiscoveredCompany` holds what the provider says about one place: `element_type` and
  `element_id` (together a unique, stable id of the place), `name`, `website`, `email`, `phone`,
  `address`, `country`, `state`, and the matched `types` and `matched_tags`. The model still has
  the shape of OpenStreetMap records: `element_type` must be `node`, `way` or `relation`, and
  `element_id` an integer. A provider with other ids uses `node` and a stable integer, until the
  second provider generalises the id (BL-006).

The run (`discovery/run.py`, `run_discovery`) does the rest the same way for every provider:

- it takes each place's domain from its website with the same filters as `ols research`, so a
  social network page or a personal email domain gives no domain (R-10);
- it counts the places of each domain;
- it stores every place with the provider's name, license and time;
- it writes the domains file, the CSV and the call list, with your `attribution`.

## Storage policy and data licences

The provider declares what its terms allow, and the code enforces it, so a provider cannot
quietly keep data its terms forbid:

| Policy | Meaning | Example |
|---|---|---|
| `store_all` | Every field may be stored, with attribution | OpenStreetMap (ODbL 1.0) |
| `ids_only` | Only the provider's id may be stored; details are fetched again when needed | Google Places (place_id) |
| `ttl_days` | Data may be kept for a limited time only | Providers with caching limits |

Only `store_all` providers can run today: `run_discovery` refuses the other policies until the
first provider that needs them (BL-006, BL-007) brings their storage. Before writing a provider,
read its terms and record them in an ADR. Check whether you may store the data and for how long,
whether commercial use is allowed, what attribution is required, and the rate limits. Never scrape
search engine results or work around a provider's limits. Put the attribution text, exactly as
the terms require it, in `attribution`.

## A minimal provider

```python
"""Places from a local, openly licensed dataset (CSV) instead of an API."""

import csv
from collections.abc import Iterator
from pathlib import Path

from openleadscore.discovery.models import DiscoveredCompany, DiscoveryQuery, StoragePolicy


class OpenDatasetProvider:
    name = "open_dataset"
    license = "CC-BY-4.0"
    attribution = "Contains data from Example Open Places, CC BY 4.0"
    license_notes = "CC BY 4.0: may be stored and shared with attribution."
    storage_policy = StoragePolicy.STORE_ALL

    def __init__(self, path: Path) -> None:
        self.path = path

    def search(self, query: DiscoveryQuery) -> Iterator[DiscoveredCompany]:
        with self.path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row["region"] != query.area:
                    continue
                tags = {"category": row["category"]}
                types = tuple(
                    name for name, filters in query.types.items()
                    if any(all(tags.get(k) == v for k, v in f.items()) for f in filters)
                )
                if types:
                    yield DiscoveredCompany(
                        "node", int(row["id"]), name=row["name"], website=row["website"],
                        phone=row["phone"], country=row["country"], types=types,
                        matched_tags=tags,
                    )
```

Run it through the shared run, which stores the places and returns them with their domains:

```python
from datetime import UTC, datetime

from openleadscore.discovery.models import DiscoveryQuery
from openleadscore.discovery.run import run_discovery

places = run_discovery(store, OpenDatasetProvider(path), DiscoveryQuery("US-RI", types),
                       run_id="...", ruleset_version="...", now=lambda: datetime.now(UTC))
```

## Rules for every provider

- **Politeness**: an honest User-Agent naming the project, the provider's rate limits (the OSM
  provider counts its queries per day in the store), a cache for repeated queries, and no
  automatic retry loops.
- **Keys**: a provider that needs a key reads it from an environment variable named in
  `.env.example`, is opt-in, and uses the user's own account and billing.
- **Typed errors**: `TransientError`, `QuotaError`, `BlockedError` (`core/errors.py`). Stop the
  search on a rate-limit answer; do not retry around it.
- **Tests**: recorded, fictional answers only (an `httpx.MockTransport`), never the live service in
  CI.
- **Dependencies**: a provider that needs its own library goes in an extra (for example
  `openleadscore[places]`).
- **Entry point**: `ols discover` uses the OpenStreetMap provider today. Providers get an entry
  point group, so `ols discover --provider` can find an installed one, with the second provider
  (BL-006).
