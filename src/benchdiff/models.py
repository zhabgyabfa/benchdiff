"""Validated data models for benchmark runs, budgets, and comparison reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

VALID_DIRECTIONS = frozenset({"lower_is_better", "higher_is_better"})


def _to_finite_float(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a numeric value, got {type(value).__name__}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite, got {value!r}")
    return result


@dataclass(frozen=True)
class BenchmarkMetric:
    """Single named benchmark metric containing raw numeric samples."""

    name: str
    unit: str
    samples: Tuple[float, ...]
    direction: str = "lower_is_better"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Metric name must be a non-empty string")
        if not isinstance(self.unit, str) or not self.unit.strip():
            raise ValueError(f"Metric '{self.name}' unit must be a non-empty string")
        if self.direction not in VALID_DIRECTIONS:
            raise ValueError(
                f"Metric '{self.name}' direction must be one of {sorted(VALID_DIRECTIONS)}, "
                f"got {self.direction!r}"
            )
        if not self.samples:
            raise ValueError(f"Metric '{self.name}' must have at least one sample")
        cleaned = tuple(
            _to_finite_float(v, f"sample in metric '{self.name}'") for v in self.samples
        )
        object.__setattr__(self, "name", self.name.strip())
        object.__setattr__(self, "unit", self.unit.strip())
        object.__setattr__(self, "samples", cleaned)
        object.__setattr__(self, "metadata", dict(self.metadata))

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "name": self.name,
            "unit": self.unit,
            "direction": self.direction,
            "samples": list(self.samples),
        }
        if self.metadata:
            payload["metadata"] = dict(self.metadata)
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], name_override: Optional[str] = None) -> "BenchmarkMetric":
        if not isinstance(data, Mapping):
            raise ValueError("Metric entry must be a JSON object")
        name = name_override if name_override is not None else data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Metric entry is missing a valid 'name'")
        raw_samples = data.get("samples")
        if not isinstance(raw_samples, Sequence) or isinstance(raw_samples, (str, bytes)):
            raise ValueError(f"Metric '{name}' must define 'samples' as a list of numbers")
        unit = data.get("unit", "ms")
        direction = data.get("direction", "lower_is_better")
        metadata = data.get("metadata") or {}
        if not isinstance(metadata, Mapping):
            raise ValueError(f"Metric '{name}' metadata must be an object")
        return cls(
            name=name,
            unit=str(unit),
            samples=tuple(raw_samples),
            direction=str(direction),
            metadata=dict(metadata),
        )


@dataclass
class BenchmarkRun:
    """Collection of benchmark metrics captured from a single run."""

    name: str
    metrics: Dict[str, BenchmarkMetric]
    commit: Optional[str] = None
    branch: Optional[str] = None
    timestamp: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("BenchmarkRun name must be a non-empty string")
        self.name = self.name.strip()
        self.metrics = dict(self.metrics)
        self.metadata = dict(self.metadata)

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "name": self.name,
        }
        if self.commit is not None:
            payload["commit"] = self.commit
        if self.branch is not None:
            payload["branch"] = self.branch
        if self.timestamp is not None:
            payload["timestamp"] = self.timestamp
        if self.metadata:
            payload["metadata"] = dict(self.metadata)
        payload["metrics"] = [
            self.metrics[key].to_dict() for key in sorted(self.metrics.keys())
        ]
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], default_name: str = "run") -> "BenchmarkRun":
        if not isinstance(data, Mapping):
            raise ValueError("Native benchmark payload must be a JSON object")
        raw_metrics = data.get("metrics")
        metrics: Dict[str, BenchmarkMetric] = {}
        if isinstance(raw_metrics, list):
            for entry in raw_metrics:
                metric = BenchmarkMetric.from_dict(entry)
                if metric.name in metrics:
                    raise ValueError(f"Duplicate metric name '{metric.name}' in benchmark run")
                metrics[metric.name] = metric
        elif isinstance(raw_metrics, Mapping):
            for key, entry in raw_metrics.items():
                metric = BenchmarkMetric.from_dict(entry, name_override=str(key))
                metrics[metric.name] = metric
        elif raw_metrics is None and data and all(
            isinstance(v, Mapping) and "samples" in v for v in data.values()
        ):
            for key, entry in data.items():
                metric = BenchmarkMetric.from_dict(entry, name_override=str(key))
                metrics[metric.name] = metric
        else:
            raise ValueError("Native benchmark JSON must contain 'metrics' as a list or object")

        if not metrics:
            raise ValueError("Benchmark run contains no metrics")

        name = data.get("name") or default_name
        metadata = data.get("metadata") or {}
        if not isinstance(metadata, Mapping):
            raise ValueError("Run 'metadata' must be a JSON object")
        return cls(
            name=str(name),
            metrics=metrics,
            commit=str(data["commit"]) if data.get("commit") is not None else None,
            branch=str(data["branch"]) if data.get("branch") is not None else None,
            timestamp=str(data["timestamp"]) if data.get("timestamp") is not None else None,
            metadata=dict(metadata),
        )


@dataclass(frozen=True)
class BudgetRule:
    """Performance budget thresholds for a single metric."""

    metric: str
    max_p95: Optional[float] = None
    max_mean: Optional[float] = None
    min_mean: Optional[float] = None
    max_regression_pct: Optional[float] = None

    def __post_init__(self) -> None:
        if not isinstance(self.metric, str) or not self.metric.strip():
            raise ValueError("BudgetRule metric name must be a non-empty string")
        object.__setattr__(self, "metric", self.metric.strip())
        for attr in ("max_p95", "max_mean", "min_mean", "max_regression_pct"):
            val = getattr(self, attr)
            if val is not None:
                num = _to_finite_float(val, f"{attr} for budget rule '{self.metric}'")
                if attr == "max_regression_pct" and num < 0.0:
                    raise ValueError(
                        f"max_regression_pct for budget rule '{self.metric}' must be non-negative"
                    )
                object.__setattr__(self, attr, num)


@dataclass
class BudgetConfig:
    """Collection of per-metric performance budget rules."""

    rules: List[BudgetRule] = field(default_factory=list)
    default_max_regression_pct: Optional[float] = None

    def __post_init__(self) -> None:
        self.rules = list(self.rules)
        if self.default_max_regression_pct is not None:
            num = _to_finite_float(
                self.default_max_regression_pct, "default_max_regression_pct"
            )
            if num < 0.0:
                raise ValueError("default_max_regression_pct must be non-negative")
            self.default_max_regression_pct = num

    def rule_for(self, metric_name: str) -> Optional[BudgetRule]:
        for rule in self.rules:
            if rule.metric == metric_name:
                return rule
        return None


@dataclass(frozen=True)
class MetricSummary:
    """Descriptive summary statistics for a metric's samples."""

    count: int
    mean: float
    median: float
    stdev: float
    mad: float
    minimum: float
    maximum: float
    p50: float
    p90: float
    p95: float
    p99: float
    outlier_count: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ComparisonPolicy:
    """Configuration controlling regression detection sensitivity."""

    threshold_pct: float = 5.0
    alpha: float = 0.05
    min_abs_delta: float = 0.0
    bootstrap_iters: int = 1000
    seed: int = 42
    use_median: bool = False

    def __post_init__(self) -> None:
        if self.threshold_pct < 0.0:
            raise ValueError("threshold_pct must be non-negative")
        if not (0.0 < self.alpha <= 1.0):
            raise ValueError("alpha must be in (0, 1]")
        if self.min_abs_delta < 0.0:
            raise ValueError("min_abs_delta must be non-negative")
        if self.bootstrap_iters < 0:
            raise ValueError("bootstrap_iters must be non-negative")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MetricComparison:
    """Comparison outcome for one metric across baseline and candidate runs."""

    name: str
    unit: str
    direction: str
    status: str
    baseline: Optional[MetricSummary]
    candidate: Optional[MetricSummary]
    abs_delta: Optional[float]
    pct_delta: Optional[float]
    t_stat: Optional[float]
    df: Optional[float]
    p_value: Optional[float]
    cohens_d: Optional[float]
    ci_low_pct: Optional[float]
    ci_high_pct: Optional[float]
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "unit": self.unit,
            "direction": self.direction,
            "status": self.status,
            "baseline": self.baseline.to_dict() if self.baseline else None,
            "candidate": self.candidate.to_dict() if self.candidate else None,
            "abs_delta": self.abs_delta,
            "pct_delta": self.pct_delta,
            "t_stat": self.t_stat,
            "df": self.df,
            "p_value": self.p_value,
            "cohens_d": self.cohens_d,
            "ci_low_pct": self.ci_low_pct,
            "ci_high_pct": self.ci_high_pct,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ComparisonReport:
    """Aggregated comparison result across all metrics in two runs."""

    baseline_name: str
    candidate_name: str
    policy: ComparisonPolicy
    comparisons: List[MetricComparison]
    regressions: List[MetricComparison]
    improvements: List[MetricComparison]
    unchanged: List[MetricComparison]
    added: List[MetricComparison]
    removed: List[MetricComparison]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "baseline_name": self.baseline_name,
            "candidate_name": self.candidate_name,
            "policy": self.policy.to_dict(),
            "summary": {
                "total": len(self.comparisons),
                "regressions": len(self.regressions),
                "improvements": len(self.improvements),
                "unchanged": len(self.unchanged),
                "added": len(self.added),
                "removed": len(self.removed),
            },
            "comparisons": [c.to_dict() for c in self.comparisons],
        }


@dataclass(frozen=True)
class BudgetViolation:
    """Single absolute budget violation discovered in a benchmark run."""

    metric: str
    rule_desc: str
    actual: float
    limit: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
