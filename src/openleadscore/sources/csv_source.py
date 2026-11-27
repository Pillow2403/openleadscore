"""Leads and events from CSV files (BL-003, ADR-0018).

The column names are the user's: a mapping file (YAML) says which column holds which field, so
an export from a CRM or a spreadsheet is read as it is. Files are UTF-8 (a byte order mark, as
Excel writes it, is accepted), comma-separated, with a header row.

Leads need a `source_id`, a `company`, a `website` or a `domain`, and a `country` column; the
other fields are optional. Events need `source_id`, `type` and `occurred_at` columns; an event's
type must be one of the ruleset's engagement types. Every problem is reported with its line
number, all at once (up to `MAX_ERRORS`), so a file can be fixed in one pass.
"""

import csv
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from openleadscore.core.models import Event, Lead

SOURCE = "csv"
MAX_ERRORS = 20
LIST_SEPARATOR = ";"
"""Several phones in one cell are separated by ";" (emails: by commas, spaces or ";")."""


class CsvSourceError(ValueError):
    """A file, its header or some of its rows cannot be read; the message says where."""


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LeadColumns(_Strict):
    """Which column of the leads file holds each field (default: the field's own name)."""

    source_id: str = Field(default="source_id", min_length=1)
    company: str = Field(default="company", min_length=1)
    website: str | None = "website"
    domain: str | None = "domain"
    country: str = Field(default="country", min_length=1)
    email: str | None = "email"
    phone: str | None = "phone"
    status: str | None = "status"
    created_at: str | None = "created_at"

    @model_validator(mode="after")
    def _website_or_domain(self) -> Self:
        if self.website is None and self.domain is None:
            raise ValueError("leads: map a website column, a domain column, or both")
        return self


class EventColumns(_Strict):
    """Which column of the events file holds each field (default: the field's own name)."""

    source_id: str = Field(default="source_id", min_length=1)
    type: str = Field(default="type", min_length=1)
    occurred_at: str = Field(default="occurred_at", min_length=1)


class ColumnMapping(_Strict):
    """The mapping file: `leads:` and `events:` sections, each optional."""

    leads: LeadColumns = Field(default_factory=LeadColumns)
    events: EventColumns = Field(default_factory=EventColumns)


def load_mapping(path: Path | None) -> ColumnMapping:
    """The mapping in `path`, or the default names when None."""
    if path is None:
        return ColumnMapping()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return ColumnMapping.model_validate(data)
    except OSError as exc:
        raise CsvSourceError(f"{path}: cannot read the mapping file ({exc.strerror})") from exc
    except yaml.YAMLError as exc:
        raise CsvSourceError(f"{path}: the mapping file is not valid YAML") from exc
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'mapping'}: {e['msg']}" for e in exc.errors()
        )
        raise CsvSourceError(f"{path}: {problems}") from exc


def parse_time(value: str) -> datetime:
    """An ISO 8601 date (`2026-11-20`) or date and time (`2026-11-20T14:30`, `...Z`,
    `...+01:00`); a time without an offset is UTC. Raises ValueError."""
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


_TIME_HELP = "an ISO 8601 date such as 2026-11-20 or 2026-11-20T14:30"


def _rows(
    path: Path, needed: Mapping[str, str], either: Sequence[str] = ()
) -> Iterator[tuple[int, dict[str, str]]]:
    """(line number, row) of a CSV file whose header has every column of `needed` (field ->
    column) and, when `either` is given, at least one of its columns."""
    try:
        handle = path.open(newline="", encoding="utf-8-sig")
    except OSError as exc:
        raise CsvSourceError(f"{path}: cannot read the file ({exc.strerror})") from exc
    with handle:
        reader = csv.DictReader(handle, strict=True)
        try:
            header = reader.fieldnames or []
        except UnicodeDecodeError as exc:
            raise CsvSourceError(f"{path}: the file is not UTF-8 text") from exc
        missing = [f"{col!r} ({field})" for field, col in needed.items() if col not in header]
        if either and not set(either) & set(header):
            missing.append(" or ".join(repr(col) for col in either))
        if missing:
            found = ", ".join(repr(h) for h in header) or "none"
            raise CsvSourceError(
                f"{path}: missing columns {', '.join(missing)}; the header has {found}. "
                "Rename the columns or map them in a mapping file (--mapping)."
            )
        ended = reader.line_num  # the last line of the previous record
        try:
            for row in reader:
                yield ended + 1, {k: (v or "").strip() for k, v in row.items() if k}
                ended = reader.line_num
        except UnicodeDecodeError as exc:
            raise CsvSourceError(f"{path}: the file is not UTF-8 text") from exc
        except csv.Error as exc:
            raise CsvSourceError(f"{path} line {ended + 1}: {exc}") from exc


def _raise(path: Path, errors: list[str]) -> None:
    if errors:
        more = f" (and {len(errors) - MAX_ERRORS} more)" if len(errors) > MAX_ERRORS else ""
        lines = "\n".join(f"  {path} {e}" for e in errors[:MAX_ERRORS])
        raise CsvSourceError(f"{len(errors)} problems in {path}{more}:\n{lines}")


def _split(value: str) -> tuple[str, ...]:
    return tuple(v.strip() for v in value.split(LIST_SEPARATOR) if v.strip())


class CsvLeadSource:
    """`SourceConnector` over a leads CSV. The whole file is checked when it is first read."""

    name = SOURCE

    def __init__(self, path: Path, columns: LeadColumns | None = None) -> None:
        self.path, self.columns = path, columns or LeadColumns()
        self._leads: tuple[Lead, ...] | None = None

    def iter_leads(self, since: datetime | None = None) -> Iterator[Lead]:
        for lead in self.leads():
            if since is None or lead.created_at is None or lead.created_at >= since:
                yield lead

    def leads(self) -> tuple[Lead, ...]:
        if self._leads is None:
            self._leads = self._read()
        return self._leads

    def _read(self) -> tuple[Lead, ...]:
        c = self.columns
        errors: list[str] = []
        seen: dict[str, int] = {}
        leads: list[Lead] = []
        either = tuple(col for col in (c.website, c.domain) if col)
        for line, row in _rows(self.path, _needed(c), either):

            def cell(column: str | None, row: dict[str, str] = row) -> str:
                return row.get(column, "") if column else ""

            source_id = cell(c.source_id)
            if not source_id:
                errors.append(f"line {line}: {c.source_id!r} (source_id) is empty")
                continue
            if source_id in seen:
                first = seen[source_id]
                errors.append(f"line {line}: source_id {source_id!r} is also on line {first}")
                continue
            seen[source_id] = line
            created = cell(c.created_at)
            try:
                created_at = parse_time(created) if created else None
            except ValueError:
                errors.append(f"line {line}: created_at {created!r} is not {_TIME_HELP}")
                continue
            email = cell(c.email)
            leads.append(
                Lead(
                    source=SOURCE,
                    source_id=source_id,
                    company_name=cell(c.company) or None,
                    website=cell(c.website) or None,
                    domain=cell(c.domain) or None,
                    country=cell(c.country) or None,
                    status=cell(c.status) or None,
                    emails=(email,) if email else (),
                    phones=_split(cell(c.phone)),
                    created_at=created_at,
                )
            )
        _raise(self.path, errors)
        return tuple(leads)


def _needed(c: LeadColumns) -> dict[str, str]:
    """The columns the header must have: the required ones, and every optional one the mapping
    names explicitly (an optional column left at its default name may be absent)."""
    needed = {"source_id": c.source_id, "company": c.company, "country": c.country}
    for field in ("website", "domain", "email", "phone", "status", "created_at"):
        column = getattr(c, field)
        if column and field in c.model_fields_set:
            needed[field] = column
    return needed


class CsvEventSource:
    """`EventSource` over an events CSV. Every event's type must be one of `allowed_types` (the
    ruleset's engagement types); an empty `occurred_at` is an undated event."""

    def __init__(
        self, path: Path, allowed_types: Sequence[str], columns: EventColumns | None = None
    ) -> None:
        self.path, self.allowed = path, tuple(allowed_types)
        self.columns = columns or EventColumns()
        self._events: tuple[Event, ...] | None = None

    def iter_events(self, lead_ids: Sequence[str]) -> Iterator[Event]:
        wanted = set(lead_ids)
        return (e for e in self.events() if e.lead_id in wanted)

    def events(self) -> tuple[Event, ...]:
        if self._events is None:
            self._events = self._read()
        return self._events

    def _read(self) -> tuple[Event, ...]:
        c = self.columns
        needed = {"source_id": c.source_id, "type": c.type, "occurred_at": c.occurred_at}
        errors: list[str] = []
        events: list[Event] = []
        for line, row in _rows(self.path, needed):
            source_id, kind, when = row[c.source_id], row[c.type], row[c.occurred_at]
            if not source_id:
                errors.append(f"line {line}: {c.source_id!r} (source_id) is empty")
                continue
            if kind not in self.allowed:
                errors.append(
                    f"line {line}: event type {kind!r} is not an engagement type of the ruleset "
                    f"({', '.join(self.allowed)})"
                )
                continue
            try:
                occurred_at = parse_time(when) if when else None
            except ValueError:
                errors.append(f"line {line}: occurred_at {when!r} is not {_TIME_HELP}")
                continue
            events.append(Event(lead_id=source_id, type=kind, occurred_at=occurred_at))
        _raise(self.path, errors)
        return tuple(events)
