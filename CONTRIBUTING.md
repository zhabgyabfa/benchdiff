# Contributing to benchdiff

Thanks for contributing to `benchdiff`!

## Design Principles

1. **Zero runtime dependencies**: Core functionality relies strictly on Python's standard library so it can run anywhere in CI without heavy installs.
2. **Python 3.9+ compatibility**: Include `from __future__ import annotations` in all modules, and avoid syntax/APIs added after Python 3.9 (`match`/`case`, `zip(..., strict=True)`, runtime `X | Y` type unions).
3. **Deterministic & testable**: Statistical helpers that use randomness (such as bootstrap resampling) must accept an explicit `seed` parameter and default to reproducible output.

## Local Development

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

If `ruff` is installed in your environment:

```bash
ruff check src tests
```

## Adding a New Format Adapter

1. Add the format identifier to `SUPPORTED_FORMATS` in `src/benchdiff/parsers.py`.
2. Implement a `_parse_<format>(data)` helper returning a validated `BenchmarkRun`.
3. Add auto-detection rules in `_detect_format(...)` where unambiguous.
4. Add a minimal fixture under `examples/` (optional) and unit tests in `tests/test_parsers.py` covering valid payloads and malformed inputs.
5. Update the supported formats table in `README.md`.
