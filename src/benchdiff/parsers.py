"""Input parsers for native JSON, pytest-benchmark, hyperfine, CSV, and budgets."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Union

from benchdiff.models import BenchmarkMetric, BenchmarkRun, BudgetConfig, BudgetRule

SUPPORTED_FORMATS = ("auto", "native", "pytest-benchmark", "hyperfine", "csv")


def _load_json(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"Failed to read file '{path}': {exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in '{path}': {exc}") from exc


def _detect_json_format(data: Any) -> str:
    if not isinstance(data, Mapping):
        raise ValueError("Benchmark JSON root must be an object")
    if isinstance(data.get("benchmarks"), list):
        return "pytest-benchmark"
    if isinstance(data.get("results"), list):
        return "hyperfine"
    if "metrics" in data:
        return "native"
    if data and all(isinstance(v, Mapping) and "samples" in v for v in data.values()):
        return "native"
    raise ValueError(
        "Could not auto-detect JSON benchmark format; specify --format explicitly"
    )


def _parse_pytest_benchmark(data: Any, default_name: str) -> BenchmarkRun:
    if not isinstance(data, Mapping) or not isinstance(data.get("benchmarks"), list):
        raise ValueError("pytest-benchmark JSON must contain a 'benchmarks' list")
    metrics: Dict[str, BenchmarkMetric] = {}
    for entry in data["benchmarks"]:
        if not isinstance(entry, Mapping):
            raise ValueError("Each pytest-benchmark entry must be an object")
        name = entry.get("fullname") or entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("pytest-benchmark entry is missing 'fullname'/'name'")
        stats = entry.get("stats")
        if not isinstance(stats, Mapping):
            raise ValueError(f"pytest-benchmark entry '{name}' is missing 'stats'")
        raw_data = stats.get("data")
        metadata: Dict[str, Any] = {}
        if isinstance(raw_data, list) and raw_data:
            samples = tuple(float(x) * 1000.0 for x in raw_data)
        elif isinstance(stats.get("mean"), (int, float)) and not isinstance(stats.get("mean"), bool):
            samples = (float(stats["mean"]) * 1000.0,)
            metadata["single_point_summary"] = True
        else:
            raise ValueError(
                f"pytest-benchmark entry '{name}' has neither non-empty 'stats.data' nor 'stats.mean'"
            )
        if name in metrics:
            raise ValueError(f"Duplicate benchmark name '{name}' in pytest-benchmark file")
        metrics[name] = BenchmarkMetric(
            name=name,
            unit="ms",
            samples=samples,
            direction="lower_is_better",
            metadata=metadata,
        )
    if not metrics:
        raise ValueError("pytest-benchmark JSON contains no benchmarks")
    commit_info = data.get("commit_info")
    commit = commit_info.get("id") if isinstance(commit_info, Mapping) else None
    branch = commit_info.get("branch") if isinstance(commit_info, Mapping) else None
    datetime_val = data.get("datetime")
    return BenchmarkRun(
        name=default_name,
        metrics=metrics,
        commit=str(commit) if commit else None,
        branch=str(branch) if branch else None,
        timestamp=str(datetime_val) if datetime_val else None,
        metadata={"source_format": "pytest-benchmark"},
    )


def _parse_hyperfine(data: Any, default_name: str) -> BenchmarkRun:
    if not isinstance(data, Mapping) or not isinstance(data.get("results"), list):
        raise ValueError("hyperfine JSON must contain a 'results' list")
    metrics: Dict[str, BenchmarkMetric] = {}
    for idx, entry in enumerate(data["results"]):
        if not isinstance(entry, Mapping):
            raise ValueError("Each hyperfine result entry must be an object")
        name = entry.get("command") or entry.get("label") or f"command_{idx}"
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"hyperfine entry {idx} has an invalid command name")
        times = entry.get("times")
        if not isinstance(times, list) or not times:
            raise ValueError(f"hyperfine entry '{name}' must contain non-empty 'times'")
        samples = tuple(float(x) * 1000.0 for x in times)
        if name in metrics:
            raise ValueError(f"Duplicate command name '{name}' in hyperfine file")
        metadata: Dict[str, Any] = {}
        if "exit_codes" in entry:
            metadata["exit_codes"] = entry["exit_codes"]
        metrics[name] = BenchmarkMetric(
            name=name,
            unit="ms",
            samples=samples,
            direction="lower_is_better",
            metadata=metadata,
        )
    if not metrics:
        raise ValueError("hyperfine JSON contains no results")
    return BenchmarkRun(
        name=default_name,
        metrics=metrics,
        metadata={"source_format": "hyperfine"},
    )


def _parse_csv(path: Path, default_name: str) -> BenchmarkRun:
    try:
        raw_text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"Failed to read CSV file '{path}': {exc}") from exc
    lines = [line for line in raw_text.splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"CSV file '{path}' is empty")
    reader = csv.DictReader(lines)
    if not reader.fieldnames:
        raise ValueError(f"CSV file '{path}' is missing a header row")
    headers = {h.strip() for h in reader.fieldnames if h}
    if "metric" not in headers or "value" not in headers:
        raise ValueError("CSV header must include 'metric' and 'value' columns")

    grouped: Dict[str, List[float]] = {}
    units: Dict[str, str] = {}
    directions: Dict[str, str] = {}

    for row_idx, row in enumerate(reader, start=2):
        name = (row.get("metric") or "").strip()
        raw_val = (row.get("value") or "").strip()
        if not name or not raw_val:
            raise ValueError(f"CSV row {row_idx} is missing required 'metric' or 'value'")
        try:
            value = float(raw_val)
        except ValueError as exc:
            raise ValueError(
                f"CSV row {row_idx} has non-numeric value {raw_val!r} for metric '{name}'"
            ) from exc
        unit = (row.get("unit") or "ms").strip() or "ms"
        direction = (row.get("direction") or "lower_is_better").strip() or "lower_is_better"
        if name in units and units[name] != unit:
            raise ValueError(
                f"CSV row {row_idx} has conflicting unit '{unit}' for metric '{name}' "
                f"(expected '{units[name]}')"
            )
        if name in directions and directions[name] != direction:
            raise ValueError(
                f"CSV row {row_idx} has conflicting direction '{direction}' for metric '{name}' "
                f"(expected '{directions[name]}')"
            )
        units[name] = unit
        directions[name] = direction
        grouped.setdefault(name, []).append(value)

    if not grouped:
        raise ValueError(f"CSV file '{path}' contains no data rows")
    metrics = {
        name: BenchmarkMetric(
            name=name,
            unit=units[name],
            samples=tuple(vals),
            direction=directions[name],
        )
        for name, vals in grouped.items()
    }
    return BenchmarkRun(
        name=default_name,
        metrics=metrics,
        metadata={"source_format": "csv"},
    )


def load_run(path: Union[str, Path], fmt: str = "auto") -> BenchmarkRun:
    """Load a BenchmarkRun from disk in native JSON, pytest-benchmark, hyperfine, or CSV format."""
    file_path = Path(path)
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format {fmt!r}; expected one of {SUPPORTED_FORMATS}")
    if not file_path.is_file():
        raise ValueError(f"Benchmark file not found: '{file_path}'")

    chosen = fmt
    if chosen == "auto":
        if file_path.suffix.lower() == ".csv":
            chosen = "csv"
        else:
            data = _load_json(file_path)
            chosen = _detect_json_format(data)
            return _dispatch_json(data, chosen, file_path.stem)

    if chosen == "csv":
        return _parse_csv(file_path, file_path.stem)

    data = _load_json(file_path)
    return _dispatch_json(data, chosen, file_path.stem)


def _dispatch_json(data: Any, fmt: str, default_name: str) -> BenchmarkRun:
    if fmt == "native":
        return BenchmarkRun.from_dict(data, default_name=default_name)
    if fmt == "pytest-benchmark":
        return _parse_pytest_benchmark(data, default_name)
    if fmt == "hyperfine":
        return _parse_hyperfine(data, default_name)
    raise ValueError(f"Unsupported JSON benchmark format: {fmt!r}")


def load_budget(path: Union[str, Path]) -> BudgetConfig:
    """Load a JSON performance budget configuration."""
    file_path = Path(path)
    if not file_path.is_file():
        raise ValueError(f"Budget file not found: '{file_path}'")
    data = _load_json(file_path)
    if not isinstance(data, Mapping):
        raise ValueError("Budget JSON root must be an object")
    raw_rules = data.get("rules", [])
    rules: List[BudgetRule] = []
    if isinstance(raw_rules, list):
        for entry in raw_rules:
            if not isinstance(entry, Mapping):
                raise ValueError("Each budget rule must be a JSON object")
            if "metric" not in entry:
                raise ValueError("Each budget rule must define 'metric'")
            rules.append(
                BudgetRule(
                    metric=entry["metric"],
                    max_p95=entry.get("max_p95"),
                    max_mean=entry.get("max_mean"),
                    min_mean=entry.get("min_mean"),
                    max_regression_pct=entry.get("max_regression_pct"),
                )
            )
    elif isinstance(raw_rules, Mapping):
        for metric_name, spec in raw_rules.items():
            if not isinstance(spec, Mapping):
                raise ValueError(f"Budget rule for '{metric_name}' must be an object")
            rules.append(
                BudgetRule(
                    metric=str(metric_name),
                    max_p95=spec.get("max_p95"),
                    max_mean=spec.get("max_mean"),
                    min_mean=spec.get("min_mean"),
                    max_regression_pct=spec.get("max_regression_pct"),
                )
            )
    else:
        raise ValueError("Budget 'rules' must be a list or object")

    return BudgetConfig(
        rules=rules,
        default_max_regression_pct=data.get("default_max_regression_pct"),
    )
