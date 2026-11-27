"""Which sink writes a file (ADR-0019): chosen by the file name's ending.

The built-in sinks are CSV and Excel. A separate package can add one through the entry point
group `openleadscore.sinks` (`name = "package.module:SinkClass"`); the class is created without
arguments and must not take a name or an ending already used.
"""

from collections.abc import Callable, Iterable
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path

from openleadscore.sinks.base import Sink
from openleadscore.sinks.csv_sink import CsvSink
from openleadscore.sinks.excel_sink import ExcelSink

ENTRY_POINT_GROUP = "openleadscore.sinks"


class SinkError(ValueError):
    """No sink writes the file, or two sinks claim the same name or ending."""


def _plugins() -> Iterable[EntryPoint]:
    return entry_points(group=ENTRY_POINT_GROUP)


def available(plugins: Callable[[], Iterable[EntryPoint]] = _plugins) -> tuple[Sink, ...]:
    """The built-in sinks, then those of installed plugins."""
    found: list[Sink] = [CsvSink(), ExcelSink()]
    for entry in plugins():
        sink: Sink = entry.load()()
        clash = [
            s.name for s in found if s.name == sink.name or set(s.suffixes) & set(sink.suffixes)
        ]
        if clash:
            raise SinkError(
                f"sink plugin {entry.value!r} uses the name or an ending of sink {clash[0]!r}"
            )
        found.append(sink)
    return tuple(found)


def sink_for(path: Path, sinks: Iterable[Sink] | None = None) -> Sink:
    """The sink for `path`'s ending (case-insensitive)."""
    choices = tuple(sinks) if sinks is not None else available()
    suffix = path.suffix.lower()
    for sink in choices:
        if suffix in sink.suffixes:
            return sink
    endings = ", ".join(s for sink in choices for s in sink.suffixes)
    raise SinkError(f"{path}: no sink writes {suffix or 'files without an ending'} (use {endings})")
