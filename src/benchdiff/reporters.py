"""Plain-text, GitHub-Flavored Markdown, and JSON report renderers."""

from __future__ import annotations

import json
from typing import List, Optional, Sequence

from benchdiff.comparator import (
    STATUS_ADDED,
    STATUS_IMPROVEMENT,
    STATUS_REGRESSION,
    STATUS_REMOVED,
)
from benchdiff.models import BenchmarkRun, BudgetViolation, ComparisonReport, MetricComparison
from benchdiff.stats import summarize

_MD_BADGE = {
    STATUS_REGRESSION: "🔴 REGRESSION",
    STATUS_IMPROVEMENT: "🟢 IMPROVEMENT",
    STATUS_ADDED: "🆕 ADDED",
    STATUS_REMOVED: "⚠️ REMOVED",
}


def _fmt_num(value: Optional[float], digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def _fmt_pct(value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{value:+.1f}%"


def _fmt_p(value: Optional[float]) -> str:
    if value is None:
        return "n/a"
    if value < 0.0001:
        return "<0.0001"
    return f"{value:.4f}"


def _fmt_ci(comp: MetricComparison) -> str:
    if comp.ci_low_pct is None or comp.ci_high_pct is None:
        return "—"
    return f"[{comp.ci_low_pct:+.1f}%, {comp.ci_high_pct:+.1f}%]"


def _fmt_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))
    sep = "-+-".join("-" * w for w in widths)
    lines = [" | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)), sep]
    for row in rows:
        lines.append(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
    return "\n".join(lines)


def render_text(report: ComparisonReport) -> str:
    """Render a ComparisonReport as an aligned plain-text table."""
    lines = [
        f"Benchmark Comparison: {report.baseline_name} -> {report.candidate_name}",
        (
            f"Policy: threshold={report.policy.threshold_pct:.1f}% "
            f"alpha={report.policy.alpha} "
            f"stat={'median' if report.policy.use_median else 'mean'}"
        ),
        "",
    ]
    rows: List[List[str]] = []
    for comp in report.comparisons:
        base_str = (
            f"{comp.baseline.mean:.2f} / {comp.baseline.p95:.2f} {comp.unit}"
            if comp.baseline
            else "-"
        )
        cand_str = (
            f"{comp.candidate.mean:.2f} / {comp.candidate.p95:.2f} {comp.unit}"
            if comp.candidate
            else "-"
        )
        rows.append(
            [
                comp.status,
                comp.name,
                base_str,
                cand_str,
                _fmt_pct(comp.pct_delta),
                _fmt_p(comp.p_value),
                _fmt_ci(comp),
            ]
        )
    lines.append(
        _fmt_table(
            ["STATUS", "METRIC", "BASE (mean/p95)", "CAND (mean/p95)", "DELTA", "P-VALUE", "95% CI"],
            rows,
        )
    )
    lines.append("")
    lines.append(
        f"Summary: Regressions={len(report.regressions)} "
        f"Improvements={len(report.improvements)} "
        f"Unchanged={len(report.unchanged)} "
        f"Added={len(report.added)} "
        f"Removed={len(report.removed)}"
    )
    return "\n".join(lines)


def render_markdown(report: ComparisonReport) -> str:
    """Render a ComparisonReport as GitHub-Flavored Markdown suitable for PR comments."""
    lines = [
        f"## Benchmark Comparison: `{report.baseline_name}` -> `{report.candidate_name}`",
        "",
        "| Status | Metric | Baseline (mean / p95) | Candidate (mean / p95) | Delta | p-value | 95% CI |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for comp in report.comparisons:
        badge = _MD_BADGE.get(comp.status, "⚪ UNCHANGED")
        base_str = (
            f"{comp.baseline.mean:.2f} / {comp.baseline.p95:.2f} {comp.unit}"
            if comp.baseline
            else "—"
        )
        cand_str = (
            f"{comp.candidate.mean:.2f} / {comp.candidate.p95:.2f} {comp.unit}"
            if comp.candidate
            else "—"
        )
        lines.append(
            f"| {badge} | `{comp.name}` | {base_str} | {cand_str} | "
            f"{_fmt_pct(comp.pct_delta)} | {_fmt_p(comp.p_value)} | {_fmt_ci(comp)} |"
        )
    lines.append("")
    lines.append(
        f"**Summary:** {len(report.regressions)} regressions, "
        f"{len(report.improvements)} improvements, "
        f"{len(report.unchanged)} unchanged, "
        f"{len(report.added)} added, "
        f"{len(report.removed)} removed."
    )
    lines.append("")
    lines.append("<details>")
    lines.append("<summary>Classification notes</summary>")
    lines.append("")
    for comp in report.comparisons:
        d_str = _fmt_num(comp.cohens_d) if comp.cohens_d is not None else "n/a"
        lines.append(f"- `{comp.name}` ({comp.status}, d={d_str}): {comp.reason}")
    lines.append("")
    lines.append("</details>")
    return "\n".join(lines)


def render_json(report: ComparisonReport) -> str:
    """Render a ComparisonReport as indented JSON."""
    return json.dumps(report.to_dict(), indent=2)


def render_inspect_text(run: BenchmarkRun) -> str:
    """Render summary statistics for all metrics in a single BenchmarkRun."""
    header = [f"Run: {run.name}"]
    meta_bits = []
    if run.commit:
        meta_bits.append(f"commit={run.commit}")
    if run.branch:
        meta_bits.append(f"branch={run.branch}")
    if run.timestamp:
        meta_bits.append(f"timestamp={run.timestamp}")
    if meta_bits:
        header.append("Metadata: " + " ".join(meta_bits))
    header.append("")

    rows: List[List[str]] = []
    for name in sorted(run.metrics.keys()):
        metric = run.metrics[name]
        s = summarize(metric.samples)
        rows.append(
            [
                metric.name,
                metric.unit,
                str(s.count),
                f"{s.mean:.2f}",
                f"{s.stdev:.2f}",
                f"{s.p50:.2f}",
                f"{s.p95:.2f}",
                f"{s.p99:.2f}",
                str(s.outlier_count),
                metric.direction,
            ]
        )
    table = _fmt_table(
        ["METRIC", "UNIT", "N", "MEAN", "STDEV", "P50", "P95", "P99", "OUTLIERS", "DIRECTION"],
        rows,
    )
    return "\n".join(header + [table])


def render_inspect_json(run: BenchmarkRun) -> str:
    """Render summary statistics for a single BenchmarkRun as JSON."""
    payload = {
        "name": run.name,
        "commit": run.commit,
        "branch": run.branch,
        "timestamp": run.timestamp,
        "metadata": run.metadata,
        "metrics": [
            {
                "name": metric.name,
                "unit": metric.unit,
                "direction": metric.direction,
                "summary": summarize(metric.samples).to_dict(),
            }
            for metric in (run.metrics[k] for k in sorted(run.metrics.keys()))
        ],
    }
    return json.dumps(payload, indent=2)


def render_budget_text(run: BenchmarkRun, violations: List[BudgetViolation]) -> str:
    """Render budget evaluation results for a single BenchmarkRun."""
    if not violations:
        return f"Budget check PASSED for run '{run.name}' (0 violations)."
    lines = [f"Budget check FAILED for run '{run.name}' ({len(violations)} violation(s)):"]
    for v in violations:
        lines.append(f"  - {v.metric}: {v.rule_desc} (actual={v.actual:.4g})")
    return "\n".join(lines)
