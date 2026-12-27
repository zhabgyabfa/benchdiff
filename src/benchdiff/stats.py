"""Pure-stdlib statistical engine for benchmark summaries and hypothesis testing."""

from __future__ import annotations

import math
import random
from typing import Optional, Sequence, Tuple

from benchdiff.models import MetricSummary


def percentile(sorted_vals: Sequence[float], q: float) -> float:
    """Return the linear-interpolated q-th percentile (0 <= q <= 100) of sorted values."""
    if not sorted_vals:
        raise ValueError("Cannot compute percentile of an empty sequence")
    if not (0.0 <= q <= 100.0):
        raise ValueError(f"Percentile q must be in [0, 100], got {q}")
    n = len(sorted_vals)
    if n == 1:
        return float(sorted_vals[0])
    pos = (n - 1) * (q / 100.0)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo]))


def _mean(vals: Sequence[float]) -> float:
    return sum(vals) / len(vals)


def _sample_variance(vals: Sequence[float], mean_val: float) -> float:
    n = len(vals)
    if n < 2:
        return 0.0
    return sum((x - mean_val) ** 2 for x in vals) / (n - 1)


def summarize(samples: Sequence[float]) -> MetricSummary:
    """Compute descriptive statistics, percentiles, MAD, and IQR outlier count."""
    if not samples:
        raise ValueError("Cannot summarize an empty sample sequence")
    sorted_vals = sorted(float(x) for x in samples)
    n = len(sorted_vals)
    mean_val = _mean(sorted_vals)
    median_val = percentile(sorted_vals, 50.0)
    stdev_val = math.sqrt(_sample_variance(sorted_vals, mean_val)) if n >= 2 else 0.0
    abs_devs = sorted(abs(x - median_val) for x in sorted_vals)
    mad_val = percentile(abs_devs, 50.0)
    p90 = percentile(sorted_vals, 90.0)
    p95 = percentile(sorted_vals, 95.0)
    p99 = percentile(sorted_vals, 99.0)

    q1 = percentile(sorted_vals, 25.0)
    q3 = percentile(sorted_vals, 75.0)
    iqr = q3 - q1
    if iqr > 0.0:
        lo_fence = q1 - 1.5 * iqr
        hi_fence = q3 + 1.5 * iqr
        outlier_count = sum(1 for x in sorted_vals if x < lo_fence or x > hi_fence)
    else:
        outlier_count = sum(1 for x in sorted_vals if x != median_val) if n >= 4 else 0

    return MetricSummary(
        count=n,
        mean=mean_val,
        median=median_val,
        stdev=stdev_val,
        mad=mad_val,
        minimum=sorted_vals[0],
        maximum=sorted_vals[-1],
        p50=median_val,
        p90=p90,
        p95=p95,
        p99=p99,
        outlier_count=outlier_count,
    )


def _betacf(a: float, b: float, x: float) -> float:
    """Evaluate continued fraction for incomplete beta function using modified Lentz's method."""
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        # Even step
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        # Odd step
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    """Compute the regularized incomplete beta function I_x(a, b)."""
    if a <= 0.0 or b <= 0.0:
        raise ValueError("Parameters a and b must be positive")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def student_t_two_tailed_p(t_stat: float, df: float) -> float:
    """Compute the two-tailed p-value for a Student's t statistic with df degrees of freedom."""
    if df <= 0.0:
        raise ValueError("Degrees of freedom df must be positive")
    if math.isinf(t_stat):
        return 0.0
    if t_stat == 0.0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    p = regularized_incomplete_beta(df / 2.0, 0.5, x)
    return max(0.0, min(1.0, p))


def welch_t_test(
    a: Sequence[float],
    b: Sequence[float],
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Run two-tailed Welch's unequal-variances t-test returning (t_stat, df, p_value).

    Returns (None, None, None) when either sample has fewer than 2 observations.
    """
    na = len(a)
    nb = len(b)
    if na < 2 or nb < 2:
        return (None, None, None)
    mean_a = _mean(a)
    mean_b = _mean(b)
    var_a = _sample_variance(a, mean_a)
    var_b = _sample_variance(b, mean_b)
    se_a = var_a / na
    se_b = var_b / nb
    se_sum = se_a + se_b
    df_fallback = float(na + nb - 2)
    if se_sum == 0.0:
        if mean_a == mean_b:
            return (0.0, df_fallback, 1.0)
        sign = 1.0 if (mean_b - mean_a) > 0.0 else -1.0
        return (math.copysign(math.inf, sign), df_fallback, 0.0)
    t_stat = (mean_b - mean_a) / math.sqrt(se_sum)
    denom = (se_a * se_a) / (na - 1) + (se_b * se_b) / (nb - 1)
    df = (se_sum * se_sum) / denom if denom > 0.0 else df_fallback
    p_value = student_t_two_tailed_p(t_stat, df)
    return (t_stat, df, p_value)


def cohens_d(a: Sequence[float], b: Sequence[float]) -> Optional[float]:
    """Compute pooled-stdev Cohen's d for (mean(b) - mean(a))."""
    na = len(a)
    nb = len(b)
    if na < 2 or nb < 2:
        return None
    mean_a = _mean(a)
    mean_b = _mean(b)
    var_a = _sample_variance(a, mean_a)
    var_b = _sample_variance(b, mean_b)
    pooled_var = ((na - 1) * var_a + (nb - 1) * var_b) / (na + nb - 2)
    if pooled_var == 0.0:
        if mean_a == mean_b:
            return 0.0
        return math.inf if mean_b > mean_a else -math.inf
    return (mean_b - mean_a) / math.sqrt(pooled_var)


def bootstrap_pct_diff_ci(
    baseline: Sequence[float],
    candidate: Sequence[float],
    iterations: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
    use_median: bool = False,
) -> Tuple[Optional[float], Optional[float]]:
    """Compute deterministic bootstrap CI for ((cand - base) / base) * 100."""
    if iterations <= 0 or len(baseline) < 2 or len(candidate) < 2:
        return (None, None)
    if not (0.0 < confidence < 1.0):
        raise ValueError(f"confidence must be in (0, 1), got {confidence}")
    base_list = [float(x) for x in baseline]
    cand_list = [float(x) for x in candidate]
    est_fn = (lambda xs: percentile(sorted(xs), 50.0)) if use_median else _mean
    if est_fn(base_list) == 0.0:
        return (None, None)

    rng = random.Random(seed)
    nb = len(base_list)
    nc = len(cand_list)
    deltas = []
    for _ in range(iterations):
        b_sample = [base_list[rng.randrange(nb)] for _ in range(nb)]
        c_sample = [cand_list[rng.randrange(nc)] for _ in range(nc)]
        b_stat = est_fn(b_sample)
        if b_stat == 0.0:
            continue
        c_stat = est_fn(c_sample)
        deltas.append((c_stat - b_stat) / b_stat * 100.0)

    if not deltas:
        return (None, None)
    deltas.sort()
    alpha = (1.0 - confidence) / 2.0
    low = percentile(deltas, alpha * 100.0)
    high = percentile(deltas, (1.0 - alpha) * 100.0)
    return (low, high)
