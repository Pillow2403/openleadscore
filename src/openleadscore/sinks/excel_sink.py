"""The Excel sink (ADR-0019): one workbook with the sheets

- Summary: when and how the leads were scored, and how many got each label;
- Leads: one row per lead, highest total first;
- Breakdown: one row per rule that gave points, in the order of Leads;
- Evidence: one row per verified fit value with its quote and page;
- Attribution: the line each data provider requires (only when such data is used).

Every sheet has a bold, frozen header row, an auto filter and fitted column widths. Text from
websites is always written as text, never as a formula.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from openleadscore.sinks.model import LeadOutput, ScoreOutput

MAX_WIDTH = 60
DATE_FORMAT = "yyyy-mm-dd hh:mm"
Cell = str | int | float | datetime | None

LEAD_COLUMNS = (
    "label", "total", "fit", "readiness", "engagement", "status", "flags", "exclusion_reason",
    "emails", "phones", "location_count", "research", "researched_at (UTC)",
)  # fmt: skip


def _utc(moment: datetime | None) -> datetime | None:
    """Excel has no time zones: times are written in UTC, without an offset."""
    return moment.astimezone(UTC).replace(tzinfo=None) if moment else None


def _sheet(
    book: Workbook, title: str, header: Sequence[str], rows: Iterable[Sequence[Cell]]
) -> None:
    sheet: Worksheet = book.create_sheet(title)
    sheet.append(list(header))
    for row in rows:
        sheet.append(list(row))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    widths = [len(h) for h in header]
    for row_cells in sheet.iter_rows(min_row=2):
        for index, cell in enumerate(row_cells):
            if isinstance(cell.value, str):
                cell.data_type = "s"  # "=..." from a website stays text
            elif isinstance(cell.value, datetime):
                cell.number_format = DATE_FORMAT
            text = DATE_FORMAT if isinstance(cell.value, datetime) else str(cell.value or "")
            widths[index] = max(widths[index], len(text))
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(width + 2, MAX_WIDTH)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions


def _id_columns(output: ScoreOutput) -> tuple[str, ...]:
    return ("source_id", "domain", "name") if output.by_lead else ("domain", "name")


def _ids(output: ScoreOutput, row: LeadOutput) -> list[Cell]:
    ids: list[Cell] = [row.domain, row.name]
    return [row.source_id, *ids] if output.by_lead else ids


def _lead(row: LeadOutput) -> list[Cell]:
    return [
        row.label,
        row.total,
        row.fit,
        row.readiness,
        row.engagement,
        row.status,
        ", ".join(row.flags),
        row.exclusion_reason,
        ", ".join(row.emails),
        ", ".join(row.phones),
        row.location_count,
        row.research,
        _utc(row.researched_at),
    ]


def _summary(output: ScoreOutput) -> list[tuple[Cell, Cell]]:
    unit = "Leads" if output.by_lead else "Domains"
    labels = Counter(r.label for r in output.rows if r.label is not None)
    rows: list[tuple[Cell, Cell]] = [
        ("Scored at (UTC)", _utc(output.scored_at)),
        ("As of (UTC)", _utc(output.as_of)),
        ("Ruleset", output.ruleset),
        ("ruleset_version", output.ruleset_version),
        *((f"fit_version {region}", v) for region, v in sorted(output.fit_versions.items())),
        ("Research cost of the results used (USD)", round(output.research_cost_usd, 6)),
        ("Scoring cost (USD)", 0),
        (unit, len(output.rows)),
        ("Scored", sum(labels.values())),
        ("Not scored", sum(1 for r in output.rows if r.label is None)),
    ]
    rows += [(f"Label: {label}", n) for label, n in labels.most_common()]
    return rows


class ExcelSink:
    name: str = "xlsx"
    suffixes: tuple[str, ...] = (".xlsx",)

    def write(self, output: ScoreOutput, path: Path) -> None:
        book = Workbook()
        book.remove(book.active)  # type: ignore[arg-type]
        ranked = output.ranked()
        ids = _id_columns(output)
        _sheet(book, "Summary", ("item", "value"), _summary(output))
        _sheet(
            book, "Leads", (*ids, *LEAD_COLUMNS), ([*_ids(output, r), *_lead(r)] for r in ranked)
        )
        _sheet(
            book,
            "Breakdown",
            (*ids, "label", "rule_id", "points", "reason"),
            (
                [*_ids(output, r), r.label, b.rule_id, b.points, b.reason]
                for r in ranked
                for b in r.breakdown
            ),
        )
        _sheet(
            book,
            "Evidence",
            (*ids, "field", "value", "quote", "url"),
            (
                [*_ids(output, r), e.field, e.value, e.quote, e.url]
                for r in ranked
                for e in r.evidence
            ),
        )
        if output.attributions:
            _sheet(book, "Attribution", ("attribution",), ([line] for line in output.attributions))
        path.parent.mkdir(parents=True, exist_ok=True)
        book.save(path)
