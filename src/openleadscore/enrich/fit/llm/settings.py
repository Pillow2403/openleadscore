"""How the fit stage calls the model. Defaults are the original system's production settings.

No temperature, top_p or seed: the original system's model rejects temperature and top_p when
reasoning is on and has no seed parameter, so stability comes from several calls and a majority
vote.
"""

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, PositiveFloat, PositiveInt


class LlmSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str = "gpt-6-luna"
    reasoning_effort: str = "low"
    runs: PositiveInt = Field(default=3, description="Calls per domain for the majority vote.")
    max_output_tokens: PositiveInt = 4000
    estimated_output_tokens: PositiveInt = Field(
        default=1200, description="Output tokens (reasoning included) assumed by the budget."
    )
    service_tier: str | None = Field(
        default=None, description="Tier sent with each request; none lets the account decide."
    )
    timeout_seconds: PositiveFloat = 120
    max_retries: NonNegativeInt = Field(default=2, description="Retries after a transient error.")
    retry_backoff_seconds: PositiveFloat = Field(
        default=2.0, description="Wait before retry k (0-based): backoff * 2**k seconds."
    )
    preflight_max_tokens: PositiveInt = 32
