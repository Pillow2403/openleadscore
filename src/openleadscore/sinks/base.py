"""The sink contract (ARCHITECTURE section 6, ADR-0019)."""

from pathlib import Path
from typing import Protocol

from openleadscore.sinks.model import ScoreOutput


class Sink(Protocol):
    name: str
    suffixes: tuple[str, ...]
    """File name endings this sink writes, lower case, such as `.xlsx`."""

    def write(self, output: ScoreOutput, path: Path) -> None: ...
