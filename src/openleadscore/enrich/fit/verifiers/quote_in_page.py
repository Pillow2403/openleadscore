"""The quoted evidence must really appear on the downloaded page."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TYPE_CHECKING

from pydantic import Field, field_validator

from openleadscore.core import FitValue
from openleadscore.enrich.fit.answers import UNKNOWN, Page
from openleadscore.enrich.fit.text import first_found, matching_signal
from openleadscore.enrich.fit.verifiers.base import (
    Claim,
    Step,
    Tools,
    Verifier,
    VerifierParams,
    rejected,
    undeclared,
    updated,
    valid_regex,
)

if TYPE_CHECKING:
    from openleadscore.scoring.ruleset import FitField


class QuoteInPageParams(VerifierParams):
    values: tuple[str, ...] | None = Field(
        default=None, description="Check only these values (default: every known value)."
    )
    name_patterns: dict[str, str] | None = Field(
        default=None,
        description="Value -> regular expression the quote must match (case-insensitive), "
        "for example the brand name. Must cover every declared value.",
    )
    page_signals: bool = Field(
        default=False, description="Also accept a quote that matches a link or image signal."
    )

    @field_validator("name_patterns")
    @classmethod
    def _compiles(cls, patterns: dict[str, str] | None) -> dict[str, str] | None:
        for pattern in (patterns or {}).values():
            valid_regex(pattern)
        return patterns

    def spec_problems(self, field: str, fields: Mapping[str, FitField]) -> list[str]:
        problems = undeclared(self.values or (), field, fields)
        if self.name_patterns is not None:
            problems += undeclared(self.name_patterns, field, fields)
            missing = sorted(set(fields[field].values or ()) - set(self.name_patterns))
            if missing:
                problems.append(f"name_patterns has no pattern for {missing}")
        return problems


class QuoteInPage(Verifier[QuoteInPageParams]):
    """Accepts the value when a quote is found on the page (and names the value, if configured),
    or matches a page signal when `page_signals` is on; otherwise rejects it.

    On acceptance it records where the evidence was found (text, link or image) and keeps the
    LLM's extra answer for the value (for example the association name).
    """

    name = "quote_in_page"
    version = 2
    params_model = QuoteInPageParams

    def __init__(self, params: QuoteInPageParams, tools: Tools) -> None:
        super().__init__(params, tools)
        self._names = {
            value: re.compile(pattern, re.I)
            for value, pattern in (params.name_patterns or {}).items()
        }

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        values = self.params.values
        if claim.value == UNKNOWN or (values is not None and claim.value not in values):
            return None
        found = first_found(claim.evidence, page.corpus, self._names.get(claim.value))
        if found is not None:
            return updated(claim, url=found.url, kind="text", detail=claim.answer_detail)
        if self.params.page_signals and (signal := matching_signal(claim.evidence, page.signals)):
            return updated(claim, url=signal.url, kind=signal.kind, detail=claim.answer_detail)
        return rejected(claim, "quote_not_found", "quote not found in the downloaded content")
