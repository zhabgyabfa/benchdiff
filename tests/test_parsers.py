"""Unit tests for benchdiff.parsers."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from benchdiff.parsers import load_budget, load_run

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


class TestParsers(unittest.TestCase):
    def test_load_native_fixture(self) -> None:
        run = load_run(EXAMPLES_DIR / "baseline_native.json")
        self.assertEqual(run.name, "main-baseline")
        self.assertEqual(run.commit, "a1b2c3d")
        self.assertIn("sql_plan_compile_ms", run.metrics)
        self.assertEqual(run.metrics["worker_throughput_rps"].direction, "higher_is_better")

    def test_load_native_dict_shorthand(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "short.json"
            path.write_text(
                json.dumps(
                    {
                        "latency": {"samples": [1.0, 2.0, 3.0], "unit": "ms"},
                        "qps": {
                            "samples": [100, 110],
                            "unit": "rps",
                            "direction": "higher_is_better",
                        },
                    }
                ),
                encoding="utf-8",
            )
            run = load_run(path)
            self.assertEqual(set(run.metrics.keys()), {"latency", "qps"})
            self.assertEqual(run.metrics["qps"].direction, "higher_is_better")

    def test_load_hyperfine_fixture(self) -> None:
        run = load_run(EXAMPLES_DIR / "hyperfine_sample.json")
        self.assertEqual(run.metadata.get("source_format"), "hyperfine")
        self.assertIn("python -m app parse --small", run.metrics)
        metric = run.metrics["python -m app parse --small"]
        self.assertEqual(metric.unit, "ms")
        self.assertAlmostEqual(metric.samples[0], 40.0, places=5)

    def test_load_pytest_benchmark_fixture(self) -> None:
        run = load_run(EXAMPLES_DIR / "pytest_bench_sample.json")
        self.assertEqual(run.metadata.get("source_format"), "pytest-benchmark")
        self.assertEqual(run.commit, "11223344")
        key = "tests/test_bench.py::test_serialize_payload"
        self.assertIn(key, run.metrics)
        self.assertAlmostEqual(run.metrics[key].samples[0], 1.38, places=5)

    def test_load_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.csv"
            path.write_text(
                "metric,value,unit,direction\n"
                "parse_ms,10.5,ms,lower_is_better\n"
                "parse_ms,11.0,ms,lower_is_better\n"
                "throughput,500,rps,higher_is_better\n",
                encoding="utf-8",
            )
            run = load_run(path)
            self.assertEqual(run.metadata.get("source_format"), "csv")
            self.assertEqual(run.metrics["parse_ms"].samples, (10.5, 11.0))
            self.assertEqual(run.metrics["throughput"].direction, "higher_is_better")

    def test_load_csv_rejects_conflicting_unit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text(
                "metric,value,unit\n"
                "m1,1.0,ms\n"
                "m1,2.0,s\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_run(path)

    def test_load_invalid_json_and_missing_file(self) -> None:
        with self.assertRaises(ValueError):
            load_run(EXAMPLES_DIR / "does_not_exist.json")
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_run(bad)

    def test_load_budget_fixture(self) -> None:
        budget = load_budget(EXAMPLES_DIR / "budget.json")
        self.assertEqual(budget.default_max_regression_pct, 5.0)
        rule = budget.rule_for("sql_plan_compile_ms")
        assert rule is not None
        self.assertEqual(rule.max_p95, 14.0)


if __name__ == "__main__":
    unittest.main()
