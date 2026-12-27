"""Command-line interface for benchdiff."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Optional, Sequence

from benchdiff.comparator import compare_runs, evaluate_budget
from benchdiff.models import ComparisonPolicy
from benchdiff.parsers import SUPPORTED_FORMATS, load_budget, load_run
from benchdiff.reporters import (
    render_budget_text,
    render_inspect_json,
    render_inspect_text,
    render_json,
    render_markdown,
    render_text,
)


def _write_output(content: str, output_path: Optional[str]) -> None:
    if output_path:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content + "\n", encoding="utf-8")
    else:
        print(content)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="benchdiff",
        description="Statistical benchmark regression and telemetry analyzer.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_cmp = sub.add_parser("compare", help="Compare candidate benchmark run against baseline.")
    p_cmp.add_argument("baseline", help="Path to baseline benchmark file.")
    p_cmp.add_argument("candidate", help="Path to candidate benchmark file.")
    p_cmp.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
        help="Output report format (default: text).",
    )
    p_cmp.add_argument(
        "--baseline-format",
        choices=SUPPORTED_FORMATS,
        default="auto",
        help="Input format for baseline file.",
    )
    p_cmp.add_argument(
        "--candidate-format",
        choices=SUPPORTED_FORMATS,
        default="auto",
        help="Input format for candidate file.",
    )
    p_cmp.add_argument(
        "--threshold",
        type=float,
        default=5.0,
        help="Minimum percent change to flag regression/improvement (default: 5.0).",
    )
    p_cmp.add_argument(
        "--alpha",
        type=float,
        default=0.05,
        help="Welch's t-test significance level (default: 0.05).",
    )
    p_cmp.add_argument(
        "--min-abs-delta",
        type=float,
        default=0.0,
        help="Minimum absolute difference required to flag change (default: 0.0).",
    )
    p_cmp.add_argument(
        "--bootstrap-iters",
        type=int,
        default=1000,
        help="Bootstrap iterations for 95%% CI (default: 1000).",
    )
    p_cmp.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for bootstrap resampling (default: 42).",
    )
    p_cmp.add_argument(
        "--use-median",
        action="store_true",
        help="Compare medians instead of means for percent delta.",
    )
    p_cmp.add_argument("--budget", help="Optional path to JSON budget rules file.")
    p_cmp.add_argument("-o", "--output", help="Write rendered report to a file.")
    p_cmp.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Exit with code 1 if any regression is detected.",
    )

    p_ins = sub.add_parser("inspect", help="Summarize metrics inside a single benchmark run.")
    p_ins.add_argument("run_file", help="Path to benchmark file.")
    p_ins.add_argument(
        "--format",
        choices=SUPPORTED_FORMATS,
        default="auto",
        help="Input benchmark format (default: auto).",
    )
    p_ins.add_argument("--json", action="store_true", help="Emit JSON summary output.")

    p_conv = sub.add_parser("convert", help="Convert a benchmark file into native benchdiff JSON.")
    p_conv.add_argument("input_file", help="Path to input benchmark file.")
    p_conv.add_argument(
        "--from",
        dest="source_format",
        choices=SUPPORTED_FORMATS,
        default="auto",
        help="Input benchmark format (default: auto).",
    )
    p_conv.add_argument("-o", "--output", required=True, help="Output native JSON path.")

    p_bud = sub.add_parser("check-budget", help="Check absolute performance budgets on a run.")
    p_bud.add_argument("run_file", help="Path to benchmark file.")
    p_bud.add_argument("--budget", required=True, help="Path to JSON budget rules file.")
    p_bud.add_argument(
        "--format",
        choices=SUPPORTED_FORMATS,
        default="auto",
        help="Input benchmark format (default: auto).",
    )
    p_bud.add_argument("--json", action="store_true", help="Emit JSON violation report.")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "inspect":
            run = load_run(args.run_file, fmt=args.format)
            out = render_inspect_json(run) if args.json else render_inspect_text(run)
            print(out)
            return 0

        if args.command == "convert":
            run = load_run(args.input_file, fmt=args.source_format)
            _write_output(json.dumps(run.to_dict(), indent=2), args.output)
            return 0

        if args.command == "check-budget":
            run = load_run(args.run_file, fmt=args.format)
            budget = load_budget(args.budget)
            violations = evaluate_budget(run, budget)
            if args.json:
                print(
                    json.dumps(
                        {
                            "run": run.name,
                            "passed": not violations,
                            "violations": [v.to_dict() for v in violations],
                        },
                        indent=2,
                    )
                )
            else:
                print(render_budget_text(run, violations))
            return 1 if violations else 0

        if args.command == "compare":
            baseline = load_run(args.baseline, fmt=args.baseline_format)
            candidate = load_run(args.candidate, fmt=args.candidate_format)
            budget = load_budget(args.budget) if args.budget else None
            policy = ComparisonPolicy(
                threshold_pct=args.threshold,
                alpha=args.alpha,
                min_abs_delta=args.min_abs_delta,
                bootstrap_iters=args.bootstrap_iters,
                seed=args.seed,
                use_median=args.use_median,
            )
            report = compare_runs(baseline, candidate, policy=policy, budget=budget)
            if args.format == "markdown":
                rendered = render_markdown(report)
            elif args.format == "json":
                rendered = render_json(report)
            else:
                rendered = render_text(report)
            _write_output(rendered, args.output)
            if args.fail_on_regression and report.regressions:
                return 1
            return 0
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    return 2
