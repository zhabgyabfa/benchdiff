"""End-to-end CLI tests for benchdiff."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from benchdiff.cli import main

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


class TestCLI(unittest.TestCase):
    def _run_cli(self, argv: list) -> tuple:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_inspect_text_and_json(self) -> None:
        code, out, err = self._run_cli(["inspect", str(EXAMPLES_DIR / "baseline_native.json")])
        self.assertEqual(code, 0, err)
        self.assertIn("sql_plan_compile_ms", out)

        code, out, err = self._run_cli(
            ["inspect", str(EXAMPLES_DIR / "baseline_native.json"), "--json"]
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["name"], "main-baseline")
        self.assertEqual(len(data["metrics"]), 4)

    def test_compare_fail_on_regression_and_output_file(self) -> None:
        base = str(EXAMPLES_DIR / "baseline_native.json")
        cand = str(EXAMPLES_DIR / "candidate_native.json")
        budget = str(EXAMPLES_DIR / "budget.json")

        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "report.md"
            code, _, err = self._run_cli(
                [
                    "compare",
                    base,
                    cand,
                    "--format",
                    "markdown",
                    "--budget",
                    budget,
                    "--output",
                    str(out_path),
                    "--fail-on-regression",
                ]
            )
            self.assertEqual(code, 1, err)
            text = out_path.read_text(encoding="utf-8")
            self.assertIn("🔴 REGRESSION", text)
            self.assertIn("🟢 IMPROVEMENT", text)
            self.assertIn("🆕 ADDED", text)

        # Same file compared to itself passes --fail-on-regression
        code, out, err = self._run_cli(["compare", base, base, "--fail-on-regression"])
        self.assertEqual(code, 0, err)
        self.assertIn("Regressions=0", out)

    def test_convert_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "hyperfine_native.json"
            code, _, err = self._run_cli(
                ["convert", str(EXAMPLES_DIR / "hyperfine_sample.json"), "-o", str(dest)]
            )
            self.assertEqual(code, 0, err)
            self.assertTrue(dest.is_file())
            code, out, err = self._run_cli(["inspect", str(dest), "--json"])
            self.assertEqual(code, 0, err)
            data = json.loads(out)
            self.assertEqual(len(data["metrics"]), 2)

    def test_check_budget_pass_and_fail(self) -> None:
        budget = str(EXAMPLES_DIR / "budget.json")
        code, out, err = self._run_cli(
            ["check-budget", str(EXAMPLES_DIR / "baseline_native.json"), "--budget", budget]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("PASSED", out)

        code, out, err = self._run_cli(
            ["check-budget", str(EXAMPLES_DIR / "candidate_native.json"), "--budget", budget]
        )
        self.assertEqual(code, 1, err)
        self.assertIn("FAILED", out)
        self.assertIn("sql_plan_compile_ms", out)


if __name__ == "__main__":
    unittest.main()
