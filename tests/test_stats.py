"""Unit tests for benchdiff.stats."""

from __future__ import annotations

import math
import unittest

from benchdiff.stats import (
    bootstrap_pct_diff_ci,
    cohens_d,
    percentile,
    regularized_incomplete_beta,
    student_t_two_tailed_p,
    summarize,
    welch_t_test,
)


class TestStats(unittest.TestCase):
    def test_percentile_interpolation(self) -> None:
        vals = [10.0, 20.0, 30.0, 40.0]
        self.assertAlmostEqual(percentile(vals, 0.0), 10.0)
        self.assertAlmostEqual(percentile(vals, 50.0), 25.0)
        self.assertAlmostEqual(percentile(vals, 25.0), 17.5)
        self.assertAlmostEqual(percentile(vals, 90.0), 37.0)
        self.assertAlmostEqual(percentile(vals, 100.0), 40.0)
        self.assertAlmostEqual(percentile([7.0], 95.0), 7.0)

    def test_percentile_validation(self) -> None:
        with self.assertRaises(ValueError):
            percentile([], 50.0)
        with self.assertRaises(ValueError):
            percentile([1.0, 2.0], 101.0)

    def test_summarize_with_outliers(self) -> None:
        samples = [10.0, 10.2, 9.8, 10.1, 9.9, 10.0, 10.3, 9.7, 25.0]
        summary = summarize(samples)
        self.assertEqual(summary.count, 9)
        self.assertEqual(summary.minimum, 9.7)
        self.assertEqual(summary.maximum, 25.0)
        self.assertAlmostEqual(summary.median, 10.0, places=5)
        self.assertEqual(summary.outlier_count, 1)
        self.assertGreater(summary.p95, summary.p50)
        self.assertGreater(summary.mad, 0.0)

    def test_summarize_single_sample(self) -> None:
        summary = summarize([42.0])
        self.assertEqual(summary.count, 1)
        self.assertEqual(summary.mean, 42.0)
        self.assertEqual(summary.stdev, 0.0)
        self.assertEqual(summary.mad, 0.0)
        self.assertEqual(summary.outlier_count, 0)

    def test_incomplete_beta_known_values(self) -> None:
        self.assertAlmostEqual(regularized_incomplete_beta(1.0, 1.0, 0.35), 0.35, places=6)
        self.assertAlmostEqual(regularized_incomplete_beta(2.0, 2.0, 0.5), 0.5, places=6)
        self.assertEqual(regularized_incomplete_beta(2.0, 3.0, 0.0), 0.0)
        self.assertEqual(regularized_incomplete_beta(2.0, 3.0, 1.0), 1.0)

    def test_student_t_two_tailed_p_known_values(self) -> None:
        # For df=10, two-tailed p for t=2.228139 is 0.05
        self.assertAlmostEqual(student_t_two_tailed_p(2.228139, 10.0), 0.05, places=5)
        # For df=1 (Cauchy), two-tailed p for t=1.0 is 0.5
        self.assertAlmostEqual(student_t_two_tailed_p(1.0, 1.0), 0.5, places=6)
        # For large df=1000, t=1.9623 is ~0.05
        self.assertAlmostEqual(student_t_two_tailed_p(1.9623, 1000.0), 0.05, places=3)
        self.assertEqual(student_t_two_tailed_p(0.0, 5.0), 1.0)
        self.assertEqual(student_t_two_tailed_p(math.inf, 5.0), 0.0)

    def test_welch_t_test_textbook(self) -> None:
        # Classic two-sample comparison with clear separation
        a = [10.0, 10.2, 9.9, 10.1, 10.0, 9.8]
        b = [12.0, 12.4, 11.9, 12.2, 12.1, 11.8]
        t_stat, df, p_val = welch_t_test(a, b)
        assert t_stat is not None and df is not None and p_val is not None
        self.assertGreater(t_stat, 15.0)
        self.assertGreater(df, 7.0)
        self.assertLess(p_val, 1e-6)

    def test_welch_t_test_edge_cases(self) -> None:
        self.assertEqual(welch_t_test([1.0], [2.0, 3.0]), (None, None, None))
        t_eq, _, p_eq = welch_t_test([5.0, 5.0, 5.0], [5.0, 5.0, 5.0])
        self.assertEqual(t_eq, 0.0)
        self.assertEqual(p_eq, 1.0)
        t_diff, _, p_diff = welch_t_test([5.0, 5.0, 5.0], [8.0, 8.0, 8.0])
        assert t_diff is not None
        self.assertTrue(math.isinf(t_diff) and t_diff > 0)
        self.assertEqual(p_diff, 0.0)

    def test_cohens_d(self) -> None:
        self.assertIsNone(cohens_d([1.0], [2.0, 3.0]))
        self.assertEqual(cohens_d([3.0, 3.0], [3.0, 3.0]), 0.0)
        self.assertEqual(cohens_d([3.0, 3.0], [5.0, 5.0]), math.inf)
        self.assertEqual(cohens_d([5.0, 5.0], [3.0, 3.0]), -math.inf)
        d = cohens_d([10.0, 11.0, 12.0], [13.0, 14.0, 15.0])
        assert d is not None
        self.assertAlmostEqual(d, 3.0, places=5)

    def test_bootstrap_pct_diff_ci_deterministic(self) -> None:
        base = [10.0, 10.2, 9.8, 10.1, 9.9, 10.0]
        cand = [12.0, 12.3, 11.8, 12.1, 12.2, 11.9]
        ci1 = bootstrap_pct_diff_ci(base, cand, iterations=500, seed=123)
        ci2 = bootstrap_pct_diff_ci(base, cand, iterations=500, seed=123)
        self.assertEqual(ci1, ci2)
        assert ci1[0] is not None and ci1[1] is not None
        self.assertGreater(ci1[0], 15.0)
        self.assertLess(ci1[1], 26.0)
        self.assertEqual(bootstrap_pct_diff_ci([0.0, 0.0], [1.0, 2.0]), (None, None))
        self.assertEqual(bootstrap_pct_diff_ci([1.0], [2.0, 3.0]), (None, None))


if __name__ == "__main__":
    unittest.main()
