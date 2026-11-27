"""Typed errors (ARCHITECTURE section 6), so the core can decide to stop, retry later or skip.

Each error carries a short `code` (for example `timeout` or `http_404`) and an optional `detail`
for diagnosis, such as the URL and status that failed. Neither may contain a secret.
"""


class PipelineError(Exception):
    """Base of the typed errors."""

    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class TransientError(PipelineError):
    """May succeed later (timeout, connection error, server error): retry in a later run."""


class NotFoundError(PipelineError):
    """The thing does not exist or has no usable content (unknown domain, 404, parked domain)."""


class BlockedError(PipelineError):
    """The website refuses us (robots.txt disallows, anti-bot page, 403): skip it, never work
    around it."""


class StopRunError(PipelineError):
    """Nothing more can succeed in this run (no access, no credit, no budget): stop the whole run
    and cache nothing for the item being processed."""


class AuthError(StopRunError):
    """The credentials are wrong or lack a permission."""


class QuotaError(StopRunError):
    """The provider account has no credit or quota left."""


class ModelNotFoundError(StopRunError):
    """The configured model does not exist or the key cannot use it."""
