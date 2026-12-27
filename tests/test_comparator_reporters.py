"""Unit tests for benchdiff.comparator and benchdiff.reporters."""

from __future__ import annotations

import json
import unittest

from benchdiff.comparator import (
    STATUS_ADDED,
    STATUS_IMPROVEMENT,
    STATUS_REGRESSION,
    STATUS_REMOVED,
    STATUS_UNCHANGED,
    compare_runs,
    evaluate_budget,
)
from benchdiff.models import (
    BenchmarkMetric,
    BenchmarkRun,
    BudgetConfig,
    BudgetRule,
    ComparisonPolicy,
)
from benchdiff.reporters import render_json, render_markdown, render_text


def _make_run(name: str, metrics: dict) -> BenchmarkRun:
    return BenchmarkRun(name=name, metrics=metrics)


class TestComparatorAndReporters(unittest.TestCase):
    def test_direction_aware_classification(self) -> None:
        base = _make_run(
            "base",
            {
                "latency_ms": BenchmarkMetric("latency_ms", "ms", (10.0, 10.1, 9.9, 10.0, 10.2)),
                "throughput_rps": BenchmarkMetric(
                    "throughput_rps",
                    "rps",
                    (1000.0, 1005.0, 995.0, 1002.0, 998.0),
                    direction="higher_is_better",
                ),
                "old_metric": BenchmarkMetric("old_metric", "ms", (5.0, 5.1)),
            },
        )
        cand = _make_run(
            "cand",
            {
                "latency_ms": BenchmarkMetric("latency_ms", "ms", (13.0, 13.1, 12.9, 13.2, 12.8)),
                "throughput_rps": BenchmarkMetric(
                    "throughput_rps",
                    "rps",
                    (1200.0, 1210.0, 1190.0, 1205.0, 1195.0),
                    direction="higher_is_better",
                ),
                "new_metric": BenchmarkMetric("new_metric", "ms", (2.0, 2.2)),
            },
        )
        report = compare_runs(base, cand, policy=ComparisonPolicy(threshold_pct=5.0, alpha=0.05))
        by_name = {c.name: c for c in report.comparisons}
        self.assertEqual(by_name["latency_ms"].status, STATUS_REGRESSION)
        self.assertEqual(by_name["throughput_rps"].status, STATUS_IMPROVEMENT)
        self.assertEqual(by_name["new_metric"].status, STATUS_ADDED)
        self.assertEqual(by_name["old_metric"].status, STATUS_REMOVED)

    def test_noise_and_alpha_filtering(self) -> None:
        # High variance causes large mean shift to fail statistical significance
        base = _make_run("base", {"m": BenchmarkMetric("m", "ms", (10.0, 30.0, 12.0, 28.0))})
        cand = _make_run("cand", {"m": BenchmarkMetric("m", "ms", (12.0, 34.0, 14.0, 32.0))})
        report = compare_runs(base, cand, policy=ComparisonPolicy(threshold_pct=5.0, alpha=0.05))
        self.assertEqual(report.comparisons[0].status, STATUS_UNCHANGED)
        self.assertIn("not significant", report.comparisons[0].reason)

    def test_budget_max_regression_override(self) -> None:
        base = _make_run("base", {"m": BenchmarkMetric("m", "ms", (10.0, 10.0, 10.0, 10.0))})
        cand = _make_run("cand", {"m": BenchmarkMetric("m", "ms", (10.8, 10.8, 10.8, 10.8))})
        budget = BudgetConfig(rules=[BudgetRule(metric="m", max_regression_pct=5.0)])
        report_default = compare_runs(base, cand, policy=ComparisonPolicy(threshold_pct=15.0))
        self.assertEqual(report_default.comparisons[0].status, STATUS_UNCHANGED)
        report_override = compare_runs(
            base, cand, policy=ComparisonPolicy(threshold_pct=15.0), budget=budget
        )
        self.assertEqual(report_override.comparisons[0].status, STATUS_REGRESSION)

    def test_unit_mismatch_raises(self) -> None:
        base = _make_run("base", {"m": BenchmarkMetric("m", "ms", (1.0, 2.0))})
        cand = _make_run("cand", {"m": BenchmarkMetric("m", "s", (1.0, 2.0))})
        with self.assertRaises(ValueError):
            compare_runs(base, cand)

    def test_evaluate_budget(self) -> None:
        run = _make_run(
            "cand",
            {
                "lat": BenchmarkMetric("lat", "ms", (10.0, 12.0, 15.0, 18.0)),
                "rps": BenchmarkMetric("rps", "rps", (90.0, 95.0, 100.0), direction="higher_is_better"),
            },
        )
        budget = BudgetConfig(
            rules=[
                BudgetRule(metric="lat", max_p95=16.0, max_mean=12.0),
                BudgetRule(metric="rps", min_mean=120.0),
            ]
        )
        violations = evaluate_budget(run, budget)
        self.assertEqual(len(violations), 3)

    def test_reporters(self) -> None:
        base = _make_run("base", {"m": BenchmarkMetric("m", "ms", (10.0, 10.1, 9.9, 10.0))})
        cand = _make_run("cand", {"m": BenchmarkMetric("m", "ms", (12.0, 12.1, 11.9, 12.0))})
        report = compare_runs(base, cand, policy=ComparisonPolicy(bootstrap_iters=200, seed=7))

        txt = render_text(report)
        self.assertIn("REGRESSION", txt)
        self.assertIn("Regressions=1", txt)

        md = render_markdown(report)
        self.assertIn("## Benchmark Comparison: `base` -> `cand`", md)
        self.assertIn("🔴 REGRESSION", md)
        self.assertIn("<details>", md)

        payload = json.loads(render_json(report))
        self.assertEqual(payload["summary"]["regressions"], 1)
        self.assertEqual(payload["comparisons"][0]["name"], "m")


if __name__ == "__main__":
    unittest.main()
