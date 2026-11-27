"""Evidence of the score output (shown as its CSV text): the quote a run gave for a verified
value, with its page."""

from datetime import UTC, datetime, timedelta

from pydantic import JsonValue

from openleadscore.core import FitResult, FitStatus
from openleadscore.score.report import evidence
from openleadscore.sinks.csv_sink import evidence_text
from openleadscore.store.records import FitRecord

AT = datetime(2026, 11, 20, tzinfo=UTC)
PAGE = "https://shop.example/brands"


def texts(stored: FitRecord | None) -> list[str]:
    return [evidence_text(item) for item in evidence(stored)]


def record(results: tuple[FitResult, ...], answers: JsonValue) -> FitRecord:
    return FitRecord(
        domain="shop.example",
        region="US",
        fit_version="v",
        content_hash="h",
        status="ok",
        model="m",
        researched_at=AT,
        expires_at=AT + timedelta(days=1),
        results=results,
        answers=answers,
    )


BRANDS = FitResult(
    field="competitor_brands",
    status=FitStatus.OK,
    value=("Brand A", "Brand B"),
    evidence_urls={"Brand A": PAGE, "Brand B": PAGE},
)
SEGMENT = FitResult(field="segment", status=FitStatus.UNKNOWN)


def answer(**fields: JsonValue) -> JsonValue:
    return {"answer": {"fields": fields}, "extras": {}}


def test_quotes_of_multi_value_fields_and_values_without_a_quote() -> None:
    brand_a: JsonValue = {
        "value": "Brand A",
        "confidence": 1,
        "evidence": [{"quote": "We sell Brand A.", "url": PAGE}],
    }
    brand_b: JsonValue = {
        "value": "Brand B",
        "confidence": 1,
        "evidence": [{"quote": "B", "url": "https://x.example/"}],
    }
    runs: JsonValue = {
        "runs": [
            answer(segment={"value": "unknown", "confidence": 0}),
            answer(competitor_brands=[brand_a, brand_b]),
        ]
    }
    assert texts(record((BRANDS, SEGMENT), runs)) == [
        f'competitor_brands=Brand A: "We sell Brand A." <{PAGE}>',
        f"competitor_brands=Brand B: <{PAGE}>",  # its quote is on another page
    ]


def test_no_answers_kept() -> None:
    assert texts(record((BRANDS,), None)) == [
        f"competitor_brands=Brand A: <{PAGE}>",
        f"competitor_brands=Brand B: <{PAGE}>",
    ]
    assert texts(None) == []
