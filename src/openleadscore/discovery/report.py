"""The outputs of `ols discover`: the domains file for `ols research`, the full CSV and the summary.
Both files name real businesses, so they go to the gitignored `reports/raw/`. Every output carries
the provider's attribution. Text from OpenStreetMap never starts like a formula (BL-071)."""

from collections import Counter
from pathlib import Path

from openleadscore.discovery.leads import NO_WEBSITE, Place, domains
from openleadscore.discovery.osm import SearchStats
from openleadscore.normalize.domains import PERSONAL_EMAIL, PLATFORM
from openleadscore.sinks.safe_text import (
    CALL_LIST_EXTERNAL_TEXT_COLUMNS,
    DISCOVERY_EXTERNAL_TEXT_COLUMNS,
    SafeCsvWriter,
)

CSV_COLUMNS = (
    "domain", "is_key", "location_count", "skip_reason", "name", "website", "email", "phone",
    "address", "state", "country", "osm_type", "osm_id", "types", "matched_tags",
)  # fmt: skip


def write_domains(path: Path, places: tuple[Place, ...]) -> int:
    """`domain,country` per line (the input of `ols research`), one line per domain."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{p.domain},{p.company.country or ''}".rstrip(",") for p in domains(places)]
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    return len(lines)


def write_csv(path: Path, places: tuple[Place, ...], attribution: str) -> None:
    """Every place, with or without a domain; the attribution is the first line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        handle.write(f"# {attribution}\n")
        writer = SafeCsvWriter(handle, CSV_COLUMNS, DISCOVERY_EXTERNAL_TEXT_COLUMNS)
        for p in places:
            c = p.company
            writer.writerow(
                [
                    p.domain or "", int(p.is_key), p.location_count, p.skip_reason or "",
                    c.name or "", c.website or "", c.email or "", c.phone or "",
                    c.address or "", c.state or "", c.country or "", c.element_type,
                    c.element_id, "|".join(c.types),
                    "|".join(f"{k}={v}" for k, v in sorted(c.matched_tags.items())),
                ]
            )  # fmt: skip


CALL_LIST_COLUMNS = (
    "name", "phone", "email", "address", "state", "country", "osm_type", "osm_id", "website",
    "reason",
)  # fmt: skip
CALL_LIST_REASONS = (NO_WEBSITE, PLATFORM, PERSONAL_EMAIL)
"""Places to call instead of research: no website, or a website that is not the business's own
(a platform page or a personal email domain, R-10). A place with an invalid website is left out."""


def call_list(places: tuple[Place, ...]) -> list[Place]:
    return [p for p in places if p.skip_reason in CALL_LIST_REASONS]


def write_call_list(path: Path, places: tuple[Place, ...], attribution: str) -> int:
    """The places of `call_list`, with their contacts; the attribution is the first line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = call_list(places)
    with path.open("w", newline="", encoding="utf-8") as handle:
        handle.write(f"# {attribution}\n")
        writer = SafeCsvWriter(handle, CALL_LIST_COLUMNS, CALL_LIST_EXTERNAL_TEXT_COLUMNS)
        for p in rows:
            c = p.company
            writer.writerow(
                [
                    c.name or "", c.phone or "", c.email or "", c.address or "", c.state or "",
                    c.country or "", c.element_type, c.element_id, c.website or "",
                    p.skip_reason,
                ]
            )  # fmt: skip
    return len(rows)


def summary_text(
    places: tuple[Place, ...],
    stats: SearchStats,
    *,
    heading: str,
    files: tuple[Path, Path],
    attribution: str,
) -> str:
    companies = [p.company for p in places]
    skipped = Counter(p.skip_reason for p in places if p.skip_reason)
    keys = domains(places)
    by_type = ", ".join(f"{name} {n}" for name, n in stats.by_type.items()) or "none"
    reasons = ", ".join(f"{k} {n}" for k, n in skipped.most_common()) or "none"
    return "\n".join(
        [
            heading,
            f"Queries: {stats.sent} sent, {stats.cached} answered from the cache",
            f"Places by type: {by_type}",
            f"Places: {len(places)}; with website {sum(1 for c in companies if c.website)}, "
            f"email {sum(1 for c in companies if c.email)}, "
            f"phone {sum(1 for c in companies if c.phone)}",
            f"Without a research domain: {reasons}",
            f"Domains after dedupe: {len(keys)}; with 2 or more places: "
            f"{sum(1 for p in keys if p.location_count >= 2)}",
            f"Domains file (input of `ols research`): {files[0]}",
            f"Every place: {files[1]}",
            attribution,
        ]
    )
