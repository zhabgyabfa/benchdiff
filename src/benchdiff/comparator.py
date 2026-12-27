"""Regression comparison engine and absolute budget evaluator."""

from __future__ import annotations

from typing import List, Optional

from benchdiff.models import (
    BenchmarkRun,
    BudgetConfig,
    BudgetViolation,
    ComparisonPolicy,
    ComparisonReport,
    MetricComparison,
)
from benchdiff.stats import bootstrap_pct_diff_ci, cohens_d, summarize, welch_t_test

STATUS_REGRESSION = "REGRESSION"
STATUS_IMPROVEMENT = "IMPROVEMENT"
STATUS_UNCHANGED = "UNCHANGED"
STATUS_ADDED = "ADDED"
STATUS_REMOVED = "REMOVED"


def _format_p(p_value: Optional[float]) -> str:
    if p_value is None:
        return "n/a"
    if p_value < 0.0001:
        return "<0.0001"
    return f"{p_value:.4f}"


def compare_runs(
    baseline: BenchmarkRun,
    candidate: BenchmarkRun,
    policy: Optional[ComparisonPolicy] = None,
    budget: Optional[BudgetConfig] = None,
) -> ComparisonReport:
    """Compare candidate metrics against baseline metrics using statistical filtering."""
    pol = policy if policy is not None else ComparisonPolicy()
    all_names = sorted(set(baseline.metrics.keys()) | set(candidate.metrics.keys()))

    comparisons: List[MetricComparison] = []
    regressions: List[MetricComparison] = []
    improvements: List[MetricComparison] = []
    unchanged: List[MetricComparison] = []
    added: List[MetricComparison] = []
    removed: List[MetricComparison] = []

    for name in all_names:
        base_metric = baseline.metrics.get(name)
        cand_metric = candidate.metrics.get(name)

        if base_metric is None and cand_metric is not None:
            comp = MetricComparison(
                name=name,
                unit=cand_metric.unit,
                direction=cand_metric.direction,
                status=STATUS_ADDED,
                baseline=None,
                candidate=summarize(cand_metric.samples),
                abs_delta=None,
                pct_delta=None,
                t_stat=None,
                df=None,
                p_value=None,
                cohens_d=None,
                ci_low_pct=None,
                ci_high_pct=None,
                reason="metric present only in candidate run",
            )
            comparisons.append(comp)
            added.append(comp)
            continue

        if cand_metric is None and base_metric is not None:
            comp = MetricComparison(
                name=name,
                unit=base_metric.unit,
                direction=base_metric.direction,
                status=STATUS_REMOVED,
                baseline=summarize(base_metric.samples),
                candidate=None,
                abs_delta=None,
                pct_delta=None,
                t_stat=None,
                df=None,
                p_value=None,
                cohens_d=None,
                ci_low_pct=None,
                ci_high_pct=None,
                reason="metric missing from candidate run",
            )
            comparisons.append(comp)
            removed.append(comp)
            continue

        assert base_metric is not None and cand_metric is not None
        if base_metric.unit != cand_metric.unit:
            raise ValueError(
                f"Unit mismatch for metric '{name}': baseline '{base_metric.unit}' "
                f"vs candidate '{cand_metric.unit}'"
            )

        base_summary = summarize(base_metric.samples)
        cand_summary = summarize(cand_metric.samples)
        base_val = base_summary.median if pol.use_median else base_summary.mean
        cand_val = cand_summary.median if pol.use_median else cand_summary.mean
        abs_delta = cand_val - base_val
        pct_delta: Optional[float] = (
            (abs_delta / base_val * 100.0) if base_val != 0.0 else None
        )

        t_stat, df, p_value = welch_t_test(base_metric.samples, cand_metric.samples)
        effect = cohens_d(base_metric.samples, cand_metric.samples)
        ci_low, ci_high = bootstrap_pct_diff_ci(
            base_metric.samples,
            cand_metric.samples,
            iterations=pol.bootstrap_iters,
            seed=pol.seed,
            use_median=pol.use_median,
        )

        rule = budget.rule_for(name) if budget is not None else None
        reg_threshold = pol.threshold_pct
        if rule is not None and rule.max_regression_pct is not None:
            reg_threshold = rule.max_regression_pct
        elif budget is not None and budget.default_max_regression_pct is not None:
            reg_threshold = budget.default_max_regression_pct

        direction = cand_metric.direction
        if direction == "lower_is_better":
            is_worse = abs_delta > 0.0
            is_better = abs_delta < 0.0
        else:
            is_worse = abs_delta < 0.0
            is_better = abs_delta > 0.0

        significant = p_value is None or p_value <= pol.alpha
        meets_abs = abs(abs_delta) >= pol.min_abs_delta

        if pct_delta is None:
            if abs_delta == 0.0:
                status = STATUS_UNCHANGED
                reason = "baseline and candidate central values are both 0"
            elif not meets_abs:
                status = STATUS_UNCHANGED
                reason = (
                    f"|abs delta|={abs(abs_delta):.4g} {cand_metric.unit} "
                    f"< min_abs_delta={pol.min_abs_delta:.4g}"
                )
            elif not significant:
                status = STATUS_UNCHANGED
                reason = f"not significant (p={_format_p(p_value)} > alpha={pol.alpha})"
            elif is_worse:
                status = STATUS_REGRESSION
                reason = f"worse from zero baseline (delta={abs_delta:+.4g} {cand_metric.unit}, p={_format_p(p_value)})"
            else:
                status = STATUS_IMPROVEMENT
                reason = f"better from zero baseline (delta={abs_delta:+.4g} {cand_metric.unit}, p={_format_p(p_value)})"
        else:
            abs_pct = abs(pct_delta)
            if is_worse and abs_pct >= reg_threshold and meets_abs and significant:
                status = STATUS_REGRESSION
                reason = (
                    f"{pct_delta:+.1f}% exceeds {reg_threshold:.1f}% regression threshold "
                    f"(p={_format_p(p_value)})"
                )
            elif is_better and abs_pct >= pol.threshold_pct and meets_abs and significant:
                status = STATUS_IMPROVEMENT
                reason = (
                    f"{pct_delta:+.1f}% meets {pol.threshold_pct:.1f}% improvement threshold "
                    f"(p={_format_p(p_value)})"
                )
            elif is_worse and abs_pct >= reg_threshold and not significant:
                status = STATUS_UNCHANGED
                reason = f"not significant (p={_format_p(p_value)} > alpha={pol.alpha})"
            elif is_better and abs_pct >= pol.threshold_pct and not significant:
                status = STATUS_UNCHANGED
                reason = f"not significant (p={_format_p(p_value)} > alpha={pol.alpha})"
            elif not meets_abs:
                status = STATUS_UNCHANGED
                reason = (
                    f"|abs delta|={abs(abs_delta):.4g} {cand_metric.unit} "
                    f"< min_abs_delta={pol.min_abs_delta:.4g}"
                )
            else:
                active_thresh = reg_threshold if is_worse else pol.threshold_pct
                status = STATUS_UNCHANGED
                reason = f"within noise floor (|delta|={abs_pct:.1f}% < {active_thresh:.1f}%)"

        comp = MetricComparison(
            name=name,
            unit=cand_metric.unit,
            direction=direction,
            status=status,
            baseline=base_summary,
            candidate=cand_summary,
            abs_delta=abs_delta,
            pct_delta=pct_delta,
            t_stat=t_stat,
            df=df,
            p_value=p_value,
            cohens_d=effect,
            ci_low_pct=ci_low,
            ci_high_pct=ci_high,
            reason=reason,
        )
        comparisons.append(comp)
        if status == STATUS_REGRESSION:
            regressions.append(comp)
        elif status == STATUS_IMPROVEMENT:
            improvements.append(comp)
        else:
            unchanged.append(comp)

    return ComparisonReport(
        baseline_name=baseline.name,
        candidate_name=candidate.name,
        policy=pol,
        comparisons=comparisons,
        regressions=regressions,
        improvements=improvements,
        unchanged=unchanged,
        added=added,
        removed=removed,
    )


def evaluate_budget(run: BenchmarkRun, budget: BudgetConfig) -> List[BudgetViolation]:
    """Evaluate absolute budget bounds (max_p95, max_mean, min_mean) on a single run."""
    violations: List[BudgetViolation] = []
    for rule in budget.rules:
        metric = run.metrics.get(rule.metric)
        if metric is None:
            continue
        summary = summarize(metric.samples)
        if rule.max_p95 is not None and summary.p95 > rule.max_p95:
            violations.append(
                BudgetViolation(
                    metric=rule.metric,
                    rule_desc=f"p95 <= {rule.max_p95:.4g} {metric.unit}",
                    actual=summary.p95,
                    limit=rule.max_p95,
                )
            )
        if rule.max_mean is not None and summary.mean > rule.max_mean:
            violations.append(
                BudgetViolation(
                    metric=rule.metric,
                    rule_desc=f"mean <= {rule.max_mean:.4g} {metric.unit}",
                    actual=summary.mean,
                    limit=rule.max_mean,
                )
            )
        if rule.min_mean is not None and summary.mean < rule.min_mean:
            violations.append(
                BudgetViolation(
                    metric=rule.metric,
                    rule_desc=f"mean >= {rule.min_mean:.4g} {metric.unit}",
                    actual=summary.mean,
                    limit=rule.min_mean,
                )
            )
    return violations
