#!/usr/bin/env python3
"""CLI entrypoint and compatibility shim for the modular `usage_analyzer` package."""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from usage_analyzer import *  # noqa: E402,F401,F403
from usage_analyzer import __all__ as _USAGE_ANALYZER_ALL  # noqa: E402
from usage_analyzer.formatters import main  # noqa: E402

__all__ = list(_USAGE_ANALYZER_ALL)

if __name__ == "__main__":
    raise SystemExit(main())
