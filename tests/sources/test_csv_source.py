"""Leads and events CSV files (BL-003, ADR-0018): column mapping and clear errors. Fictional
data."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from openleadscore.sources.base import EventSource, SourceConnector
from openleadscore.sources.csv_source import (
    MAX_ERRORS,
    CsvEventSource,
    CsvLeadSource,
    CsvSourceError,
    LeadColumns,
    load_mapping,
    parse_time,
)

TYPES = ("wholesale_form", "email_open")


def write(tmp_path: Path, text: str, name: str = "leads.csv", encoding: str = "utf-8") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding=encoding)
    return path


def test_leads_with_the_default_column_names(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "source_id,company,website,country,email,phone,status,created_at\n"
        "L-1, Wig Studio ,https://wig-studio.example/,US,Hello@Wig-Studio.example,"
        "401 555 0100; 401 555 0101,new,2026-11-20\n"
        "L-2,Quiet Salon,,US,,,,\n",
    )
    source = CsvLeadSource(path)
    first, second = source.leads()
    assert source.leads() == (first, second)  # read once
    assert (first.source, first.source_id, first.company_name) == ("csv", "L-1", "Wig Studio")
    assert (first.website, first.domain, first.country) == (
        "https://wig-studio.example/",
        None,
        "US",
    )
    assert first.emails == ("Hello@Wig-Studio.example",)  # parsed by sources/leads.py
    assert first.phones == ("401 555 0100", "401 555 0101")
    assert (first.status, first.created_at) == ("new", datetime(2026, 11, 20, tzinfo=UTC))
    assert (second.website, second.emails, second.phones, second.created_at) == (
        None,
        (),
        (),
        None,
    )


def test_a_domain_column_alone_is_enough_and_optional_columns_may_be_absent(
    tmp_path: Path,
) -> None:
    path = write(
        tmp_path, "source_id,company,domain,country\nL-1,Wig Studio,wig-studio.example,US\n"
    )
    (lead,) = CsvLeadSource(path).leads()
    assert (lead.domain, lead.website, lead.emails) == ("wig-studio.example", None, ())


def test_a_byte_order_mark_as_excel_writes_it_is_accepted(tmp_path: Path) -> None:
    path = write(
        tmp_path, "source_id,company,website,country\nL-1,A,a.example,US\n", encoding="utf-8-sig"
    )
    assert CsvLeadSource(path).leads()[0].source_id == "L-1"


def test_a_mapping_file_names_the_users_own_columns(tmp_path: Path) -> None:
    mapping = write(
        tmp_path,
        "leads:\n  source_id: Record ID\n  company: Company name\n  website: Website URL\n"
        "  domain: null\n  country: Country/Region\n  email: Email\n  created_at: Create Date\n"
        "events:\n  source_id: Record ID\n  type: Activity\n  occurred_at: Date\n",
        "mapping.yaml",
    )
    columns = load_mapping(mapping)
    path = write(
        tmp_path,
        "Record ID,Company name,Website URL,Country/Region,Email,Create Date\n"
        "101,Wig Studio,wig-studio.example,United States,a@wig-studio.example,2026-11-20T09:30\n",
    )
    (lead,) = CsvLeadSource(path, columns.leads).leads()
    assert (lead.source_id, lead.company_name, lead.country) == (
        "101",
        "Wig Studio",
        "United States",
    )
    assert lead.created_at == datetime(2026, 11, 20, 9, 30, tzinfo=UTC)
    events = write(tmp_path, "Record ID,Activity,Date\n101,email_open,2026-11-21\n", "events.csv")
    (event,) = CsvEventSource(events, TYPES, columns.events).events()
    assert (event.lead_id, event.type) == ("101", "email_open")


def test_without_a_mapping_file_the_default_names_are_used() -> None:
    assert load_mapping(None).leads == LeadColumns()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("leads: [", "is not valid YAML"),
        ("leads:\n  website: null\n  domain: null\n", "map a website column, a domain column"),
        ("leads:\n  sourceid: Id\n", "leads.sourceid: Extra inputs are not permitted"),
    ],
)
def test_a_bad_mapping_file_is_reported(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(CsvSourceError, match=message):
        load_mapping(write(tmp_path, text, "mapping.yaml"))


def test_a_missing_mapping_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(CsvSourceError, match="cannot read the mapping file"):
        load_mapping(tmp_path / "missing.yaml")


def test_missing_columns_are_named_with_the_header_found(tmp_path: Path) -> None:
    path = write(tmp_path, "id,name\n1,A\n")
    with pytest.raises(CsvSourceError) as caught:
        CsvLeadSource(path).leads()
    message = str(caught.value)
    assert "missing columns 'source_id' (source_id), 'company' (company), 'country' (country)" in (
        message
    )
    assert "'website' or 'domain'" in message
    assert "the header has 'id', 'name'" in message and "--mapping" in message


def test_an_optional_column_named_in_the_mapping_must_exist(tmp_path: Path) -> None:
    path = write(tmp_path, "source_id,company,website,country\nL-1,A,a.example,US\n")
    columns = LeadColumns(email="E-mail")
    with pytest.raises(CsvSourceError, match="missing columns 'E-mail' \\(email\\)"):
        CsvLeadSource(path, columns).leads()


def test_row_problems_are_reported_together_with_their_line_numbers(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "source_id,company,website,country,created_at\n"
        "L-1,A,a.example,US,2026-11-20\n"
        ",B,b.example,US,\n"
        "L-1,C,c.example,US,\n"
        "L-4,D,d.example,US,20/11/2026\n",
    )
    with pytest.raises(CsvSourceError) as caught:
        CsvLeadSource(path).leads()
    lines = str(caught.value).splitlines()
    assert lines[0] == f"3 problems in {path}:"
    assert lines[1].endswith("line 3: 'source_id' (source_id) is empty")
    assert lines[2].endswith("line 4: source_id 'L-1' is also on line 2")
    assert lines[3].endswith(
        "line 5: created_at '20/11/2026' is not an ISO 8601 date such as 2026-11-20 or "
        "2026-11-20T14:30"
    )


def test_a_quoted_cell_with_a_line_break_keeps_the_line_numbers_of_the_file(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        'source_id,company,website,country\nL-1,"Two\nlines",a.example,US\n,B,b.example,US\n',
    )
    with pytest.raises(CsvSourceError, match="line 4: 'source_id'"):
        CsvLeadSource(path).leads()


def test_at_most_max_errors_are_listed(tmp_path: Path) -> None:
    rows = "".join(",A,a.example,US\n" for _ in range(MAX_ERRORS + 5))
    path = write(tmp_path, "source_id,company,website,country\n" + rows)
    with pytest.raises(CsvSourceError) as caught:
        CsvLeadSource(path).leads()
    lines = str(caught.value).splitlines()
    assert lines[0] == f"{MAX_ERRORS + 5} problems in {path} (and 5 more):"
    assert len(lines) == 1 + MAX_ERRORS


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"source_id,company,website,country\nL-1,Caf\xe9,a.example,US\n", "is not UTF-8 text"),
        (
            b"source_id,company,website,country\n" + b"L-1,A,a.example,US\n" * 3000 + b"\xe9\n",
            "is not UTF-8 text",
        ),  # past the first block read
        (b'source_id,company,website,country\nL-1,"A\0,a.example,US\n', "line 2"),
    ],
)
def test_unreadable_content_is_reported(tmp_path: Path, content: bytes, message: str) -> None:
    path = tmp_path / "leads.csv"
    path.write_bytes(content)
    with pytest.raises(CsvSourceError, match=message):
        CsvLeadSource(path).leads()


def test_a_missing_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(CsvSourceError, match="cannot read the file"):
        CsvLeadSource(tmp_path / "missing.csv").leads()


def test_since_gives_newer_leads_and_those_without_a_date(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "source_id,company,website,country,created_at\n"
        "old,A,a.example,US,2026-01-01\nnew,B,b.example,US,2026-11-20\nundated,C,c.example,US,\n",
    )
    since = datetime(2026, 6, 1, tzinfo=UTC)
    assert [lead.source_id for lead in CsvLeadSource(path).iter_leads(since)] == ["new", "undated"]
    assert len(list(CsvLeadSource(path).iter_leads())) == 3


def test_events_of_declared_types_with_dates_or_undated(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "source_id,type,occurred_at\nL-1,wholesale_form,2026-11-20T14:30:00Z\nL-1,email_open,\n"
        "L-2,email_open,2026-11-21T10:00+01:00\n",
        "events.csv",
    )
    source = CsvEventSource(path, TYPES)
    form, opened, other = source.events()
    assert form.occurred_at == datetime(2026, 11, 20, 14, 30, tzinfo=UTC)
    assert opened.occurred_at is None  # an undated event
    assert other.occurred_at == datetime(2026, 11, 21, 9, tzinfo=UTC)
    assert [e.type for e in source.iter_events(["L-1"])] == ["wholesale_form", "email_open"]


def test_an_undeclared_event_type_and_a_bad_date_are_reported(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "source_id,type,occurred_at\nL-1,webinar,2026-11-20\nL-1,email_open,yesterday\n"
        ",email_open,2026-11-20\n",
        "events.csv",
    )
    with pytest.raises(CsvSourceError) as caught:
        CsvEventSource(path, TYPES).events()
    lines = str(caught.value).splitlines()
    assert lines[1].endswith(
        "line 2: event type 'webinar' is not an engagement type of the ruleset "
        "(wholesale_form, email_open)"
    )
    assert lines[2].endswith(
        "line 3: occurred_at 'yesterday' is not an ISO 8601 date such as 2026-11-20 or "
        "2026-11-20T14:30"
    )
    assert lines[3].endswith("line 4: 'source_id' (source_id) is empty")


def test_parse_time_treats_a_time_without_offset_as_utc() -> None:
    assert parse_time("2026-11-20") == datetime(2026, 11, 20, tzinfo=UTC)
    with pytest.raises(ValueError):
        parse_time("Nov 20")


def test_the_csv_sources_meet_the_source_contracts(tmp_path: Path) -> None:
    path = write(tmp_path, "source_id,company,website,country\nL-1,A,a.example,US\n")
    events_path = write(tmp_path, "source_id,type,occurred_at\nL-1,email_open,\n", "events.csv")
    leads: SourceConnector = CsvLeadSource(path)
    events: EventSource = CsvEventSource(events_path, TYPES)
    assert (leads.name, [lead.source_id for lead in leads.iter_leads()]) == ("csv", ["L-1"])
    assert [e.lead_id for e in events.iter_events(["L-1", "L-2"])] == ["L-1"]
