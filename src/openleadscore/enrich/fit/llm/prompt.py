"""The instructions sent to the model: the prompt template with the labeling guide inserted.

The template is the ruleset's own file (`llm.template`), or, without one, generated from the
ruleset (`generated.py`, ADR-0020). HTML comments in the template are notes for people and are
removed. The guide is inserted verbatim, so that the model and the people labeling evaluation data
read the same definitions.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from openleadscore.scoring.ruleset import Ruleset

GUIDE_PLACEHOLDER = "{{LABELING_GUIDE}}"
DEFAULT_GUIDE = "guide.md"
"""The guide of a generated prompt when the ruleset names none, if the file exists."""
_COMMENT = re.compile(r"<!--.*?-->", re.S)


def build_instructions(template: str, guide: str) -> str:
    """The template without comments, trimmed, with the guide in place of the placeholder."""
    return _COMMENT.sub("", template).strip().replace(GUIDE_PLACEHOLDER, guide)


class PromptError(ValueError):
    """The prompt files do not fit the ruleset: no `llm` section, or a guide heading of a
    generated prompt that names no field or answer key."""


@dataclass(frozen=True)
class PromptFiles:
    template: str
    guide: str

    @property
    def instructions(self) -> str:
        return build_instructions(self.template, self.guide)


def load_prompt_files(ruleset_dir: Path, ruleset: "Ruleset") -> PromptFiles:
    """The template and guide of the ruleset (which must have an `llm` section), files relative
    to the ruleset's directory. Without a template the prompt is generated; its guide is
    `llm.guide`, else `DEFAULT_GUIDE` when that file exists, else none."""
    from openleadscore.enrich.fit.llm.generated import generated_template, guide_problems

    config = ruleset.llm
    if config is None:
        raise PromptError("the ruleset has no llm section")
    if config.template is not None and config.guide is not None:
        return PromptFiles(
            template=(ruleset_dir / config.template).read_text(encoding="utf-8"),
            guide=(ruleset_dir / config.guide).read_text(encoding="utf-8"),
        )
    guide_file = ruleset_dir / (config.guide or DEFAULT_GUIDE)
    guide = guide_file.read_text(encoding="utf-8") if config.guide or guide_file.exists() else ""
    if problems := guide_problems(guide, ruleset, config.response):
        raise PromptError(f"{guide_file}: {'; '.join(problems)}")
    template = generated_template(ruleset, config.response, with_guide=bool(guide))
    return PromptFiles(template=template, guide=guide)
