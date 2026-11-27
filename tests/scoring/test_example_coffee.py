"""BL-065: the second example ruleset, specialty_coffee_wholesale (a fictional industry): it
validates, its versions are locked, its generated prompt matches the snapshot, and it scores
fictional leads as its README says."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from openleadscore.cli import app
from openleadscore.core import FitResult
from openleadscore.enrich.fit.llm.prompt import load_prompt_files
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.llm.version import fit_version
from openleadscore.scoring import Ruleset, load_ruleset, ruleset_version, score_lead
from support import AS_OF, REPO, event, lead, ok, unknown

PATH = REPO / "rulesets" / "examples" / "specialty_coffee_wholesale" / "ruleset.yaml"
SNAPSHOT = REPO / "tests" / "fixtures" / "specialty_coffee_wholesale" / "expected_instructions.md"
RULESET_VERSION = "44d9269e9b1ba9a856328942b88a726cca0ef627b227d596b5a2bae7cf244e19"  # BL-069
FIT_VERSION_US = "1075f27c4544d09ebbf98e353dc19d7eecb74177251f11425e71ff5bfe6b58ba"  # generated_v2
BRANDS = ("Ember Hollow", "Lantern Peak", "Thistlemoor")


def coffee() -> Ruleset:
    return load_ruleset(PATH)


def test_the_ruleset_validates() -> None:
    result = CliRunner().invoke(app, ["ruleset", "validate", str(PATH)])
    assert result.exit_code == 0, result.output
    assert "profile specialty_coffee_wholesale" in result.stdout


def test_ruleset_version_and_fit_version_are_locked() -> None:
    ruleset = coffee()
    assert ruleset.llm is not None
    settings = LlmSettings(service_tier=ruleset.llm.service_tier)
    prompt = load_prompt_files(PATH.parent, ruleset)
    assert ruleset_version(ruleset) == RULESET_VERSION
    assert fit_version(ruleset, "US", prompt, settings.runs, settings.model) == FIT_VERSION_US


def test_the_prompt_is_generated_and_matches_the_snapshot() -> None:
    ruleset = coffee()
    assert ruleset.llm is not None and ruleset.llm.template is None
    files = load_prompt_files(PATH.parent, ruleset)
    assert files.instructions == SNAPSHOT.read_text(encoding="utf-8")
    assert files.guide == (PATH.parent / "guide.md").read_text(encoding="utf-8")


def test_only_invented_brands_are_named() -> None:
    ruleset = coffee()
    assert ruleset.fit_fields["brands_sold"].values == BRANDS
    text = " ".join(Path(PATH.parent, name).read_text(encoding="utf-8") for name in
                    ("ruleset.yaml", "guide.md", "README.md"))  # fmt: skip
    assert "fictional" in text.lower() or "invented" in text.lower()


def fit(
    business: str, brands: tuple[str, ...] = (), segment: str = "neutral"
) -> tuple[FitResult, ...]:
    return (ok("business_type", business), ok("brands_sold", brands), ok("segment", segment))


@pytest.mark.parametrize(
    ("given", "events", "label", "total", "fit_points", "engagement"),
    [
        # a premium specialty cafe already serving two specialty brands, asking for samples
        (fit("specialty_cafe", BRANDS[:2], "premium"), (("sample_request", 10),),
         "Hot", 90, 60, 30),
        # a grocery with one brand and budget prices: high enough for Warm, never Hot
        (fit("grocery", BRANDS[:1], "budget"),
         (("wholesale_inquiry", 3), ("price_list_download", 20)), "Warm", 50, 10, 40),
        # a restaurant that only opened an email; each type counts once
        (fit("restaurant"), (("email_open", 5), ("email_open", 6)), "Cold", 20, 15, 5),
        # an event outside the 60-day window does not count
        (fit("office_supplier"), (("sample_request", 61),), "Cold", 15, 15, 0),
        # another roaster is a competitor: an excluded lead is not scored (every part 0)
        (fit("roaster", BRANDS), (("sample_request", 1),), "Excluded", 0, 0, 0),
    ],
)  # fmt: skip
def test_fictional_leads_are_scored_as_the_readme_says(
    given: tuple[FitResult, ...],
    events: tuple[tuple[str, float], ...],
    label: str,
    total: int,
    fit_points: int,
    engagement: int,
) -> None:
    scored = score_lead(lead(*given, events=tuple(event(t, d) for t, d in events)), coffee(), AS_OF)
    assert (scored.label, scored.total, scored.fit, scored.engagement) == (
        label,
        total,
        fit_points,
        engagement,
    )


def test_an_unknown_business_type_needs_review() -> None:
    scored = score_lead(lead(unknown("business_type")), coffee(), AS_OF)
    assert scored.label == "Needs Review"


def test_a_roaster_is_excluded_as_a_competitor() -> None:
    scored = score_lead(lead(*fit("roaster")), coffee(), AS_OF)
    assert (scored.label, scored.exclusion_reason) == ("Excluded", "competitor")
