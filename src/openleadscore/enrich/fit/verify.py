"""Check one LLM run against the downloaded page with the verifiers of a ruleset.

Fields are checked in the order the ruleset declares them, so a verifier can use the verified value
of an earlier field. For each answered value: the value must be declared (`allowed`), then the
field's verifiers run in their listed order. A multi_enum field checks each answered value on its
own and keeps those that pass, each once, in answer order.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from openleadscore.core import EvidenceKind, FitValue
from openleadscore.enrich.fit.allowed import allowed_item, allowed_value
from openleadscore.enrich.fit.answers import UNKNOWN, FieldAnswer, LlmAnswer, Page
from openleadscore.enrich.fit.keywords import compile_keywords
from openleadscore.enrich.fit.prices import MultiCurrency, PriceReader, us_dollar_prices
from openleadscore.enrich.fit.verifiers import Claim, Tools, Verifier, build_verifier
from openleadscore.scoring.ruleset import FieldType, FitField, Ruleset

NOT_ALLOWED = "not_allowed"


@dataclass(frozen=True, slots=True)
class Rejection:
    """Why a verifier changed an answered value. `verifier` is "allowed" for undeclared values."""

    field: str
    value: str
    verifier: str
    reason: str
    detail: str


@dataclass(frozen=True, slots=True)
class FieldVerdict:
    """The verified value of one field. Per value: the evidence URL, where the evidence was
    confirmed (text, link or image) and the LLM's extra answer, when there is one."""

    value: FitValue
    urls: Mapping[str, str]
    kinds: Mapping[str, EvidenceKind] = field(default_factory=dict)
    details: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class VerifiedAnswer:
    values: Mapping[str, FieldVerdict]
    rejections: tuple[Rejection, ...]


class FitChecker:
    """The verifiers of a ruleset, prepared for one region of that ruleset."""

    def __init__(self, ruleset: Ruleset, region: str) -> None:
        if region not in ruleset.regions:
            raise ValueError(f"region {region!r} is not declared in ruleset {ruleset.profile!r}")
        settings = ruleset.regions[region]
        tools = Tools(
            keywords=compile_keywords(ruleset.keywords, settings.languages),
            prices=_price_reader(ruleset, settings.prices),
        )
        self.fields: dict[str, FitField] = {
            name: spec
            for name, spec in ruleset.fit_fields.items()
            if spec.enabled and spec.source is None
        }
        self.verifiers: dict[str, tuple[Verifier[Any], ...]] = {
            name: tuple(
                build_verifier(call.name, call.parsed_params(), tools) for call in spec.verifiers
            )
            for name, spec in self.fields.items()
        }

    def verify(self, answer: LlmAnswer, page: Page) -> VerifiedAnswer:
        known: dict[str, FitValue] = {}
        verdicts: dict[str, FieldVerdict] = {}
        rejections: list[Rejection] = []
        for name, spec in self.fields.items():
            given = answer.fields.get(name)
            if spec.type is FieldType.MULTI_ENUM:
                items = given if isinstance(given, tuple) else ()
                verdict = self._multi(name, spec, items, page, known, rejections)
            else:
                single = given if isinstance(given, FieldAnswer) else None
                verdict = self._single(name, spec, single, page, known, rejections)
            verdicts[name] = verdict
            known[name] = verdict.value
        return VerifiedAnswer(verdicts, tuple(rejections))

    def _single(
        self,
        name: str,
        spec: FitField,
        given: FieldAnswer | None,
        page: Page,
        known: Mapping[str, FitValue],
        rejections: list[Rejection],
    ) -> FieldVerdict:
        claim = _claim(given)
        if not allowed_value(spec, claim.value):
            rejections.append(_not_allowed(name, claim.value))
            claim = Claim(UNKNOWN, claim.confidence, claim.evidence)
        claim = self._run(name, claim, page, known, rejections)
        if claim.value == UNKNOWN:
            return FieldVerdict(claim.value, {})
        return FieldVerdict(
            claim.value,
            {claim.value: claim.url} if claim.url else {},
            {claim.value: claim.kind} if claim.kind else {},
            {claim.value: claim.detail} if claim.detail is not None else {},
        )

    def _multi(
        self,
        name: str,
        spec: FitField,
        given: tuple[FieldAnswer, ...],
        page: Page,
        known: Mapping[str, FitValue],
        rejections: list[Rejection],
    ) -> FieldVerdict:
        urls: dict[str, str] = {}
        kinds: dict[str, EvidenceKind] = {}
        details: dict[str, str] = {}
        kept: dict[str, None] = {}
        for item in given:
            if not allowed_item(spec, item.value):
                rejections.append(_not_allowed(name, item.value))
                continue
            claim = self._run(name, _claim(item), page, known, rejections)
            if claim.value == item.value:
                kept.setdefault(item.value)
                if claim.url:
                    urls.setdefault(item.value, claim.url)
                if claim.kind:
                    kinds.setdefault(item.value, claim.kind)
                if claim.detail is not None:
                    details.setdefault(item.value, claim.detail)
        return FieldVerdict(tuple(kept), urls, kinds, details)

    def _run(
        self,
        name: str,
        claim: Claim,
        page: Page,
        known: Mapping[str, FitValue],
        rejections: list[Rejection],
    ) -> Claim:
        for verifier in self.verifiers[name]:
            step = verifier.check(claim, page, known)
            if step is None:
                continue
            if step.reason is not None:
                rejections.append(
                    Rejection(name, claim.value, verifier.name, step.reason, step.detail)
                )
            claim = step.claim
            if step.final:
                break
        return claim


def _claim(answer: FieldAnswer | None) -> Claim:
    if answer is None:
        return Claim(UNKNOWN, 0.0, ())
    return Claim(answer.value, answer.confidence, answer.evidence, answer_detail=answer.detail)


def _not_allowed(field: str, value: str) -> Rejection:
    return Rejection(field, value, "allowed", NOT_ALLOWED, f"{value!r} is not a declared value")


def _price_reader(ruleset: Ruleset, kind: str) -> PriceReader:
    if kind == "us_dollar":
        return us_dollar_prices
    currencies = ruleset.currencies
    if currencies is None:  # prevented by ruleset validation
        raise ValueError("the multi_currency price reader needs a 'currencies' section")
    return MultiCurrency(currencies.usd_per_unit(), currencies.words)
