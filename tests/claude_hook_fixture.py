"""Shared fixtures and subprocess hook runner for Claude Code config tests."""

from __future__ import annotations

import json
import os
import subprocess
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
CLAUDE_DIR = REPO_ROOT / "claude"


def safe_path_without(*excluded_bins: str) -> str:
    """Return PATH excluding `agy` and any additional binary names."""
    dirs: list[str] = []
    for entry in os.environ.get("PATH", "").split(":"):
        if not entry:
            continue
        if any(os.path.exists(os.path.join(entry, binary_name)) for binary_name in ("agy", *excluded_bins)):
            continue
        dirs.append(entry)
    return ":".join(dirs)


def build_filtered_bin_dir(target_dir: Path, exclude: tuple[str, ...] = ("jq", "agy")) -> str:
    """Populate `target_dir` with symlinks to host binaries except `exclude`."""
    seen: set[str] = set()
    for entry in os.environ.get("PATH", "").split(":"):
        if not entry or not os.path.isdir(entry):
            continue
        for item in os.scandir(entry):
            if item.name in exclude or item.name in seen:
                continue
            try:
                if item.is_file() and os.access(item.path, os.X_OK):
                    (target_dir / item.name).symlink_to(item.path)
                    seen.add(item.name)
            except OSError:
                continue
    return str(target_dir)


class ClaudeHookTestCase(unittest.TestCase):
    """Base test case providing a sanitized PATH and Claude hook runner."""

    def setUp(self) -> None:
        self.safe_path = safe_path_without()

    def run_hook(
        self,
        script_name: str,
        payload: dict[str, Any],
        path_override: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run a hook under `claude/hooks/` with JSON stdin and isolated env."""
        script = CLAUDE_DIR / "hooks" / script_name
        env = {
            "HOME": os.environ.get("HOME", "/tmp"),
            "PATH": path_override if path_override is not None else self.safe_path,
        }
        return subprocess.run(
            ["bash", str(script)],
            input=json.dumps(payload),
            env=env,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
