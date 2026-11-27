"""The research summary printed on screen and the detailed CSV (it names domains, so it goes to
the gitignored `reports/raw/`)."""

from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from openleadscore.core.models import FitResult, FitStatus
from openleadscore.enrich.fit.research.convert import error_kind
from openleadscore.enrich.fit.research.run import (
    STALE_RUN_HOURS,
    DomainOutcome,
    RunSummary,
    Status,
)
from openleadscore.sinks.safe_text import SafeCsvWriter, research_external_columns
from openleadscore.store.records import LlmErrorKind

FETCHED = (Status.OK, Status.FAILED, Status.LLM_API_ERROR, Status.REUSED, Status.ESTIMATED)


def summary_text(summary: RunSummary, fields: Sequence[str], csv_path: Path | None) -> str:
    counts = Counter(o.status for o in summary.outcomes)
    asked = [o for o in summary.outcomes if o.runs]
    calls = [run for o in asked for run in o.runs]
    excluded = Counter(str(o.problem) for o in summary.outcomes if o.status is Status.EXCLUDED)
    problems = Counter(
        o.problem
        for o in summary.outcomes
        if o.problem and o.status not in (Status.EXCLUDED, Status.ERROR)
    )
    blocked = Counter(o.blocked_by for o in summary.outcomes if o.blocked_by)
    fetched = sum(counts[s] for s in FETCHED)
    near_empty = problems["near_empty"]
    call_errors = Counter(kind for run in calls if (kind := error_kind(run)))
    fresh_ok = [o for o in summary.outcomes if o.status is Status.OK]
    agreed = sum(1 for o in fresh_ok if o.unanimous)
    mode = "dry run (no LLM calls)" if summary.dry_run else "live"
    lines = [
        f"Research run {summary.run_id} ({mode}): {summary.status}",
        f"Domains: {summary.total}; done {len(summary.outcomes)}; not done {len(summary.pending)}",
    ]
    if summary.abandoned:
        lines.append(
            f"Earlier runs marked abandoned (still running after {STALE_RUN_HOURS} hours): "
            f"{summary.abandoned}"
        )
    if summary.check is not None:
        c = summary.check
        lines.append(
            f"Preflight: model in response {c.served_model}, tier {c.service_tier}, "
            f"rate limits {c.requests_per_min} requests/min, {c.tokens_per_min} tokens/min"
        )
    lines += [
        f"Cache: {counts[Status.CACHED]} used, {counts[Status.REUSED]} reused (website "
        f"unchanged, no LLM call), {counts[Status.SKIPPED_RECENT_FAILURE]} skipped (recent "
        "failure)",
        f"Excluded by domain (not fetched): {_counter(excluded)}",
        "No company website (platform or personal email domain, not fetched): "
        f"{counts[Status.NO_COMPANY_WEBSITE]}",
        f"Websites fetched: {fetched}; no region: {counts[Status.NO_REGION]}",
        f"Nearly empty websites: {near_empty} of {fetched}"
        + (f" ({near_empty / fetched:.0%})" if fetched else ""),
        f"Blocked websites: robots.txt {blocked['robots']}, HTTP status {blocked['http']}, "
        f"anti-bot page {blocked['anti_bot']}",
        f"New LLM research: {len(asked)} domains, {len(calls)} calls; ok {counts[Status.OK]}, "
        f"failed {sum(1 for o in asked if o.status is Status.FAILED)}, API errors (not cached) "
        f"{counts[Status.LLM_API_ERROR]}",
        f"Failures by problem: {_counter(problems)}",
        f"Unexpected errors (not cached, the domain stays to do): {counts[Status.ERROR]}",
        f"LLM call errors by kind: {_counter(call_errors)}",
    ]
    if summary.dry_run:
        lines.append(
            f"Estimated LLM cost for {counts[Status.ESTIMATED]} domains: expected "
            f"{summary.expected_usd:.4f} USD (with prompt cache), upper bound "
            f"{summary.estimate_usd:.4f} USD (no cache; what the budget reserves)"
        )
    else:
        lines.append(f"Spent: {summary.spent_usd:.4f} USD of {summary.budget_usd:.2f} USD budget")
    if fresh_ok:
        lines.append(
            f"All {_runs(asked)} calls agreed on every field: {agreed} of {len(fresh_ok)} "
            f"({agreed / len(fresh_ok):.0%})"
        )
    if summary.note:
        lines.append(f"Stopped: {summary.note}")
    if csv_path is not None:
        lines.append(f"Details ({len(fields)} fields per domain): {csv_path}")
    return "\n".join(lines)


def _counter(counter: Counter[str] | Counter[LlmErrorKind]) -> str:
    return ", ".join(f"{k} {n}" for k, n in counter.most_common()) or "none"


def _runs(asked: Sequence[DomainOutcome]) -> int:
    return max((len(o.runs) for o in asked), default=0)


def write_csv(path: Path, summary: RunSummary, fields: Sequence[str]) -> None:
    """One row per domain: status, problem, each field's value and votes, calls and cost."""
    path.parent.mkdir(parents=True, exist_ok=True)
    header = ["domain", "region", "status", "problem", "blocked_by"]
    header += [column for name in fields for column in (name, f"{name}_votes")]
    header += ["llm_calls", "cost_usd", "expected_usd", "estimate_usd", "unanimous", "fit_cache_id"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = SafeCsvWriter(handle, header, research_external_columns(fields))
        for o in summary.outcomes:
            by_field = {r.field: r for r in o.results}
            row: list[object] = [o.domain, o.region or "", o.status.value, o.problem or ""]
            row.append(o.blocked_by or "")
            for name in fields:
                result = by_field.get(name)
                row += _value(result), _votes(result)
            row += [len(o.runs), f"{o.cost_usd:.6f}", f"{o.expected_usd:.6f}"]
            row.append(f"{o.estimate_usd:.6f}")
            row += ["" if o.unanimous is None else o.unanimous, o.fit_cache_id or ""]
            writer.writerow(row)
        for domain in summary.pending:
            writer.writerow([domain, "", "not_done", "", "", *([""] * (2 * len(fields) + 6))])


def _value(result: FitResult | None) -> str:
    if result is None:
        return ""
    if result.status is not FitStatus.OK:
        return result.status.value
    value = result.value
    return "|".join(str(v) for v in value) if isinstance(value, tuple) else str(value)


def _votes(result: FitResult | None) -> str:
    if result is None or result.votes is None:
        return ""
    return f"{result.votes.agree}/{result.votes.runs}"
