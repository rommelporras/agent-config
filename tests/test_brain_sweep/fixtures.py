"""Shared fixtures and fake GitHub CLI helpers for `tests/test_brain_sweep/`."""

from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / ".agents" / "skills" / "learn-brain-sweep" / "scripts"
SCRIPT_PATH = SCRIPTS_DIR / "scan_brain_sessions.py"


def load_scanner_module() -> Any:
    """Load `scan_brain_sessions.py` shim while making `brain_sweep.*` importable."""
    scripts_dir_str = str(SCRIPTS_DIR)
    if scripts_dir_str not in sys.path:
        sys.path.insert(0, scripts_dir_str)
    spec = importlib.util.spec_from_file_location("scan_brain_sessions", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module from {SCRIPT_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_jsonl(
    path: Path,
    records: list[dict[str, Any]],
    trailing_raw: str = "",
    mtime: float | None = None,
) -> None:
    """Write JSONL records (plus optional raw trailing text) and optionally set mtime."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(record) for record in records]
    payload = ("\n".join(lines) + "\n") if lines else ""
    payload += trailing_raw
    path.write_text(payload, encoding="utf-8")
    if mtime is not None:
        os.utime(path, (mtime, mtime))


class BrainSweepTestCase(unittest.TestCase):
    """Base test case providing clock, tracked files, proposal builders, and fake `gh` CLI."""

    def setUp(self) -> None:
        self.scanner = load_scanner_module()
        self.now_utc = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.timezone.utc)
        self.tracked_files = {"shared/AGENTS.md", "README.md", "antigravity/skills/retro/SKILL.md"}

    def _valid_proposal(self, slug: str = "duplicate-read-guidance", **overrides: Any) -> dict[str, Any]:
        proposal: dict[str, Any] = {
            "target_path": "antigravity/skills/retro/SKILL.md",
            "target_anchor": "audit-dimensions",
            "topic_slug": slug,
            "signal_class": "passive_waste",
            "enforcement_level": "skill",
            "estimated_always_on_token_delta": 0,
            "ablation_offset_target": "",
            "distinct_root_sessions": 3,
            "surfaces_seen": ["desktop", "cli"],
            "pattern_summary": "Repeated overlapping file reads occurred across sessions before batching edits.",
            "root_cause": "Guidance lacked emphasis on reading full target blocks once.",
            "proposed_change": "Clarify section range batching guidance in the audit dimensions section.",
            "verification_cmd": "python3 -m unittest discover -s tests -v",
            "blind_verifier": "PASS",
        }
        proposal.update(overrides)
        return proposal

    def _valid_payload(self, proposal: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            "schema_version": "1",
            "sweep_id": "20261230-120000-abcdef01",
            "contributing_sessions": ["desktop:" + "a" * 64],
            "proposals": [proposal if proposal is not None else self._valid_proposal()],
        }

    def _write_jsonl(
        self,
        path: Path,
        records: list[dict[str, Any]],
        mtime: float | None = None,
        trailing_raw: str = "",
    ) -> None:
        write_jsonl(path, records, trailing_raw=trailing_raw, mtime=mtime)

    def _write_staged(
        self,
        path: Path,
        proposals: list[dict[str, Any]],
        sweep_id: str = "20261230-120000-abcdef01",
        sessions: list[str] | None = None,
    ) -> None:
        payload = {
            "schema_version": "1",
            "sweep_id": sweep_id,
            "contributing_sessions": sessions if sessions is not None else ["desktop:" + "a" * 64],
            "proposals": proposals,
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    def _pub_ns(self, staged: Path, state_dir: Path, repo_root: Path, home: Path, **overrides: Any) -> argparse.Namespace:
        defaults: dict[str, Any] = {
            "proposals_file": staged,
            "state_dir": state_dir,
            "publish_mode": "github-issue",
            "issue_repo": "octo/repo-a",
            "allow_public_repo": False,
            "confirm_empty_blocklist": False,
            "label": "enhancement",
            "max_issues_per_sweep": 3,
            "max_open_issues": 10,
            "repo_root": repo_root,
            "home": home,
            "tracked_files": self.tracked_files,
            "now_utc": self.now_utc,
        }
        defaults.update(overrides)
        return argparse.Namespace(**defaults)

    def _scan_ns(
        self, brain_dirs: list[Path], state_dir: Path, repo_root: Path, home: Path, **overrides: Any
    ) -> argparse.Namespace:
        defaults: dict[str, Any] = {
            "brain_dir": brain_dirs,
            "state_dir": state_dir,
            "days": 30,
            "min_age_minutes": 15,
            "max_flagged_sessions": 10,
            "repo_root": repo_root,
            "home": home,
            "now_utc": self.now_utc,
        }
        defaults.update(overrides)
        return argparse.Namespace(**defaults)

    def _make_fake_gh(
        self,
        bin_dir: Path,
        config_path: Path,
        log_path: Path,
        issue_number_base: int = 200,
    ) -> Path:
        shim = bin_dir / "gh"
        shim.write_text(
            f"""#!/usr/bin/env python3
import json, sys
from pathlib import Path

cfg = json.loads(Path({str(config_path)!r}).read_text(encoding="utf-8"))
log_path = Path({str(log_path)!r})
args = sys.argv[1:]
stdin_data = sys.stdin.read() if not sys.stdin.isatty() else ""
with log_path.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps({{"args": args, "stdin": stdin_data}}) + "\\n")

if args[:2] == ["repo", "view"]:
    print(json.dumps({{"isPrivate": cfg.get("is_private", True), "owner": {{"login": cfg.get("owner", "octo")}}}}))
    sys.exit(0)
if args[:2] == ["label", "list"]:
    print(json.dumps([{{"name": name}} for name in cfg.get("labels", ["enhancement"])]))
    sys.exit(0)
if args[:2] == ["api", "user"]:
    print(cfg.get("owner", "octo"))
    sys.exit(0)
if args and args[0] == "api" and "issues?state=all" in args[1]:
    if "issue_pages" in cfg:
        for page in cfg["issue_pages"]:
            print(json.dumps(page))
    else:
        print(json.dumps(cfg.get("issues", [])))
    sys.exit(0)
if args[:2] == ["issue", "create"]:
    state_file = Path(cfg["counter_file"])
    cnt = int(state_file.read_text()) if state_file.exists() else 0
    cnt += 1
    state_file.write_text(str(cnt))
    fail_on = cfg.get("fail_on_create_call", cfg.get("fail_on_create"))
    if fail_on and cnt == fail_on:
        sys.stderr.write("HTTP 500: Internal Server Error\\n")
        sys.exit(1)
    if "create_stdout" in cfg:
        print(cfg["create_stdout"])
    else:
        print(f"https://github.com/octo/backlog/issues/{{{issue_number_base} + cnt}}")
    sys.exit(0)
if args[:2] == ["issue", "comment"]:
    print("https://github.com/octo/backlog/issues/commented")
    sys.exit(0)
sys.stderr.write(f"unexpected gh call: {{args}}\\n")
sys.exit(2)
""",
            encoding="utf-8",
        )
        shim.chmod(0o755)
        return shim

    def _read_log(self, log_path: Path) -> list[dict[str, Any]]:
        if not log_path.exists():
            return []
        return [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def _gh_calls(self, log_path: Path) -> list[list[str]]:
        return [entry["args"] for entry in self._read_log(log_path)]
