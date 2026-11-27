"""The ruleset's `readiness` section (ADR-0016): signals with points, exclusive groups and flags."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, PositiveInt, model_validator

from openleadscore.readiness.signals import SIGNALS

_SNAKE = r"^[a-z][a-z0-9_]*$"


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ReadinessSignal(_Strict):
    """One signal: points when the code signal `type` holds for the lead."""

    id: str = Field(pattern=r"^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*$")
    type: str = Field(description="A signal of the code registry, e.g. has_email.")
    params: dict[str, JsonValue] = Field(default_factory=dict)
    points: int
    group: str | None = Field(
        default=None,
        pattern=_SNAKE,
        description="Exclusive group: of the signals of one group that hold, only the one with "
        "the most points counts (the first listed on a tie).",
    )

    @model_validator(mode="after")
    def _known(self) -> Self:
        if self.type not in SIGNALS:
            raise ValueError(f"unknown signal type {self.type!r}; known: {', '.join(SIGNALS)}")
        SIGNALS[self.type].params.model_validate(self.params)
        return self


class ReadinessFlag(_Strict):
    """A flag set when none of the listed signals holds. A flag never excludes a lead."""

    flag: str = Field(pattern=_SNAKE)
    when_none_of: tuple[str, ...] = Field(min_length=1, description="Signal ids.")


class Readiness(_Strict):
    signals: tuple[ReadinessSignal, ...] = Field(min_length=1)
    max_points: PositiveInt | None = Field(
        default=None, description="Readiness points are capped at this value."
    )
    flags: tuple[ReadinessFlag, ...] = ()

    @model_validator(mode="after")
    def _references(self) -> Self:
        ids = [s.id for s in self.signals]
        if len(set(ids)) != len(ids):
            raise ValueError("readiness signal ids must be unique")
        unknown = sorted({i for f in self.flags for i in f.when_none_of} - set(ids))
        if unknown:
            raise ValueError(f"readiness flags refer to unknown signals: {unknown}")
        names = [f.flag for f in self.flags]
        if len(set(names)) != len(names):
            raise ValueError("readiness flag names must be unique")
        return self
