"""Load a ruleset YAML file and validate it, with error messages that point at the problem."""

import os
from pathlib import Path

import yaml
from pydantic import ValidationError
from yaml.nodes import MappingNode

from openleadscore.scoring.ruleset import Ruleset


class RulesetError(ValueError):
    """A ruleset file could not be read or is invalid. `problems` lists every issue found."""

    def __init__(self, source: str, problems: list[str]) -> None:
        self.source = source
        self.problems = tuple(problems)
        super().__init__(f"{source}: invalid ruleset\n" + "\n".join(f"  - {p}" for p in problems))


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys instead of keeping the last one."""

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[object, object]:
        seen: set[object] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key {key!r}", key_node.start_mark
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def load_ruleset(path: Path) -> Ruleset:
    """Load and validate a ruleset file, with the sections it inherits through `extends`."""
    data, _ = _resolved(path, ())
    return _validate(data, str(path))


def ruleset_dir(path: Path) -> Path:
    """The directory the ruleset's prompt files (`llm.template`, `llm.guide`) are relative to:
    that of the file in the `extends` chain that declares the `llm` section."""
    _, origins = _resolved(path, ())
    return origins.get("llm", path).parent


def parse_ruleset(text: str, source: str = "<string>") -> Ruleset:
    """Validate ruleset text that does not extend another ruleset (`extends` needs a file)."""
    data = _parse(text, source)
    if "extends" in data:
        raise RulesetError(source, ["extends needs a ruleset file: use load_ruleset"])
    return _validate(data, source)


def _parse(text: str, source: str) -> dict[str, object]:
    try:
        data = yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 - SafeLoader subclass
    except yaml.YAMLError as exc:
        raise RulesetError(source, [f"YAML error: {exc}"]) from exc
    if not isinstance(data, dict):
        raise RulesetError(source, ["the top level must be a mapping of ruleset sections"])
    return data


def _read(path: Path) -> dict[str, object]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RulesetError(str(path), [f"cannot read file: {exc.strerror}"]) from exc
    return _parse(text, str(path))


def _resolved(path: Path, chain: tuple[Path, ...]) -> tuple[dict[str, object], dict[str, Path]]:
    """The sections of `path` over those it extends (`null` removes an inherited section), and
    the file each section comes from."""
    real = path.resolve()
    if real in chain:
        cycle = " -> ".join(str(p) for p in (*chain, real))
        raise RulesetError(str(path), [f"extends forms a cycle: {cycle}"])
    data = _read(path)
    base_ref = data.get("extends")
    if base_ref is None:
        return data, dict.fromkeys(data, path)
    if not isinstance(base_ref, str):
        raise RulesetError(str(path), ["extends: must be the path of a ruleset file"])
    base_path = Path(os.path.normpath(path.parent / base_ref))
    base, origins = _resolved(base_path, (*chain, real))
    base.pop("extends", None)
    for section, value in data.items():
        if value is None:
            base.pop(section, None)
            origins.pop(section, None)
        else:
            base[section] = value
            origins[section] = path
    return base, origins


def _validate(data: dict[str, object], source: str) -> Ruleset:
    try:
        return Ruleset.model_validate(data)
    except ValidationError as exc:
        raise RulesetError(source, _describe(exc)) from exc


def _describe(exc: ValidationError) -> list[str]:
    problems = []
    for error in exc.errors(include_url=False):
        location = ".".join(str(part) for part in error["loc"]) or "(ruleset)"
        message = error["msg"].removeprefix("Value error, ")
        problems.append(f"{location}: {message}")
    return problems
