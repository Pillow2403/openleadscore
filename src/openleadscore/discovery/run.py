"""One discovery run: search, settle the domains, store every place (ADR-0015).

The run is recorded in `runs` (command `discover`). A provider whose storage policy is not
`store_all` cannot be run yet: storing only ids or for a limited time comes with the providers
that need it (BL-006, BL-007), so nothing is ever stored against a provider's terms.
"""

from collections import Counter
from collections.abc import Callable
from datetime import datetime

from openleadscore.core.errors import StopRunError
from openleadscore.discovery.leads import Place, settle
from openleadscore.discovery.models import DiscoveryProvider, DiscoveryQuery, StoragePolicy
from openleadscore.store.base import Store
from openleadscore.store.records import DiscoveredRecord, RunRecord


def _record(run_id: str, provider: DiscoveryProvider, at: datetime, p: Place) -> DiscoveredRecord:
    c = p.company
    return DiscoveredRecord(
        run_id=run_id,
        provider=provider.name,
        element_type=c.element_type,
        element_id=c.element_id,
        domain=p.domain,
        skip_reason=p.skip_reason,
        is_key=p.is_key,
        location_count=p.location_count,
        license=provider.license,
        discovered_at=at,
        name=c.name,
        website=c.website,
        email=c.email,
        phone=c.phone,
        address=c.address,
        country=c.country,
        state=c.state,
        types=c.types,
        matched_tags=c.matched_tags,
    )


def counts(places: tuple[Place, ...]) -> dict[str, int]:
    skipped = Counter(p.skip_reason for p in places if p.skip_reason)
    return {
        "places": len(places),
        "domains": sum(1 for p in places if p.is_key),
        **{f"skipped_{reason}": n for reason, n in sorted(skipped.items())},
    }


def run_discovery(
    store: Store,
    provider: DiscoveryProvider,
    query: DiscoveryQuery,
    *,
    run_id: str,
    ruleset_version: str,
    now: Callable[[], datetime],
) -> tuple[Place, ...]:
    """Search, settle and store; the run is `failed` with the error's code when a `StopRunError`
    stops the search (nothing of it is stored but the query log)."""
    if provider.storage_policy is not StoragePolicy.STORE_ALL:
        raise ValueError(f"storage policy {provider.storage_policy} is not supported yet")
    store.start_run(
        RunRecord(
            run_id=run_id,
            command="discover",
            mode="live",
            ruleset_version=ruleset_version,
            started_at=now(),
            params={"provider": provider.name, "area": query.area, "types": list(query.types)},
        )
    )
    try:
        places = settle(list(provider.search(query)))
    except StopRunError as exc:
        store.finish_run(run_id, "failed", now(), note=str(exc), counts={}, cost_usd=0.0)
        raise
    at = now()
    store.add_discovered([_record(run_id, provider, at, p) for p in places])
    store.finish_run(run_id, "succeeded", at, note=None, counts=counts(places), cost_usd=0.0)
    return places
