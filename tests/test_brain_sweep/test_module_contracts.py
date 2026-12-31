"""Characterization tests locking `brain_sweep` public shim contracts and helper precedence."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

from .fixtures import BrainSweepTestCase


class TestBrainSweepModuleContracts(BrainSweepTestCase):
    """Lock shim re-exports, learning-proposal precedence, and MCP/blocklist rules before refactoring."""

    def test_public_shim_and_submodule_reexports_preserved(self) -> None:
        import brain_sweep
        from brain_sweep import github_publish, sanitizer

        self.assertEqual(self.scanner.__all__, list(brain_sweep.__all__))
        for symbol_name in brain_sweep.__all__:
            self.assertTrue(
                hasattr(self.scanner, symbol_name),
                f"scan_brain_sessions shim missing re-exported symbol: {symbol_name}",
            )

        for symbol_name in (
            "REQUIRED_RETRY_FIELDS",
            "_collect_started_isos",
            "_is_valid_retry_proposal",
            "_queue_and_collect_outbox_items",
            "_preflight_github_target",
            "_execute_github_publish",
        ):
            self.assertTrue(
                hasattr(github_publish, symbol_name),
                f"brain_sweep.github_publish missing symbol: {symbol_name}",
            )

        for symbol_name in (
            "validate_proposals_schema",
            "TOP_LEVEL_PROPOSAL_KEYS",
            "PROPOSAL_KEYS",
            "ALLOWED_SIGNAL_CLASSES",
            "ALLOWED_ENFORCEMENT_LEVELS",
            "ALLOWED_SURFACES",
            "ISSUE_REPO_RE",
            "ISSUE_URL_NUM_RE",
            "TOPIC_SLUG_RE",
            "ALLOWED_NEW_TARGET_RES",
            "build_auto_blocklist",
            "sanitize_proposal",
        ):
            self.assertTrue(
                hasattr(sanitizer, symbol_name),
                f"brain_sweep.sanitizer missing symbol: {symbol_name}",
            )

    def test_classify_learning_proposal_uses_last_write_and_repo_apply_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_dir = root / "session"
            session_dir.mkdir()
            (session_dir / "learning_proposal.md").write_text("# Proposal\n", encoding="utf-8")
            fake_repo = root / "agent-config"
            fake_repo.mkdir()
            home_gemini_cfg = root / "home" / ".gemini" / "config" / "rules" / "custom.md"

            records: list[dict[str, Any]] = [
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": str(session_dir / "learning_proposal.md")}}],
                },
                # Rejection before second write must be ignored.
                {"type": "USER_INPUT", "content": "reject this proposal"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": str(session_dir / "learning_proposal.md")}}],
                },
                {"type": "USER_INPUT", "content": "skip for now"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "edit_file", "args": {"Path": str(home_gemini_cfg)}}],
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "edit_file", "args": {"Path": str(fake_repo / "shared" / "AGENTS.md")}}],
                },
            ]
            self.assertEqual(
                self.scanner.classify_learning_proposal(session_dir, records, fake_repo),
                "APPLIED_IN_REPO",
            )

            # Without post-second-write repo edit, live drift takes precedence over user rejection.
            drift_only = records[:-1]
            self.assertEqual(
                self.scanner.classify_learning_proposal(session_dir, drift_only, fake_repo),
                "UNAPPLIED_OR_LIVE_DRIFT",
            )

            # Without post-second-write repo edit or live drift, rejection wins.
            reject_only = records[:4]
            self.assertEqual(
                self.scanner.classify_learning_proposal(session_dir, reject_only, fake_repo),
                "REJECTED_BY_USER",
            )

    def test_build_auto_blocklist_extracts_mcp_args_and_respects_repo_segments_vs_explicit_list(self) -> None:
        from brain_sweep import sanitizer

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            home = root / "home"
            home.mkdir()
            fake_repo = root / "agent-config"
            local_dir = fake_repo / ".local"
            local_dir.mkdir(parents=True)
            tracked_file = fake_repo / "sentinel_module" / "entry.py"
            tracked_file.parent.mkdir(parents=True)
            tracked_file.write_text("# tracked\n", encoding="utf-8")

            subprocess.run(["git", "init", "-q"], cwd=fake_repo, check=True)
            subprocess.run(["git", "add", "sentinel_module/entry.py"], cwd=fake_repo, check=True)

            (local_dir / "mcp_config.json").write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "filesystem": {
                                "command": "npx",
                                "args": [
                                    "-y",
                                    "@modelcontextprotocol/server-filesystem",
                                    "/work/acme-ledger",
                                    "/work/sentinel_module",
                                    "/work/explicit-repo-word",
                                ],
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            (local_dir / "privacy-blocklist.txt").write_text(
                "# explicit terms win over tracked repo segments\nsentinel_module\n",
                encoding="utf-8",
            )

            blocklist = sanitizer.build_auto_blocklist(set(), home, fake_repo)
            self.assertIn("acme-ledger", blocklist)
            self.assertIn("explicit-repo-word", blocklist)
            # Tracked repo segment is suppressed from auto-extraction unless explicitly listed.
            self.assertIn("sentinel_module", blocklist)

            # Removing explicit privacy-blocklist.txt lets repo_segments suppress sentinel_module.
            (local_dir / "privacy-blocklist.txt").unlink()
            blocklist_without_explicit = sanitizer.build_auto_blocklist(set(), home, fake_repo)
            self.assertIn("acme-ledger", blocklist_without_explicit)
            self.assertNotIn("sentinel_module", blocklist_without_explicit)


if __name__ == "__main__":
    unittest.main()
