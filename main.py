#!/usr/bin/env python3
"""Backwards-compatible entry point.

The scanner now lives in the ``fundingarb`` package under ``src/``. This shim
lets ``python main.py`` keep working; the installed ``fundingarb`` console
script (see pyproject.toml) is the preferred entry point.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from fundingarb.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
