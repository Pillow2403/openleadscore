"""Builders for fit-check tests. Shops, pages and quotes are fictional."""

from collections.abc import Mapping
from functools import cache
from typing import Any

from openleadscore.core import FitValue
from openleadscore.enrich.fit.answers import Evidence, FieldAnswer, LlmAnswer, Page, PageSignal
from openleadscore.enrich.fit.keywords import compile_keywords
from openleadscore.enrich.fit.prices import MultiCurrency, PriceReader, us_dollar_prices
from openleadscore.enrich.fit.verifiers import VERIFIERS, Claim, Step, Tools, Verifier
from openleadscore.enrich.fit.verify import FitChecker
from support import wig

SHOP = "https://shop.example.com"


@cache
def checker(region: str = "US") -> FitChecker:
    return FitChecker(wig(), region)


@cache
def tools(region: str = "US") -> Tools:
    ruleset = wig()
    settings = ruleset.regions[region]
    prices: PriceReader = us_dollar_prices
    if settings.prices == "multi_currency" and ruleset.currencies is not None:
        prices = MultiCurrency(ruleset.currencies.usd_per_unit(), ruleset.currencies.words)
    return Tools(compile_keywords(ruleset.keywords, settings.languages), prices)


def verifier(name: str, region: str = "US", **params: Any) -> Verifier[Any]:
    cls = VERIFIERS[name]
    return cls(cls.params_model.model_validate(params), tools(region))


def wig_verifier(field: str, name: str, region: str = "US") -> Verifier[Any]:
    """The verifier `name` exactly as the wig ruleset configures it for `field`."""
    return next(v for v in checker(region).verifiers[field] if v.name == name)


def ev(quote: str, path: str = "/") -> Evidence:
    return Evidence(quote=quote, url=SHOP + path)


def claim(value: str, *quotes: str, confidence: float = 0.9, path: str = "/") -> Claim:
    return Claim(value, confidence, tuple(ev(q, path) for q in quotes))


def page(*texts: str, signals: tuple[PageSignal, ...] = ()) -> Page:
    return Page.from_texts(texts, signals)


def run(
    v: Verifier[Any], c: Claim, on: Page | None = None, known: Mapping[str, FitValue] | None = None
) -> Step | None:
    return v.check(c, on or page(*(e.quote for e in c.evidence)), known or {})


def outcome(
    v: Verifier[Any], c: Claim, on: Page | None = None, known: Mapping[str, FitValue] | None = None
) -> str:
    """The value after the check."""
    step = run(v, c, on, known)
    return c.value if step is None else step.claim.value


def fa(value: str, *quotes: str, confidence: float = 0.9, path: str = "/") -> FieldAnswer:
    return FieldAnswer(
        value=value, confidence=confidence, evidence=tuple(ev(q, path) for q in quotes)
    )


def answer(**fields: FieldAnswer | tuple[FieldAnswer, ...]) -> LlmAnswer:
    return LlmAnswer(fields=fields)
