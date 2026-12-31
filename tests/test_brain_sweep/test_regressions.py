"""Regression tests for live-verified learn-brain-sweep bugs."""

from __future__ import annotations

import argparse
import contextlib
import datetime
import io
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .fixtures import BrainSweepTestCase, REPO_ROOT, write_jsonl


class TestBrainSweepRegressions(BrainSweepTestCase):
    """Verify fixes for blocklist poisoning, self-audit skips, DONE denials, overlaps, snippets, and noise."""

    def test_blocklist_skips_system_paths_generic_dirs_and_uses_token_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home" / "alice"
            home.mkdir(parents=True)
            fake_repo = root / "agent-config"
            fake_repo.mkdir()
            paths = {
                str(home / ".gemini" / "antigravity" / "brain" / "sess" / "agents" / "sentinel" / "hooks" / "out.md"),
                str(home / ".local" / "state" / "reports" / "settings" / "specs" / "tasks" / "tools.json"),
                str(home / ".cache" / "assets" / "references" / "commit" / "item"),
                "/tmp/worktrees/sentinel/foo.py",
                "/var/log/syslog",
                "/work/acme-billing/src/app.py",
                "/home/alice/client-proj/main.py",
                "/work/note/src/app.py",
            }
            blocklist = self.scanner.build_auto_blocklist(paths, home, fake_repo)
            for ignored in (
                "agents",
                "assets",
                "brain",
                "commit",
                "hooks",
                "references",
                "reports",
                "settings",
                "specs",
                "tasks",
                "tools",
                "sentinel",
                "state",
                "worktrees",
                "alice",
            ):
                self.assertNotIn(ignored, blocklist, f"Generic/system segment {ignored!r} leaked into blocklist")
            self.assertIn("acme-billing", blocklist)
            self.assertIn("client-proj", blocklist)

            # Word-boundary match: block exact token, allow substring inside another English word.
            blocked_ok, blocked_cat = self.scanner.sanitize_proposal(
                self._valid_proposal(pattern_summary="Failure seen in acme-billing pipeline."),
                blocklist,
                self.tracked_files,
                set(),
            )
            self.assertFalse(blocked_ok)
            self.assertEqual(blocked_cat, "blocklist_term")

            boundary_ok, boundary_cat = self.scanner.sanitize_proposal(
                self._valid_proposal(pattern_summary="Add notebook check before closing review."),
                {"note"},
                self.tracked_files,
                set(),
            )
            self.assertTrue(boundary_ok, f"Unexpected boundary collision: {boundary_cat}")
            self.assertIsNone(boundary_cat)

    def test_scan_excludes_internal_paths_from_ephemeral_blocklist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            brain = home / ".gemini" / "antigravity" / "brain"
            state_dir = root / "state"
            old_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()
            for idx in (1, 2):
                tx = brain / f"10000000-0000-0000-0000-00000000000{idx}" / ".system_generated" / "logs" / "transcript.jsonl"
                write_jsonl(
                    tx,
                    [
                        {"type": "USER_INPUT", "created_at": "2026-12-28T10:00:00Z", "content": "check"},
                        {
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-12-28T10:01:00Z",
                            "model": "m",
                            "tool_calls": [
                                {"name": "read_file", "args": {"Path": str(home / ".gemini" / "config" / "hooks" / "sentinel.sh")}},
                                {"name": "read_file", "args": {"Path": "/tmp/scratch/agents/settings.json"}},
                                {"name": "read_file", "args": {"Path": "/work/real-client-app/main.py"}},
                            ],
                        },
                        {"type": "USER_INPUT", "created_at": "2026-12-28T10:02:00Z", "content": "always check logs"},
                    ],
                )
                os.utime(tx, (old_ts, old_ts))

            with contextlib.redirect_stdout(io.StringIO()):
                self.scanner.run_scan(
                    argparse.Namespace(
                        brain_dir=[brain],
                        state_dir=state_dir,
                        days=30,
                        min_age_minutes=15,
                        max_flagged_sessions=10,
                        repo_root=root / "agent-config",
                        home=home,
                        now_utc=self.now_utc,
                    )
                )
            terms = set(json.loads((state_dir / "last-scan-blocklist.json").read_text(encoding="utf-8"))["terms"])
            self.assertNotIn("hooks", terms)
            self.assertNotIn("sentinel", terms)
            self.assertNotIn("agents", terms)
            self.assertNotIn("settings", terms)
            self.assertIn("real-client-app", terms)

    def test_is_self_audit_session_ignores_generic_output_and_file_reads(self) -> None:
        non_audit_records: list[dict[str, Any]] = [
            {"type": "USER_INPUT", "content": "Audit skills directory"},
            {
                "type": "SYSTEM_MESSAGE",
                "content": "Available skills: retro (/home/u/.gemini/config/skills/retro/SKILL.md)",
            },
            {
                "type": "PLANNER_RESPONSE",
                "tool_calls": [
                    {"name": "read_file", "args": {"Path": "/repo/antigravity/skills/retro/SKILL.md"}},
                    {"name": "edit_file", "args": {"Path": "/repo/.agents/skills/learn-brain-sweep/SKILL.md"}},
                ],
            },
            {
                "type": "GENERIC",
                "content": "Found scan_brain_sessions.py, analyze_usage.py, /retro, /learn-brain-sweep",
            },
        ]
        self.assertFalse(self.scanner.is_self_audit_session(non_audit_records))

        self.assertTrue(
            self.scanner.is_self_audit_session(
                [{"type": "SYSTEM_MESSAGE", "content": "Header <!-- learn-brain-sweep:sentinel -->"}]
            )
        )
        self.assertTrue(
            self.scanner.is_self_audit_session(
                [
                    {"type": "USER_INPUT", "content": "Check usage"},
                    {
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {
                                "name": "run_command",
                                "args": {"CommandLine": "python3 antigravity/skills/retro/scripts/analyze_usage.py --format json"},
                            }
                        ],
                    },
                ]
            )
        )
        self.assertTrue(
            self.scanner.is_self_audit_session(
                [
                    {"type": "USER_INPUT", "content": "Run sweep"},
                    {
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {
                                "name": "run_command",
                                "args": {"CommandLine": "python3 .agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py scan"},
                            }
                        ],
                    },
                ]
            )
        )
        self.assertFalse(
            self.scanner.is_self_audit_session(
                [
                    {
                        "type": "USER_INPUT",
                        "content": "<USER_REQUEST>\nFix bug\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\n/retro\n</ADDITIONAL_METADATA>",
                    }
                ]
            )
        )

    def test_permission_denials_detect_done_command_failures_only(self) -> None:
        bundle = {
            "surface": "desktop",
            "session_id": "perm-done",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "USER_INPUT", "content": "Inspect and run"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "read_file", "args": {"Path": "/repo/desktop-permissions.md"}}],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Matches user-configured deny rule; There were sandbox errors; Read-only file system",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "mkdir /x"}}],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Command exited with code 1.\nThere were sandbox errors.\nOSError: [Errno 30] Read-only file system",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "sudo id"}}],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Encountered error in tool execution: Matches user-configured deny rule",
                },
            ],
        }
        signals = self.scanner.detect_root_signals(bundle, REPO_ROOT)
        self.assertEqual(signals["permission_denials"], 2)
        self.assertIn("permission_friction", signals["signal_classes"])

    def test_duplicate_reads_counts_overlapping_slices_only(self) -> None:
        bundle = {
            "surface": "desktop",
            "session_id": "dup-overlap",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "USER_INPUT", "content": "Read slices"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": "/repo/disjoint.py", "StartLine": "1", "EndLine": "50"}},
                        {"name": "read_file", "args": {"Path": "/repo/disjoint.py", "StartLine": "51", "EndLine": "100"}},
                        {"name": "read_file", "args": {"Path": "/repo/disjoint.py", "StartLine": "101", "EndLine": "150"}},
                        {"name": "read_file", "args": {"Path": "/repo/overlap.py", "StartLine": "1", "EndLine": "50"}},
                        {"name": "read_file", "args": {"Path": "/repo/overlap.py", "StartLine": "25", "EndLine": "75"}},
                    ],
                },
            ],
        }
        signals = self.scanner.detect_root_signals(bundle, REPO_ROOT)
        self.assertEqual(signals["duplicate_reads"], 1)

    def test_user_snippets_strip_xml_metadata_and_redact_home_paths(self) -> None:
        raw = (
            "<USER_REQUEST>\n"
            "Check /home/alice/project/app.py and /Users/bob/repo/main.go\n"
            "</USER_REQUEST>\n"
            "<ADDITIONAL_METADATA>\n"
            "The current local time is: 2026-12-31T12:00:00+08:00.\n"
            "</ADDITIONAL_METADATA>"
        )
        cleaned = self.scanner.clean_user_input_text(raw)
        self.assertNotIn("<USER_REQUEST>", cleaned)
        self.assertNotIn("</USER_REQUEST>", cleaned)
        self.assertNotIn("<ADDITIONAL_METADATA>", cleaned)
        self.assertNotIn("2026-12-31T12:00:00", cleaned)
        self.assertNotIn("/home/alice", cleaned)
        self.assertNotIn("/Users/bob", cleaned)
        self.assertIn("~/project/app.py", cleaned)
        self.assertIn("~/repo/main.go", cleaned)

        stripped = self.scanner.strip_for_pushback_check(raw)
        self.assertNotIn("<ADDITIONAL_METADATA>", stripped)
        self.assertNotIn("<USER_REQUEST>", stripped)

    def test_constraint_prompts_and_reset_error_clusters_do_not_false_trigger(self) -> None:
        prompt_text = (
            "<USER_REQUEST>\n"
            "Read GitHub issue #1 in example/repo using gh issue view 1. "
            "Independently validate the finding against the current checkout. "
            "Implement the smallest justified fix, follow verification rules, and report results. "
            "Do not push or open a PR without my approval.\n"
            "</USER_REQUEST>"
        )
        bundle = {
            "surface": "desktop",
            "session_id": "noise-check",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "USER_INPUT", "content": "start"},
                {"type": "PLANNER_RESPONSE", "model": "m", "content": "ready"},
                {"type": "USER_INPUT", "content": prompt_text},
                {"type": "GENERIC", "status": "ERROR", "content": "err 1"},
                {"type": "USER_INPUT", "content": "try next"},
                {"type": "GENERIC", "status": "ERROR", "content": "err 2"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "edit_file", "args": {"Path": "/repo/a.py"}}],
                },
                {"type": "GENERIC", "status": "ERROR", "content": "err 3"},
            ],
        }
        signals = self.scanner.detect_root_signals(bundle, REPO_ROOT)
        self.assertEqual(signals["user_corrections"], 0)
        self.assertEqual(signals["repeated_errors"], 0)

        cluster_bundle = {
            "surface": "desktop",
            "session_id": "cluster-3",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "USER_INPUT", "content": "debug"},
                {"type": "GENERIC", "status": "ERROR", "content": "err 1"},
                {"type": "GENERIC", "status": "ERROR", "content": "err 2"},
                {"type": "GENERIC", "status": "ERROR", "content": "err 3"},
            ],
        }
        self.assertGreaterEqual(self.scanner.detect_root_signals(cluster_bundle, REPO_ROOT)["repeated_errors"], 1)

    def test_parallel_turn_permission_denials_and_exit_code_regex(self) -> None:
        bundle = {
            "surface": "desktop",
            "session_id": "parallel-perm",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "USER_INPUT", "content": "parallel checks"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": "/repo/desktop-permissions.md"}},
                        {"name": "run_command", "args": {"CommandLine": "ls"}},
                    ],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Matches user-configured deny rule; There were sandbox errors",
                },
                {"type": "GENERIC", "status": "DONE", "content": "README.md"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "mkdir /x"}},
                        {"name": "read_file", "args": {"Path": "/repo/a.py"}},
                    ],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Command exited with code 1.\nRead-only file system\nCommand exited with code 0.",
                },
                {"type": "GENERIC", "status": "DONE", "content": "file body"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "mkdir /y"}},
                        {"name": "edit_file", "args": {"Path": "/repo/a.py"}},
                    ],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Command exited with code 1.\nPermission denied",
                },
                {"type": "GENERIC", "status": "DONE", "content": "edited"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "mkdir /z1"}},
                        {"name": "run_command", "args": {"CommandLine": "mkdir /z2"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "There were sandbox errors"},
                {"type": "GENERIC", "status": "DONE", "content": "Matches user-configured deny rule"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest -q"}}],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Command exited with code 1.\nAssertionError: 'sandbox' not in output",
                },
            ],
        }
        signals = self.scanner.detect_root_signals(bundle, REPO_ROOT)
        self.assertEqual(signals["permission_denials"], 4)

    def test_blocklist_keeps_client_subpaths_and_subtracts_repo_segments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            paths = {
                "/work/acme-billing/.config/app.toml",
                "/var/www/secret-client/app.py",
                "/work/acme.corp",
                "/other/retro/setup.sh",
            }
            blocklist = self.scanner.build_auto_blocklist(paths, home, REPO_ROOT)
            self.assertIn("acme-billing", blocklist)
            self.assertIn("secret-client", blocklist)
            self.assertIn("acme.corp", blocklist)
            self.assertNotIn("retro", blocklist)
            self.assertNotIn("setup", blocklist)

        cleaned = self.scanner.clean_user_input_text(
            "See /HOME/alice: and C:\\Users\\bob\\proj\\a.py"
        )
        self.assertIn("~:", cleaned)
        self.assertNotIn("/HOME/alice", cleaned)
        self.assertNotIn("C:\\Users\\bob", cleaned)

        self.assertFalse(
            self.scanner.is_self_audit_session(
                [{"type": "USER_INPUT", "content": "<SYSTEM_MESSAGE>/retro</SYSTEM_MESSAGE>Fix bug"}]
            )
        )
