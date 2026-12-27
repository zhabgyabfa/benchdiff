# Roadmap

Planned milestones for `benchdiff`, organized into self-contained increments:

## v0.2 — Additional Benchmark Adapters
- [ ] Rust `Criterion` (`estimates.json` / `sample.json`) parser
- [ ] Go `testing.B` (`go test -bench -json` / benchmark text output) parser
- [ ] Java `JMH` JSON output parser
- [ ] Node.js `mitata` / `tinybench` JSON parser

## v0.3 — Stronger Statistical Rigor
- [ ] Benjamini-Hochberg false discovery rate (FDR) correction across multi-metric suites
- [ ] Non-parametric Mann-Whitney U test option for skewed latency distributions
- [ ] Bimodality detection and warm-up drift warning flags
- [ ] Median/bootstrap ratio mode with configurable confidence levels

## v0.4 — Historical Trend Storage & HTML Reports
- [ ] Local SQLite trend store (`benchdiff record` and `benchdiff history`)
- [ ] Self-contained static HTML report with inline SVG sparklines and sample histograms
- [ ] Rolling baseline comparison against the last N green commits on `main`

## v0.5 — CI & GitHub Actions Integration
- [ ] Reusable GitHub Action workflow for automated PR comment upsert
- [ ] Memory, RSS, and heap allocation profile diffing adapters
- [ ] Differential flame-summary / slowdown attribution hooks
- [ ] JSON Schema file for `native` run payloads and `budget.json` configs
