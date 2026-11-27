"""The ruleset's `llm` section: which prompt files to use and the shape of the JSON answer.

The answer shape is data so that a ruleset can reproduce an existing structured-output schema key
for key. Each key of the answer either answers one fit field or is asked and kept as given (for
example a one-sentence rationale).
"""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

_KEY = r"^[a-z][a-z0-9_]*$"


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LlmAnswerSpec(_Strict):
    """One key of the JSON object the model returns, in the order the model is asked for them.

    - With `object`: an object with a value (`value_key`, or the boolean `flag_key`), an optional
      `detail_key` (text or null), `confidence` and `evidence`. For a multi_enum field the key
      holds a list of such objects, one per value.
    - Without `object`: plain text, kept as given.
    """

    key: str = Field(pattern=_KEY)
    field: str | None = Field(
        default=None, description="Fit field this key answers; none: asked and kept, not checked."
    )
    object: str | None = Field(
        default=None, pattern=r"^[A-Za-z][A-Za-z0-9]*$", description="Schema name of the object."
    )
    description: str | None = Field(default=None, description="Description of the key.")
    value_key: str = Field(default="value", pattern=_KEY)
    value_description: str | None = None
    flag_key: str | None = Field(
        default=None,
        pattern=_KEY,
        description="Boolean answer instead of a value: true means the field's first value, "
        "false its second.",
    )
    flag_description: str | None = None
    detail_key: str | None = Field(
        default=None, pattern=_KEY, description="Extra text answer kept with the value."
    )
    default: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Value of an enum field to answer when the pages show no clear sign, instead "
        "of `unknown`; it needs no evidence. Used by a generated prompt (ADR-0020).",
    )


class LlmResponseSpec(_Strict):
    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]*$", description="Name of the JSON schema.")
    answers: tuple[LlmAnswerSpec, ...] = Field(min_length=1)


class LlmConfig(_Strict):
    """Prompt files (next to the ruleset file) and the answer shape."""

    template: str | None = Field(
        default=None,
        description="Prompt template file; `{{LABELING_GUIDE}}` marks the guide. Without one the "
        "prompt is generated from the ruleset (ADR-0020).",
    )
    guide: str | None = Field(
        default=None,
        description="Labeling guide file, inserted verbatim into the prompt; required with a "
        "template. A generated prompt uses guide.md next to the ruleset when none is named.",
    )
    response: LlmResponseSpec
    service_tier: str | None = Field(
        default=None,
        pattern=r"^[a-z][a-z_]*$",
        description="Service tier sent with every request (OpenAI: default, flex, priority); "
        "none lets the provider account decide. Part of fit_version.",
    )

    @model_validator(mode="after")
    def _guide_with_template(self) -> Self:
        if self.template is not None and self.guide is None:
            raise ValueError("llm: a prompt template needs a guide file")
        return self
