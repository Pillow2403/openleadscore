from pathlib import Path

from openleadscore.enrich.fit.llm.prompt import (
    GUIDE_PLACEHOLDER,
    PromptFiles,
    build_instructions,
    load_prompt_files,
)
from support import WIG_PATH, wig


def test_comments_are_removed_and_the_guide_inserted() -> None:
    template = f"<!-- note\n for people -->\n\nRules.\n\n{GUIDE_PLACEHOLDER}\n<!-- end -->\n"
    assert build_instructions(template, "GUIDE TEXT") == "Rules.\n\nGUIDE TEXT"


def test_files_are_read_next_to_the_ruleset(tmp_path: Path) -> None:
    (tmp_path / "t.md").write_text(f"A {GUIDE_PLACEHOLDER}", encoding="utf-8")
    (tmp_path / "g.md").write_text("é", encoding="utf-8")
    ruleset = wig()
    assert ruleset.llm is not None
    llm = ruleset.llm.model_copy(update={"template": "t.md", "guide": "g.md"})
    files = load_prompt_files(tmp_path, ruleset.model_copy(update={"llm": llm}))
    assert files == PromptFiles("A {{LABELING_GUIDE}}", "é")
    assert files.instructions == "A é"


def test_example_prompt_is_generated_with_the_guide_verbatim() -> None:
    files = load_prompt_files(WIG_PATH.parent, wig())
    assert files.guide == (WIG_PATH.parent / "guide.md").read_text(encoding="utf-8")
    assert files.guide in files.instructions
    assert GUIDE_PLACEHOLDER not in files.instructions
    assert "<!--" not in files.instructions
    assert files.instructions.startswith("You research one business")
    assert "answer `neutral` (not `unknown`)" in files.instructions  # market_positioning default
    snapshot = (
        WIG_PATH.parents[3] / "tests" / "fixtures" / "wig_wholesale" / "expected_instructions.md"
    )
    assert files.instructions == snapshot.read_text(encoding="utf-8")  # the exact text sent (R-18)
