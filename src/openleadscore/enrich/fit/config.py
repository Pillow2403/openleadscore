"""Ruleset sections that configure the fit stage: verifier calls, keywords, regions, currencies
and what to look for in downloaded pages.

These models are part of the ruleset schema (`openleadscore.scoring.ruleset`).
"""

from collections.abc import Collection
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    GetJsonSchemaHandler,
    JsonValue,
    PositiveFloat,
    PositiveInt,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from openleadscore.enrich.fit.verifiers.base import valid_regex
from openleadscore.enrich.fit.verifiers.registry import VERIFIERS, VerifierParams


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class KeywordEntry(_Strict):
    """A regular expression for one language, or for several languages at once.

    Patterns are matched against normalized (lower-case) text.
    """

    lang: str | tuple[str, ...] = Field(description="Language code, or a list of codes.")
    pattern: str

    _check_pattern = field_validator("pattern")(valid_regex)

    def applies_to(self, languages: Collection[str]) -> bool:
        langs = (self.lang,) if isinstance(self.lang, str) else self.lang
        return any(lang in languages for lang in langs)


class Region(_Strict):
    """A market the fit stage runs for: which keyword languages and which price reader apply,
    and which leads belong to it.

    A lead belongs to the region when its country (or, when empty, its IP country) is one of
    `country_names` exactly (case-insensitive), or is recognised as one of the ISO codes in
    `countries`.
    """

    languages: tuple[str, ...] = Field(min_length=1)
    prices: Literal["us_dollar", "multi_currency"]
    countries: tuple[Annotated[str, Field(pattern=r"^[A-Z]{2}$")], ...] = Field(
        default=(), description="ISO 3166-1 alpha-2 codes."
    )
    country_names: tuple[str, ...] = Field(
        default=(), description="Country values matched literally, in lower case."
    )

    @field_validator("country_names")
    @classmethod
    def _lower_case(cls, names: tuple[str, ...]) -> tuple[str, ...]:
        bad = [name for name in names if name != name.strip().lower() or not name]
        if bad:
            raise ValueError(f"country_names must be lower case without outer spaces: {bad}")
        return names


class Currencies(_Strict):
    """Fixed exchange rates and currency words for the `multi_currency` price reader."""

    rates_date: str = Field(description="Date of the reference rates (YYYY-MM-DD).")
    per_eur: dict[str, PositiveFloat] = Field(description="Units of each currency per 1 EUR.")
    words: dict[str, tuple[str, ...]] = Field(
        description="Currency -> regular expressions for its symbols and names (lower case)."
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if "USD" not in self.per_eur:
            raise ValueError("per_eur must include USD (prices are compared in USD)")
        missing = sorted(set(self.words) - set(self.per_eur))
        if missing:
            raise ValueError(f"words for currencies without a rate: {missing}")
        for patterns in self.words.values():
            for pattern in patterns:
                valid_regex(pattern)
        return self

    def usd_per_unit(self) -> dict[str, float]:
        return {currency: self.per_eur["USD"] / rate for currency, rate in self.per_eur.items()}


class LinkWordEntry(_Strict):
    """Lower-case words marking a kind of related page, for one language or for every region."""

    lang: str | tuple[str, ...] = Field(description='Language code, list of codes, or "*" (all).')
    words: tuple[str, ...] = Field(min_length=1)

    @field_validator("words")
    @classmethod
    def _lower_case(cls, words: tuple[str, ...]) -> tuple[str, ...]:
        bad = [word for word in words if word != word.lower() or not word.strip()]
        if bad:
            raise ValueError(f"link words must be lower case and not blank: {bad}")
        return words

    def applies_to(self, languages: Collection[str]) -> bool:
        langs = (self.lang,) if isinstance(self.lang, str) else self.lang
        return any(lang == "*" or lang in languages for lang in langs)


class MentionScan(_Strict):
    """Find the values of a field in the raw HTML and show the model the text around them.

    The patterns are the `name_patterns` of the field's `quote_in_page` verifier.
    """

    field: str
    max_per_value: PositiveInt = Field(description="Matches kept per value and page.")
    snippet_chars: PositiveInt = Field(description="Characters kept on each side of a match.")


class AssociationScan(_Strict):
    """Association links and logos: link targets on these domains (subdomains included), and
    images whose alt text, title or file name matches a name pattern (case-insensitive)."""

    domains: dict[str, str] = Field(description="Domain (lower case, no www.) -> association.")
    name_patterns: dict[str, str] = Field(description="Association -> regular expression.")
    max_per_page: PositiveInt

    @field_validator("name_patterns")
    @classmethod
    def _compiles(cls, patterns: dict[str, str]) -> dict[str, str]:
        for pattern in patterns.values():
            valid_regex(pattern)
        return patterns


class PageScanConfig(_Strict):
    """What the fit stage looks for in downloaded pages, besides the text."""

    link_words: dict[str, tuple[LinkWordEntry, ...]] = Field(
        default_factory=dict,
        description="Page kind (about, brands, shop, services) -> industry words, added to the "
        "generic words in code.",
    )
    mentions: MentionScan | None = None
    associations: AssociationScan | None = None


class VerifierCall(_Strict):
    """One verifier of a fit field. Written in YAML as `{verifier_name: {param: value}}`."""

    name: str
    params: dict[str, JsonValue]

    @model_validator(mode="before")
    @classmethod
    def _from_mapping(cls, data: Any) -> Any:
        if isinstance(data, dict) and set(data) != {"name", "params"}:
            if len(data) != 1:
                raise ValueError("write each verifier as {verifier_name: {params}}")
            ((name, params),) = data.items()
            return {"name": name, "params": {} if params is None else params}
        return data

    @model_validator(mode="after")
    def _known_and_valid(self) -> Self:
        if self.name not in VERIFIERS:
            raise ValueError(
                f"verifier {self.name!r} does not exist (known: {', '.join(sorted(VERIFIERS))})"
            )
        try:
            self.parsed_params()
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(part) for part in error['loc']) or 'params'}: {error['msg']}"
                for error in exc.errors()
            )
            raise ValueError(f"verifier {self.name!r}: {problems}") from None
        return self

    def parsed_params(self) -> VerifierParams:
        return VERIFIERS[self.name].params_model.model_validate(self.params)

    @classmethod
    def __get_pydantic_json_schema__(
        cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        return {
            "title": "VerifierCall",
            "description": cls.__doc__,
            "oneOf": [
                {
                    "type": "object",
                    "properties": {name: VERIFIERS[name].params_model.model_json_schema()},
                    "required": [name],
                    "additionalProperties": False,
                }
                for name in sorted(VERIFIERS)
            ],
        }
