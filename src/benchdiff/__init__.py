"""benchdiff: zero-dependency statistical benchmark regression analyzer."""

from __future__ import annotations

from benchdiff.comparator import compare_runs, evaluate_budget
from benchdiff.models import (
    BenchmarkMetric,
    BenchmarkRun,
    BudgetConfig,
    BudgetRule,
    BudgetViolation,
    ComparisonPolicy,
    ComparisonReport,
    MetricComparison,
    MetricSummary,
)
from benchdiff.parsers import load_budget, load_run
from benchdiff.reporters import render_json, render_markdown, render_text

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "BenchmarkMetric",
    "BenchmarkRun",
    "BudgetConfig",
    "BudgetRule",
    "BudgetViolation",
    "ComparisonPolicy",
    "ComparisonReport",
    "MetricComparison",
    "MetricSummary",
    "compare_runs",
    "evaluate_budget",
    "load_budget",
    "load_run",
    "render_json",
    "render_markdown",
    "render_text",
]
