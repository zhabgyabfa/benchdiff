# benchdiff

A zero-dependency Python CLI and library for statistical benchmark regression detection, performance budget enforcement, and CI telemetry reporting.

## Why benchdiff?

Raw mean comparisons in CI routinely generate false positives from jitter, warm-up outliers, or bimodal tail latency. `benchdiff` compares benchmark runs using **Welch's t-test**, **Cohen's d effect size**, **deterministic bootstrap confidence intervals**, **IQR outlier counts**, and **direction-aware thresholds** (so higher throughput is recognized as an improvement while higher latency is flagged as a regression)—all using Python's standard library.

## Features

- **Multi-format ingestion** with auto-detection:
  - `native` JSON schema (single or multi-metric runs with optional commit/branch/timestamp metadata)
  - `pytest-benchmark` JSON output (seconds normalized to `ms`)
  - `hyperfine` JSON export (seconds normalized to `ms`)
  - `csv` tabular samples (`metric,value[,unit[,direction]]`)
- **Pure-stdlib statistical engine**:
  - Linear-interpolated percentiles (`p50`, `p90`, `p95`, `p99`), sample stdev, MAD, and `1.5 * IQR` outlier detection
  - Two-tailed Welch's t-test via Lentz continued-fraction regularized incomplete beta function
  - Pooled-stdev Cohen's d effect size
  - Deterministic seeded bootstrap confidence interval for percentage delta
- **Budget rules & regression gating**:
  - Enforce absolute bounds (`max_p95`, `max_mean`, `min_mean`) and per-metric `max_regression_pct` overrides
  - Non-zero exit codes for CI gating (`compare --fail-on-regression` and `check-budget`)
- **Multiple report renderers**:
  - Aligned plain-text tables for local terminals
  - GitHub-Flavored Markdown tables ready for PR comments
  - Structured JSON for downstream dashboards and bots

## Architecture

```text
src/benchdiff/
  models.py      # Validated dataclasses: runs, metrics, budgets, comparisons, reports
  stats.py       # Pure-stdlib summary stats, incomplete beta, Welch's t-test, Cohen's d, bootstrap CI
  parsers.py     # Auto-detecting loaders for native JSON, pytest-benchmark, hyperfine, CSV, and budgets
  comparator.py  # Direction-aware regression classifier and budget rule evaluator
  reporters.py   # Plain-text, GitHub-Flavored Markdown, and JSON renderers
  cli.py         # argparse CLI (compare, inspect, convert, check-budget)
```

## Quick Start

Requires Python 3.9+ with **no runtime dependencies**.

```bash
# Install in editable mode
pip install -e .

# Inspect summary statistics of a benchmark run
benchdiff inspect examples/baseline_native.json

# Compare baseline vs candidate runs as a Markdown PR report
benchdiff compare examples/baseline_native.json examples/candidate_native.json --format markdown

# Gate CI on regressions using a budget file
benchdiff compare examples/baseline_native.json examples/candidate_native.json \
  --budget examples/budget.json --fail-on-regression

# Check absolute performance budgets on a single run
benchdiff check-budget examples/candidate_native.json --budget examples/budget.json

# Convert hyperfine JSON output into native benchdiff JSON
benchdiff convert examples/hyperfine_sample.json -o output/hyperfine_native.json
```

You can also run without installing by setting `PYTHONPATH=src`:

```bash
PYTHONPATH=src python -m benchdiff inspect examples/baseline_native.json
```

## Example Markdown Output

```markdown
## Benchmark Comparison: `main-baseline` -> `pr-candidate`

| Status | Metric | Baseline (mean / p95) | Candidate (mean / p95) | Delta | p-value | 95% CI |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 🟢 IMPROVEMENT | `api_parse_json_ms` | 4.82 / 4.96 ms | 3.74 / 3.88 ms | -22.4% | <0.0001 | [-23.6%, -21.2%] |
| ⚪ UNCHANGED | `cache_lookup_us` | 18.42 / 19.04 us | 18.69 / 19.34 us | +1.5% | 0.0962 | [-0.1%, +3.0%] |
| 🔴 REGRESSION | `sql_plan_compile_ms` | 12.14 / 12.47 ms | 15.86 / 16.44 ms | +30.6% | <0.0001 | [+28.7%, +32.6%] |
| 🆕 ADDED | `stream_decode_ms` | — | 6.24 / 6.46 ms | — | n/a | — |
| ⚪ UNCHANGED | `worker_throughput_rps` | 1245.50 / 1262.70 rps | 1252.00 / 1271.25 rps | +0.5% | 0.1857 | [-0.2%, +1.2%] |
```

## Supported Input Formats

| Format | Flag | Notes |
| --- | --- | --- |
| Native JSON | `native` | Supports `metrics` as a list or dict, plus optional `commit`, `branch`, `timestamp`, and `metadata`. |
| pytest-benchmark | `pytest-benchmark` | Reads `benchmarks[].stats.data` (seconds converted to `ms`). |
| hyperfine | `hyperfine` | Reads `results[].times` (seconds converted to `ms`). |
| CSV | `csv` | Header row `metric,value` with optional `unit` (default `ms`) and `direction` (default `lower_is_better`). |

## Running Tests

```bash
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines and [ROADMAP.md](ROADMAP.md) for planned features.

## License

MIT — see [LICENSE](LICENSE).
