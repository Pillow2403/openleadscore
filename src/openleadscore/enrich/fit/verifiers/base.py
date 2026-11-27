"""The verifier contract: a named, versioned check of one LLM answer, configured by typed params.

A verifier looks at a `Claim` (the answered value with its confidence and evidence) and returns
`None` to leave it as it is, or a `Step` that changes it: a new value (with a reason code), filtered
evidence, the URL of the evidence that was confirmed, or `final=True` to stop the remaining checks.

Increase `version` whenever a verifier's behaviour changes (a test enforces this), so that results
cached under an older fit version are not reused.
"""

from __future__ import annotations

import dataclasses
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from pydantic import BaseModel, ConfigDict

from openleadscore.enrich.fit.answers import UNKNOWN, Evidence, Page

if TYPE_CHECKING:
    from openleadscore.core import EvidenceKind, FitValue
    from openleadscore.enrich.fit.prices import PriceReader
    from openleadscore.scoring.ruleset import FitField

SHARED_VERSION = 3
"""Version of the code every verifier relies on: this module, `answers`, `config`, `text`,
`prices`, `keywords`, `allowed`, `verify`, `voting` and `consensus`. Increase it when any of them
changes behaviour."""


class VerifierParams(BaseModel):
    """Base of every verifier's params. Fields ending in `_ref` name a ruleset keyword set."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def spec_problems(self, field: str, fields: Mapping[str, FitField]) -> list[str]:
        """Problems with using these params on `field` of a ruleset (empty when fine)."""
        return []

    def keyword_refs(self) -> list[str]:
        return [
            value
            for name, value in self.model_dump().items()
            if name.endswith("_ref") and isinstance(value, str)
        ]


@dataclass(frozen=True, slots=True)
class Claim:
    """An answered value on its way through the verifiers.

    `answer_detail` is the LLM's extra answer for the value. `kind` and `detail` are recorded by a
    check that confirmed the evidence on the page: where it was found, and the extra answer.
    """

    value: str
    confidence: float
    evidence: tuple[Evidence, ...]
    url: str | None = None
    answer_detail: str | None = None
    kind: EvidenceKind | None = None
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class Step:
    """What a verifier did. `reason` is set when it changed the value."""

    claim: Claim
    reason: str | None = None
    detail: str = ""
    final: bool = False


@dataclass(frozen=True, slots=True)
class Tools:
    """Region-specific helpers shared by the verifiers of one ruleset."""

    keywords: Mapping[str, re.Pattern[str]]
    prices: PriceReader


def updated(claim: Claim, **changes: object) -> Step:
    """Same value, with other attributes (evidence, url) replaced."""
    return Step(dataclasses.replace(claim, **changes))  # type: ignore[arg-type]


def changed(claim: Claim, value: str, reason: str, detail: str) -> Step:
    """A new value. The confirmed evidence (URL, kind, detail) no longer applies."""
    return Step(
        Claim(value, claim.confidence, claim.evidence, answer_detail=claim.answer_detail),
        reason,
        detail,
    )


def rejected(claim: Claim, reason: str, detail: str) -> Step:
    """The answer did not pass: the value becomes unknown."""
    return changed(claim, UNKNOWN, reason, detail)


def valid_regex(pattern: str) -> str:
    """`pattern` if it compiles; otherwise a ValueError that names it."""
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"invalid regular expression {pattern!r}: {exc}") from exc
    return pattern


def is_known(value: FitValue | None) -> bool:
    return value is not None and value != UNKNOWN


class Verifier[P: VerifierParams](ABC):
    name: ClassVar[str]
    version: ClassVar[int]
    params_model: ClassVar[type[VerifierParams]]

    def __init__(self, params: P, tools: Tools) -> None:
        self.params = params
        self.tools = tools

    @abstractmethod
    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        """Check one answer. `known` holds the verified values of fields checked earlier."""

    def after_vote(self, value: FitValue, voted: Mapping[str, FitValue]) -> FitValue | None:
        """Optionally replace a value after voting; `voted` holds the fields voted earlier."""
        return None

    def keyword(self, ref: str) -> re.Pattern[str]:
        return self.tools.keywords[ref]


def undeclared(values: Iterable[str], field: str, fields: Mapping[str, FitField]) -> list[str]:
    """A problem message when `values` are not all declared values of `field`."""
    declared = fields[field].values or ()
    missing = [value for value in values if value not in declared]
    return [f"values {missing} are not declared for field {field!r}"] if missing else []


def earlier_enum(other: str, field: str, fields: Mapping[str, FitField]) -> list[str]:
    """`other` must be an enum field declared before `field` (fields are checked in order)."""
    names = list(fields)
    if other not in fields or names.index(other) >= names.index(field):
        return [f"field {other!r} must be declared before {field!r}"]
    if fields[other].type != "enum":
        return [f"field {other!r} must be an enum"]
    return []
