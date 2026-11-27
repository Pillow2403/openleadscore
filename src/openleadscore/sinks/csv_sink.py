"""The CSV sink: one row per input line, in input order; the columns of `ols score` before
ADR-0019 (`source_id` first for a leads file). When data of a provider that requires
attribution is used, the first lines are `# <attribution>`. Cells of the columns whose text comes
from outside are protected against formula injection (`safe_text.py`, BL-070)."""

from pathlib import Path

from openleadscore.sinks.model import EvidenceItem, LeadOutput, ScoreOutput
from openleadscore.sinks.safe_text import EXTERNAL_TEXT_COLUMNS, SafeCsvWriter

SOURCE_COLUMN = "source_id"
COLUMNS = (
    "domain", "name", "status", "label", "total", "fit", "readiness", "engagement", "breakdown",
    "evidence", "flags", "exclusion_reason", "emails", "phones", "location_count", "research",
    "researched_at",
)  # fmt: skip


def evidence_text(item: EvidenceItem) -> str:
    """`field=value: "quote" <url>`, or without the quote when there is none."""
    if item.quote:
        return f'{item.field}={item.value}: "{item.quote}" <{item.url}>'
    return f"{item.field}={item.value}: <{item.url}>"


def _blank(value: object) -> object:
    return "" if value is None else value


def _cells(row: LeadOutput) -> list[object]:
    if row.total is None:
        return [row.domain, "", row.status, *([""] * (len(COLUMNS) - 3))]
    return [
        row.domain,
        row.name or "",
        row.status,
        row.label,
        row.total,
        row.fit,
        row.readiness,
        row.engagement,
        " | ".join(f"{b.rule_id} {b.points:+d} {b.reason}" for b in row.breakdown),
        " | ".join(evidence_text(e) for e in row.evidence),
        "|".join(row.flags),
        row.exclusion_reason or "",
        "|".join(row.emails),
        "|".join(row.phones),
        _blank(row.location_count),
        _blank(row.research),
        row.researched_at.isoformat() if row.researched_at else "",
    ]


class CsvSink:
    name: str = "csv"
    suffixes: tuple[str, ...] = (".csv",)

    def write(self, output: ScoreOutput, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as handle:
            for line in output.attributions:
                handle.write(f"# {line}\n")
            header = (SOURCE_COLUMN, *COLUMNS) if output.by_lead else COLUMNS
            writer = SafeCsvWriter(handle, header, EXTERNAL_TEXT_COLUMNS)
            for row in output.rows:
                cells = _cells(row)
                writer.writerow([row.source_id or "", *cells] if output.by_lead else cells)
