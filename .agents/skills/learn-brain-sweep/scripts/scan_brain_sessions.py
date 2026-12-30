#!/usr/bin/env python3
"""CLI entrypoint and compatibility shim for the modular `brain_sweep` package."""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from brain_sweep import *  # noqa: E402,F401,F403
from brain_sweep import __all__ as _BRAIN_SWEEP_ALL  # noqa: E402
from brain_sweep.cli import main  # noqa: E402

__all__ = list(_BRAIN_SWEEP_ALL)

if __name__ == "__main__":
    raise SystemExit(main())
