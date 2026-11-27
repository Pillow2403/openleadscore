"""What one LLM run answered about a company, and the page content it was asked about."""

from collections.abc import Iterable
from typing import Literal

from openleadscore.core.models import FrozenModel
from openleadscore.enrich.fit.text import normalize

UNKNOWN = "unknown"
"""The value of a field the LLM could not answer, or whose answer did not pass the checks."""


class Evidence(FrozenModel):
    """A sentence the LLM says it copied from a page, and that page's URL."""

    quote: str
    url: str


class FieldAnswer(FrozenModel):
    """The LLM's answer for one value: the value, its confidence (0 to 1) and its evidence.

    `detail` is an extra answer about the value, such as the name of the association; it is kept
    only when a `quote_in_page` check confirms the value.
    """

    value: str
    confidence: float
    evidence: tuple[Evidence, ...] = ()
    detail: str | None = None


class LlmAnswer(FrozenModel):
    """One LLM run. Enum fields have one answer; multi_enum fields have one answer per value.

    A field the run did not answer is treated as `unknown`.
    """

    fields: dict[str, FieldAnswer | tuple[FieldAnswer, ...]]


class PageSignal(FrozenModel):
    """A non-text sign found in the page HTML, such as a link or a logo image.

    `detail` is what the sign says (link target, image alt text or file name); `url` is the page
    that carries it.
    """

    kind: Literal["link", "image"]
    url: str
    detail: str


class Page(FrozenModel):
    """The downloaded content of one company website, prepared for quote checks.

    `corpus` must be normalized with `text.normalize`; build it with `Page.from_texts`.
    """

    corpus: str
    signals: tuple[PageSignal, ...] = ()

    @classmethod
    def from_texts(cls, texts: Iterable[str], signals: Iterable[PageSignal] = ()) -> "Page":
        """All page texts joined by a space, then normalized."""
        return cls(corpus=normalize(" ".join(texts)), signals=tuple(signals))
