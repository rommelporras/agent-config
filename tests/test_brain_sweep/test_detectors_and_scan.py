"""Tool normalization, subagent collapsing, self-audit exclusion, and friction detector tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from .fixtures import BrainSweepTestCase, REPO_ROOT


class TestBrainSweepDetectorsAndScan(BrainSweepTestCase):
    """Tool normalization, subagent collapsing, self-audit exclusion, and friction detector tests."""

    def test_normalize_tool_call_cli_and_legacy_ide_names(self) -> None:
        name, args = self.scanner.normalize_tool_call(
            {"name": "view_file", "args": {"AbsolutePath": '"/repo/a.py"', "ContentOffset": "120"}}
        )
        self.assertEqual(name, "read_file")
        self.assertEqual(args["Path"], "/repo/a.py")
        self.assertEqual(args["ByteOffset"], 120)

        for legacy in ("replace_file_content", "multi_replace_file_content"):
            ename, eargs = self.scanner.normalize_tool_call(
                {"name": legacy, "args": {"TargetFile": "/repo/b.py"}}
            )
            self.assertEqual(ename, "edit_file")
            self.assertEqual(eargs["Path"], "/repo/b.py")

        wname, wargs = self.scanner.normalize_tool_call(
            {"name": "write_to_file", "args": {"TargetFile": "/repo/c.py"}}
        )
        self.assertEqual(wname, "write_file")
        self.assertEqual(wargs["Path"], "/repo/c.py")


    def test_collapse_offset_subagents_swarm_and_orphan_workers(self) -> None:
        root_id = "10000000-0000-0000-0000-000000000001"
        sub1 = "20000000-0000-0000-0000-000000000001"
        sub2 = "20000000-0000-0000-0000-000000000002"
        swarm_w = "30000000-0000-0000-0000-000000000001"
        orphan_w = "40000000-0000-0000-0000-000000000001"

        sessions = {
            f"desktop:{root_id}": {
                "surface": "desktop",
                "session_id": root_id,
                "records": [
                    {"type": "USER_INPUT", "content": "Run parallel audit"},
                    {
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {"name": "invoke_subagent", "args": {"Role": "A"}},
                            {"name": "run_command", "args": {"CommandLine": "ls"}},
                            {"name": "swarm", "args": {"action": "add", "name": "worker"}},
                            {"name": "send_message", "args": {"Recipient": swarm_w, "Message": "go"}},
                        ],
                    },
                    {"type": "GENERIC", "content": "unrelated ls output"},
                    {"type": "GENERIC", "content": f"Created subagent with conversationId: {sub1}"},
                    {"type": "GENERIC", "content": f"Launched conversationId={sub2}"},
                ],
                "session_dir": Path("/tmp/fake-root"),
            },
            f"desktop:{sub1}": {
                "surface": "desktop",
                "session_id": sub1,
                "records": [{"type": "SYSTEM_MESSAGE", "content": "sub1 task"}],
                "session_dir": Path("/tmp/fake-sub1"),
            },
            f"desktop:{sub2}": {
                "surface": "desktop",
                "session_id": sub2,
                "records": [{"type": "SYSTEM_MESSAGE", "content": "sub2 task"}],
                "session_dir": Path("/tmp/fake-sub2"),
            },
            f"desktop:{swarm_w}": {
                "surface": "desktop",
                "session_id": swarm_w,
                "records": [{"type": "SYSTEM_MESSAGE", "content": "swarm worker"}],
                "session_dir": Path("/tmp/fake-swarm"),
            },
            f"desktop:{orphan_w}": {
                "surface": "desktop",
                "session_id": orphan_w,
                "records": [{"type": "SYSTEM_MESSAGE", "content": "orphan worker"}],
                "session_dir": Path("/tmp/fake-orphan"),
            },
        }
        collapsed = self.scanner.collapse_root_sessions(sessions)
        self.assertIn(f"desktop:{root_id}", collapsed)
        self.assertTrue(collapsed[f"desktop:{root_id}"]["is_root_session"])
        self.assertEqual(
            set(collapsed[f"desktop:{root_id}"]["child_keys"]),
            {f"desktop:{sub1}", f"desktop:{sub2}", f"desktop:{swarm_w}"},
        )
        self.assertFalse(collapsed[f"desktop:{orphan_w}"]["is_root_session"])
        root_count = sum(1 for bundle in collapsed.values() if bundle["is_root_session"])
        self.assertEqual(root_count, 1)


    def test_self_audit_session_excluded(self) -> None:
        for marker in (
            "scan_brain_sessions.py",
            "analyze_usage.py",
            "/learn-brain-sweep",
            "/retro",
            "<!-- learn-brain-sweep:sentinel -->",
        ):
            with self.subTest(marker=marker):
                self.assertTrue(
                    self.scanner.is_self_audit_session(
                        [{"type": "USER_INPUT", "content": f"Please inspect {marker}"}]
                    )
                )
        self.assertFalse(
            self.scanner.is_self_audit_session(
                [{"type": "USER_INPUT", "content": "Fix parser bug in module.py"}]
            )
        )


    def test_schema_variants_checkpoint_canceled_invalid_error_message_model_none(self) -> None:
        bundle = {
            "surface": "cli",
            "session_id": "s1",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "CHECKPOINT", "input_tokens": 100, "cache_read_tokens": 0, "output_tokens": 20},
                {"type": "USER_INPUT", "content": "no, wrong file always check first"},
                {"type": "PLANNER_RESPONSE", "input_tokens": 50, "cache_read_tokens": 0, "output_tokens": 10},
                {"type": "GENERIC", "status": "CANCELED", "content": "stopped"},
                {"type": "USER_INPUT", "content": "no, never skip that test"},
                {"type": "GENERIC", "status": "INVALID", "content": "bad"},
                {"type": "ERROR_MESSAGE", "status": "ERROR", "content": "failed"},
            ],
        }
        signals = self.scanner.detect_root_signals(bundle, REPO_ROOT)
        # First USER_INPUT after CHECKPOINT is still Turn-0 -> ignored for user_correction.
        self.assertEqual(signals["explicit_directives_count"], 1)
        self.assertEqual(signals["error_steps"], 3)


    def test_tdd_red_edit_green_suppressed_consecutive_errors_flagged(self) -> None:
        tdd_bundle = {
            "surface": "cli",
            "session_id": "tdd",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "USER_INPUT", "content": "fix bug"},
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "m",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest -q"}}],
                },
                {"type": "GENERIC", "status": "ERROR", "content": "fail 1"},
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "m",
                    "tool_calls": [{"name": "edit_file", "args": {"Path": "src/app.py"}}],
                },
                {"type": "GENERIC", "status": "DONE", "content": "edited"},
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "m",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest -q"}}],
                },
                {"type": "GENERIC", "status": "DONE", "content": "pass"},
            ],
        }
        self.assertEqual(self.scanner.detect_root_signals(tdd_bundle, REPO_ROOT)["repeated_errors"], 0)

        consec_bundle = {
            "surface": "cli",
            "session_id": "consec",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "USER_INPUT", "content": "fix bug"},
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "m",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest -q"}}],
                },
                {"type": "GENERIC", "status": "ERROR", "content": "fail 1"},
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "m",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest -q"}}],
                },
                {"type": "GENERIC", "status": "ERROR", "content": "fail 2"},
            ],
        }
        self.assertGreaterEqual(self.scanner.detect_root_signals(consec_bundle, REPO_ROOT)["repeated_errors"], 1)


    def test_learning_proposal_three_state_classifier(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_repo = root / "agent-config"
            fake_repo.mkdir()

            def make_sess(name: str) -> Path:
                sdir = root / name
                sdir.mkdir()
                (sdir / "learning_proposal.md").write_text("# Proposal\n", encoding="utf-8")
                return sdir

            prop_write = {
                "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": "write_file", "args": {"Path": "/tmp/x/learning_proposal.md"}}],
            }

            # 1. Absolute agent-config write -> APPLIED_IN_REPO
            s_abs = make_sess("s_abs")
            self.assertEqual(
                self.scanner.classify_learning_proposal(
                    s_abs,
                    [
                        prop_write,
                        {
                            "type": "PLANNER_RESPONSE",
                            "tool_calls": [{"name": "edit_file", "args": {"Path": str(fake_repo / "shared/AGENTS.md")}}],
                        },
                    ],
                    fake_repo,
                ),
                "APPLIED_IN_REPO",
            )

            # 2. Repo-relative write -> APPLIED_IN_REPO
            s_rel = make_sess("s_rel")
            self.assertEqual(
                self.scanner.classify_learning_proposal(
                    s_rel,
                    [
                        prop_write,
                        {
                            "type": "PLANNER_RESPONSE",
                            "tool_calls": [{"name": "edit_file", "args": {"Path": "antigravity/AGENTS.md"}}],
                        },
                    ],
                    fake_repo,
                ),
                "APPLIED_IN_REPO",
            )

            # 3. Post-artifact setup.sh / git commit -> APPLIED_IN_REPO
            s_cmd = make_sess("s_cmd")
            self.assertEqual(
                self.scanner.classify_learning_proposal(
                    s_cmd,
                    [
                        prop_write,
                        {
                            "type": "PLANNER_RESPONSE",
                            "tool_calls": [{"name": "run_command", "args": {"CommandLine": "./setup.sh"}}],
                        },
                    ],
                    fake_repo,
                ),
                "APPLIED_IN_REPO",
            )

            # 4. Rejected by user with zero config writes -> REJECTED_BY_USER
            s_rej = make_sess("s_rej")
            self.assertEqual(
                self.scanner.classify_learning_proposal(
                    s_rej,
                    [prop_write, {"type": "USER_INPUT", "content": "No, skip this proposal."}],
                    fake_repo,
                ),
                "REJECTED_BY_USER",
            )

            # 5. Direct ~/.gemini/config/ write -> UNAPPLIED_OR_LIVE_DRIFT
            s_drift = make_sess("s_drift")
            self.assertEqual(
                self.scanner.classify_learning_proposal(
                    s_drift,
                    [
                        prop_write,
                        {
                            "type": "PLANNER_RESPONSE",
                            "tool_calls": [
                                {"name": "write_file", "args": {"Path": "/u/.gemini/config/rules/extra.md"}}
                            ],
                        },
                    ],
                    fake_repo,
                ),
                "UNAPPLIED_OR_LIVE_DRIFT",
            )

            # 6. Abandoned proposal -> UNAPPLIED_OR_LIVE_DRIFT
            s_aband = make_sess("s_aband")
            self.assertEqual(
                self.scanner.classify_learning_proposal(s_aband, [prop_write], fake_repo),
                "UNAPPLIED_OR_LIVE_DRIFT",
            )


    def test_user_input_strip_before_600_char_limit_and_4096_byte_cap(self) -> None:
        raw = (
            "<!-- hidden comment -->\n"
            "<SYSTEM_MESSAGE>" + ("noise " * 150) + "</SYSTEM_MESSAGE>\n"
            "```python\n" + ("x = 1\n" * 120) + "```\n"
            "> quoted block\n"
            "no, stop doing that — check [docs](https://example.com) ![img](https://example.com/a.png)\n"
        )
        cleaned = self.scanner.clean_user_input_text(raw, max_bytes=4096)
        self.assertNotIn("<!--", cleaned)
        self.assertNotIn("https://example.com", cleaned)
        self.assertLessEqual(len(cleaned.encode("utf-8")), 4096)

        bundle = {
            "surface": "desktop",
            "session_id": "strip-test",
            "session_dir": Path("/tmp/none-dir"),
            "is_root_session": True,
            "child_keys": [],
            "records": [
                {"type": "USER_INPUT", "content": "start task"},
                {"type": "PLANNER_RESPONSE", "model": "m", "content": "done"},
                {"type": "USER_INPUT", "content": raw},
            ],
        }
        signals = self.scanner.detect_root_signals(bundle, REPO_ROOT)
        self.assertEqual(signals["user_corrections"], 1)


if __name__ == "__main__":
    unittest.main()
