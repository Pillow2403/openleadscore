"""Data files that ship with openleadscore: the example rulesets, their JSON Schema, the overlay
example and the quickstart fixtures (BL-067).

In an installed wheel they live in the package under `_data/`, with the layout of the source
repository (`rulesets/examples/`, `examples/quickstart/`), so relative paths between them, such
as the quickstart's `ruleset:`, hold in both. In a source checkout they are read from the
repository itself.
"""

from importlib.resources import files
from pathlib import Path

PACKAGED = "_data"


def data_root() -> Path:
    """The folder that holds `rulesets/` and `examples/`: the packaged copy in an installed wheel,
    else the root of the source checkout this module belongs to."""
    packaged = Path(str(files("openleadscore") / PACKAGED))
    if packaged.is_dir():
        return packaged
    return Path(__file__).resolve().parents[2]


def example_rulesets() -> dict[str, Path]:
    """Name -> `ruleset.yaml` of each example ruleset, by name."""
    examples = data_root() / "rulesets" / "examples"
    return {p.parent.name: p for p in sorted(examples.glob("*/ruleset.yaml"))}


def quickstart_fixtures() -> Path:
    return data_root() / "examples" / "quickstart"
