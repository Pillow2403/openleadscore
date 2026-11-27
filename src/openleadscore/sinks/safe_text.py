"""Text from outside (websites, OpenStreetMap, the user's files) that a spreadsheet must not run
as a formula (BL-070, BL-071). Every CSV the project writes goes through `SafeCsvWriter`.

A spreadsheet that opens a CSV may treat a cell that starts with `=`, `+`, `-`, `@`, a tab or a
carriage return as a formula. Such a cell gets a leading `'`, as OWASP recommends for CSV
injection, so it is shown as text. Only the external text columns declared below, one set per
export, are changed: numbers (points, totals, counts, cost) and values the code or the ruleset
defines (status, label, flags, reasons, research state) keep their exact form. The Excel sink
needs no prefix: it writes every text cell as text (ADR-0019), where a `'` would be shown as a
character.
"""

import csv
from collections.abc import Collection, Iterable, Sequence
from typing import TextIO

FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
ESCAPE = "'"

EXTERNAL_TEXT_COLUMNS = frozenset(
    {
        "source_id",  # the user's leads file
        "domain",  # the user's file or a website address
        "name",  # company name from the user's file or OpenStreetMap
        "breakdown",  # reasons quote found emails, pages and fit values
        "evidence",  # quotes, values and URLs from websites
        "emails",
        "phones",  # "+1 401 ..." becomes "'+1 401 ..."
    }
)
"""The CSV columns of `ols score` whose text comes from outside."""

DISCOVERY_EXTERNAL_TEXT_COLUMNS = frozenset(
    {
        "domain",
        "name",  # every value below is an OpenStreetMap tag value, written by mappers
        "website",
        "email",
        "phone",
        "address",
        "state",
        "country",
        "matched_tags",
    }
)
"""The columns of the `ols discover` CSV whose text comes from OpenStreetMap."""

CALL_LIST_EXTERNAL_TEXT_COLUMNS = frozenset(
    {"name", "phone", "email", "address", "state", "country", "website"}
)
"""The columns of the `ols discover --call-list` CSV whose text comes from OpenStreetMap."""

RESEARCH_EXTERNAL_TEXT_COLUMNS = frozenset({"domain"})
"""The columns of the `ols research` CSV whose text comes from outside (the domains file), plus
the value column of every fit field (`research_external_columns`)."""


def research_external_columns(fields: Iterable[str]) -> frozenset[str]:
    """`RESEARCH_EXTERNAL_TEXT_COLUMNS` and the value column of each fit field."""
    return RESEARCH_EXTERNAL_TEXT_COLUMNS | frozenset(fields)


def safe_cell(value: object) -> object:
    """`value` with a leading `'` when it is text that starts like a formula."""
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return ESCAPE + value
    return value


class SafeCsvWriter:
    """A `csv.writer` that writes `header` first, then rows whose cells in `external` columns
    are passed through `safe_cell`. A row must have one cell per header column."""

    def __init__(self, handle: TextIO, header: Sequence[str], external: Collection[str]) -> None:
        self._writer = csv.writer(handle)
        self._external = [column in external for column in header]
        self._writer.writerow(header)

    def writerow(self, row: Sequence[object]) -> None:
        self._writer.writerow(
            [safe_cell(c) if ext else c for c, ext in zip(row, self._external, strict=True)]
        )
