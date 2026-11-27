from collections.abc import Callable
from typing import Any

import pytest

from openleadscore.enrich.fit.llm import version as version_module
from openleadscore.enrich.fit.llm.prompt import PromptFiles
from openleadscore.enrich.fit.llm.version import fit_version
from openleadscore.scoring import Ruleset
from support import wig_data

FILES = PromptFiles("template {{LABELING_GUIDE}}", "guide")


def version(
    data: dict[str, Any] | None = None,
    region: str = "US",
    files: PromptFiles = FILES,
    runs: int = 3,
    model: str = "gpt-6-luna",
) -> str:
    return fit_version(Ruleset.model_validate(data or wig_data()), region, files, runs, model)


BASE = version()


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["fit_fields"]["segment"].update(question="Which segment?"),
        lambda d: d["fit_fields"]["segment"]["verifiers"].pop(),
        lambda d: d["fit_fields"]["business_type"]["values"].append("spa"),
        lambda d: d["keywords"]["sale_words"][0].update(pattern=r"\bsale\b"),
        lambda d: d["page_scan"]["mentions"].update(snippet_chars=80),
        lambda d: d["currencies"]["per_eur"].update(USD=1.2),
        lambda d: d["regions"]["US"].update(languages=["en", "es"]),
        lambda d: d["llm"]["response"]["answers"][-1].update(description="Why?"),
        lambda d: d["llm"].update(service_tier="flex"),
        lambda d: d["llm"].pop("service_tier"),
    ],
)
def test_fit_inputs_change_the_version(change: Callable[[dict[str, Any]], None]) -> None:
    data = wig_data()
    change(data)
    assert version(data) != BASE


def test_prompt_region_runs_and_model_change_the_version() -> None:
    assert version(files=PromptFiles("other {{LABELING_GUIDE}}", "guide")) != BASE
    assert version(files=PromptFiles(FILES.template, "guide v2")) != BASE
    assert version(region="EU") != BASE
    assert version(runs=5) != BASE
    assert version(model="gpt-5-mini") != BASE


def test_verifier_code_versions_change_the_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(version_module, "code_versions", lambda: {"shared": 99})
    assert version() != BASE


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["fit_rules"][0]["points"].update(wig_specialist=30),
        lambda d: d["labels"].insert(2, d["labels"].pop(3)),
        lambda d: d["engagement"]["points"].update(email_open=1),
        lambda d: d["score"].update(max=90),
        lambda d: d.update(description="Another description."),
        lambda d: d["regions"]["EU"].update(languages=["en"]),
    ],
)
def test_scoring_and_other_regions_do_not_change_the_version(
    change: Callable[[dict[str, Any]], None],
) -> None:
    data = wig_data()
    change(data)
    assert version(data) == BASE
