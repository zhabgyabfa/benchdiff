"""Module execution entrypoint for `python -m benchdiff`."""

from __future__ import annotations

from benchdiff.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
