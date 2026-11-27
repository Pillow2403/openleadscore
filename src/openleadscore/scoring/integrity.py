"""Cross-reference checks of a ruleset that single-model validation cannot express."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from openleadscore.enrich.fit.fetch.link_words import LINK_KINDS

if TYPE_CHECKING:
    from openleadscore.scoring.ruleset import Condition, FitField, FitRule, Ruleset


def check_ruleset(ruleset: Ruleset) -> list[str]:
    """Return every problem found; an empty list means the ruleset is consistent."""
    problems: list[str] = []
    problems += _check_groups(ruleset)
    problems += _check_fit_rules(ruleset)
    problems += _check_labels(ruleset)
    problems += _check_verifiers(ruleset)
    problems += _check_regions(ruleset)
    problems += _check_page_scan(ruleset)
    problems += _check_llm(ruleset)
    problems += _check_fit_exclusions(ruleset)
    problems += _check_domain_exclusions(ruleset)
    problems += _check_company_exclusions(ruleset)
    if (ruleset.engagement is None) == (ruleset.readiness is None):
        problems.append("declare either engagement or readiness, not both and not neither")
    if len(set(ruleset.exclusions)) != len(ruleset.exclusions):
        problems.append("exclusions must be unique")
    return problems


def _check_groups(ruleset: Ruleset) -> list[str]:
    problems = []
    for name, members in ruleset.groups.items():
        if not members:
            problems.append(f"group {name!r} is empty")
        elif len(set(members)) != len(members):
            problems.append(f"group {name!r} has duplicate members")
    return problems


def _check_fit_rules(ruleset: Ruleset) -> list[str]:
    problems = []
    ids = [rule.id for rule in ruleset.fit_rules]
    problems += [f"fit rule id {rule_id!r} is used twice" for rule_id in _duplicates(ids)]
    for rule in ruleset.fit_rules:
        spec = ruleset.fit_fields.get(rule.field)
        if spec is None:
            problems.append(f"fit rule {rule.id}: unknown field {rule.field!r}")
            continue
        problems += [f"fit rule {rule.id}: {p}" for p in _rule_matches_field(rule, spec)]
        if rule.when is not None:
            if rule.when.total_gte is not None:
                problems.append(f"fit rule {rule.id}: 'total_gte' is only allowed in labels")
            problems += [f"fit rule {rule.id}: {p}" for p in _check_condition(rule.when, ruleset)]
    return problems


def _rule_matches_field(rule: FitRule, spec: FitField) -> list[str]:
    kind = spec.type.value
    if rule.enabled and not spec.enabled:
        return [f"rule is enabled but field {rule.field!r} is disabled"]
    if rule.points is not None:
        if kind != "enum":
            return [f"'points' needs an enum field, {rule.field!r} is {kind}"]
        unknown = sorted(set(rule.points) - set(spec.values or ()))
        return [f"'points' uses undeclared values {unknown}"] if unknown else []
    if rule.count_points is not None or rule.any_points is not None:
        style = "count_points" if rule.count_points is not None else "any_points"
        return [] if kind == "multi_enum" else [f"{style!r} needs a multi_enum field"]
    return [] if kind == "number" else ["'threshold_points' needs a number field"]


def _check_labels(ruleset: Ruleset) -> list[str]:
    problems = []
    labels = ruleset.labels
    if labels[-1].when != "always":
        problems.append("the last label must use 'when: always' so every lead gets a label")
    excluded_at = [i for i, rule in enumerate(labels) if rule.when == "excluded"]
    if ruleset.exclusions and not excluded_at:
        problems.append("exclusions are declared but no label uses 'when: excluded'")
    if excluded_at and excluded_at != [0]:
        problems.append("'when: excluded' must be used once, by the first label")
    for rule in labels:
        if not isinstance(rule.when, str):
            problems += [f"label {rule.label!r}: {p}" for p in _check_condition(rule.when, ruleset)]
    return problems


COMPANY_EXCLUSION_REASONS = {
    "internal_domains": "internal",
    "test_names": "test",
    "test_emails": "test",
    "existing_customer_statuses": "existing_customer",
}
"""The reason each `company_exclusions` list gives."""


def _check_company_exclusions(ruleset: Ruleset) -> list[str]:
    rules = ruleset.company_exclusions
    return [
        f"company_exclusions.{name}: reason {reason!r} is not one of the exclusions"
        for name, reason in COMPANY_EXCLUSION_REASONS.items()
        if getattr(rules, name) and reason not in ruleset.exclusions
    ]


def _check_domain_exclusions(ruleset: Ruleset) -> list[str]:
    problems = []
    seen: set[str] = set()
    for number, rule in enumerate(ruleset.domain_exclusions, 1):
        where = f"domain exclusion {number}"
        if rule.reason not in ruleset.exclusions:
            problems.append(f"{where}: reason {rule.reason!r} is not one of the exclusions")
        twice = sorted(seen.intersection(rule.domains))
        if twice:
            problems.append(f"{where}: domains listed by an earlier rule {twice}")
        seen.update(rule.domains)
    return problems


def _check_fit_exclusions(ruleset: Ruleset) -> list[str]:
    problems = []
    for number, rule in enumerate(ruleset.fit_exclusions, 1):
        where = f"fit exclusion {number}"
        if rule.reason not in ruleset.exclusions:
            problems.append(f"{where}: reason {rule.reason!r} is not one of the exclusions")
        if rule.when.total_gte is not None:
            problems.append(f"{where}: 'total_gte' is only allowed in labels")
        problems += [f"{where}: {p}" for p in _check_condition(rule.when, ruleset)]
    return problems


def _check_condition(condition: Condition, ruleset: Ruleset) -> list[str]:
    problems = []
    for key in ("field_in", "field_not_in"):
        mapping: dict[str, tuple[str, ...]] = getattr(condition, key) or {}
        for name, values in mapping.items():
            problems += _check_enum_values(key, name, values, ruleset)
    if condition.field_unknown is not None and condition.field_unknown not in ruleset.fit_fields:
        problems.append(f"field_unknown: unknown field {condition.field_unknown!r}")
    for name, group in (condition.field_in_group or {}).items():
        if group not in ruleset.groups:
            problems.append(f"field_in_group: unknown group {group!r}")
            continue
        problems += _check_enum_values("field_in_group", name, ruleset.groups[group], ruleset)
    return problems


def _check_enum_values(key: str, name: str, values: tuple[str, ...], ruleset: Ruleset) -> list[str]:
    spec = ruleset.fit_fields.get(name)
    if spec is None:
        return [f"{key}: unknown field {name!r}"]
    if spec.type.value != "enum":
        return [f"{key}: field {name!r} must be an enum"]
    unknown = sorted(set(values) - set(spec.values or ()))
    return [f"{key}: undeclared values {unknown} for field {name!r}"] if unknown else []


def _check_verifiers(ruleset: Ruleset) -> list[str]:
    problems = []
    for name, spec in ruleset.fit_fields.items():
        if spec.verifiers and spec.source is not None:
            problems.append(f"fit field {name!r}: verifiers apply only to fields the LLM answers")
        for call in spec.verifiers:
            params = call.parsed_params()
            where = f"fit field {name!r}: verifier {call.name!r}"
            problems += [f"{where}: {p}" for p in params.spec_problems(name, ruleset.fit_fields)]
            problems += [
                f"{where}: keywords_ref {ref!r} is not defined in 'keywords'"
                for ref in params.keyword_refs()
                if ref not in ruleset.keywords
            ]
    return problems


def _check_regions(ruleset: Ruleset) -> list[str]:
    problems = []
    if any(spec.verifiers for spec in ruleset.fit_fields.values()) and not ruleset.regions:
        problems.append("a ruleset with verifiers must declare at least one region")
    for name, region in ruleset.regions.items():
        if region.prices == "multi_currency" and ruleset.currencies is None:
            problems.append(f"region {name!r}: 'multi_currency' prices need a 'currencies' section")
    for name, entries in ruleset.keywords.items():
        if not entries:
            problems.append(f"keyword set {name!r} is empty")
    return problems + _check_countries(ruleset)


def _check_countries(ruleset: Ruleset) -> list[str]:
    problems = []
    owners: dict[str, list[str]] = {}
    for name, region in ruleset.regions.items():
        for country in {*region.countries, *region.country_names}:
            owners.setdefault(country, []).append(name)
    for country, regions in sorted(owners.items()):
        if len(regions) > 1:
            problems.append(f"country {country!r} belongs to several regions: {regions}")
    return problems


def _check_page_scan(ruleset: Ruleset) -> list[str]:
    scan = ruleset.page_scan
    problems = [
        f"page_scan.link_words: unknown page kind {kind!r} (known: {', '.join(LINK_KINDS)})"
        for kind in scan.link_words
        if kind not in LINK_KINDS
    ]
    if scan.mentions is not None and mention_patterns(ruleset) is None:
        problems.append(
            f"page_scan.mentions: field {scan.mentions.field!r} needs a quote_in_page verifier "
            "with name_patterns"
        )
    return problems


def mention_patterns(ruleset: Ruleset) -> dict[str, str] | None:
    """The name patterns of the `page_scan.mentions` field (from its quote_in_page verifier)."""
    scan = ruleset.page_scan.mentions
    spec = ruleset.fit_fields.get(scan.field) if scan else None
    for call in spec.verifiers if spec else ():
        patterns = call.params.get("name_patterns")
        if call.name == "quote_in_page" and isinstance(patterns, dict):
            return {name: str(pattern) for name, pattern in patterns.items()}
    return None


def _duplicates(items: list[str]) -> list[str]:
    return sorted(item for item, count in Counter(items).items() if count > 1)


def _check_llm(ruleset: Ruleset) -> list[str]:
    if ruleset.llm is None:
        return []
    answers = ruleset.llm.response.answers
    problems = [
        f"llm answer key {k!r} is used twice" for k in _duplicates([a.key for a in answers])
    ]
    objects = [a.object for a in answers if a.object]
    problems += [f"llm answer object {o!r} is used twice" for o in _duplicates(objects)]
    problems += [
        f"llm answer object {o!r} clashes with a built-in name"
        for o in objects
        if o in ("Evidence", ruleset.llm.response.name)
    ]
    answered = [a.field for a in answers if a.field]
    problems += [f"fit field {f!r} is answered twice in llm" for f in _duplicates(answered)]
    for answer in answers:
        problems += _answer_problems(
            ruleset, answer.key, answer.field, answer.object, answer.flag_key
        )
        problems += _default_problems(ruleset, answer.key, answer.field, answer.flag_key,
                                      answer.default)  # fmt: skip
    for name, spec in ruleset.fit_fields.items():
        if spec.enabled and spec.source is None and name not in answered:
            problems.append(f"fit field {name!r} has no answer key in llm.response")
    return problems


def _default_problems(
    ruleset: Ruleset, key: str, field: str | None, flag: str | None, default: str | None
) -> list[str]:
    """A default is one value of an enum field answered with a value (not a true/false flag)."""
    if default is None:
        return []
    where = f"llm answer {key!r}"
    spec = ruleset.fit_fields.get(field) if field else None
    if spec is None or spec.type.value != "enum" or flag:
        return [f"{where}: 'default' needs an enum field answered with a value"]
    if default not in (spec.values or ()):
        return [f"{where}: default {default!r} is not one of the values of {field!r}"]
    return []


def _answer_problems(
    ruleset: Ruleset, key: str, field: str | None, obj: str | None, flag: str | None
) -> list[str]:
    where = f"llm answer {key!r}"
    if field is None:
        return []
    spec = ruleset.fit_fields.get(field)
    if spec is None:
        return [f"{where}: fit field {field!r} does not exist"]
    if spec.source is not None or spec.type.value == "number":
        return [f"{where}: fit field {field!r} is not answered by the LLM"]
    if obj is None:
        return [f"{where}: an answer to a fit field needs an 'object'"]
    if flag and (spec.type.value != "enum" or len(spec.values or ()) != 2):
        return [f"{where}: 'flag_key' needs an enum field with exactly two values"]
    return []
