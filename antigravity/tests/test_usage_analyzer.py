"""Offline unit tests for antigravity/skills/retro/scripts/analyze_usage.py."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from schemas import PROJECT_ROOT

sys.path.insert(0, str(PROJECT_ROOT / "skills" / "retro" / "scripts"))
from usage_analyzer.analyzer import collect_transcripts


class TestUsageAnalyzer(unittest.TestCase):
    """Verify skills/retro/scripts/analyze_usage.py parsing, detectors, privacy, and outputs."""

    def test_single_transcript_detectors_formats_and_privacy(self) -> None:
        script = str(PROJECT_ROOT / "skills" / "retro" / "scripts" / "analyze_usage.py")
        with tempfile.TemporaryDirectory() as tmpdir:
            brain = Path(tmpdir) / "brain"
            sess_dir = brain / "11111111-aaaa-bbbb-cccc-222222222222" / ".system_generated" / "logs"
            sess_dir.mkdir(parents=True)
            tr_path = sess_dir / "transcript.jsonl"

            secret_thinking = "RAW_THINKING_SHOULD_NEVER_APPEAR_IN_REPORT " + ("x" * 2100)
            records: list[Any] = [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE", "created_at": "2026-11-21T10:00:00Z", "content": "RAW_USER_PROMPT_DO_NOT_LEAK"},
                {"step_index": 1, "source": "SYSTEM_SDK", "type": "SYSTEM_MESSAGE", "status": "DONE", "created_at": "2026-11-21T10:00:00Z", "content": "sys"},
                # Turn 0 cold_start (turn0_input=12000), serial read 1
                {
                    "step_index": 2,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-21T10:00:01Z",
                    "model": "gemini-pro-orchestrator-neon",
                    "input_tokens": 12000,
                    "cache_read_tokens": 0,
                    "output_tokens": 100,
                    "thinking": secret_thinking,
                    "tool_calls": [{"name": "read_file", "args": {"Path": json.dumps("/home/alice/secret-proj/foo.py"), "StartLine": "1", "EndLine": "50"}}],
                },
                {"step_index": 3, "source": "MODEL", "type": "GENERIC", "status": "DONE", "created_at": "2026-11-21T10:00:02Z", "content": "file part 1"},
                # Serial read 2 + ByteOffset continuation read (must NOT count as duplicate) + good cache hit
                {
                    "step_index": 4,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-21T10:00:05Z",
                    "model": "gemini-pro-orchestrator-neon",
                    "input_tokens": 500,
                    "cache_read_tokens": 12000,
                    "output_tokens": 80,
                    "thinking": "short",
                    "tool_calls": [{"name": "read_file", "args": {"Path": json.dumps("/home/alice/secret-proj/foo.py"), "StartLine": "1", "EndLine": "50", "ByteOffset": "46080"}}],
                },
                {"step_index": 5, "source": "MODEL", "type": "GENERIC", "status": "DONE", "created_at": "2026-11-21T10:00:06Z", "content": "file cont"},
                # Model switch -> cache miss spike (model_switch) + duplicate overlapping read_file
                {
                    "step_index": 6,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-21T10:00:10Z",
                    "model": "gemini-flash-worker-agy",
                    "input_tokens": 6000,
                    "cache_read_tokens": 2000,
                    "output_tokens": 120,
                    "thinking": "",
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": json.dumps("/home/alice/secret-proj/foo.py"), "StartLine": "10", "EndLine": "60"}},
                        {"name": "run_command", "args": {"CommandLine": json.dumps("git status")}},
                    ],
                },
                {"step_index": 7, "source": "MODEL", "type": "GENERIC", "status": "ERROR", "created_at": "2026-11-21T10:00:11Z", "content": "RAW_TOOL_ERROR_SECRET"},
                # Retry cluster (same command repeated) + idle_ttl_gap (>5 min)
                {
                    "step_index": 8,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-21T10:06:30Z",
                    "model": "gemini-flash-worker-agy",
                    "input_tokens": 7000,
                    "cache_read_tokens": 1000,
                    "output_tokens": 90,
                    "thinking": "",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": json.dumps("git status")}}],
                },
                {"step_index": 9, "source": "MODEL", "type": "GENERIC", "status": "ERROR", "created_at": "2026-11-21T10:06:31Z", "content": "RAW_TOOL_ERROR_SECRET_2", "truncated_fields": ["content"]},
                # heavy_tool_output spike
                {
                    "step_index": 10,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-21T10:06:35Z",
                    "model": "gemini-flash-worker-agy",
                    "input_tokens": 8000,
                    "cache_read_tokens": 1000,
                    "output_tokens": 50,
                    "thinking": "",
                    "tool_calls": [],
                },
                # context_shift spike
                {
                    "step_index": 11,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-21T10:06:40Z",
                    "model": "gemini-flash-worker-agy",
                    "input_tokens": 6000,
                    "cache_read_tokens": 0,
                    "output_tokens": 40,
                    "thinking": "",
                    "tool_calls": [],
                },
            ]
            lines = [json.dumps(r) for r in records]
            lines.insert(3, "{corrupt json line")
            tr_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

            # JSON format
            res_json = subprocess.run([script, "--transcript", str(tr_path), "--format", "json"], capture_output=True, text=True)
            self.assertEqual(res_json.returncode, 0, res_json.stderr)
            out_text = res_json.stdout
            self.assertNotIn("/home/alice", out_text)
            self.assertNotIn("RAW_THINKING_SHOULD_NEVER_APPEAR_IN_REPORT", out_text)
            self.assertNotIn("RAW_USER_PROMPT_DO_NOT_LEAK", out_text)
            self.assertNotIn("RAW_TOOL_ERROR_SECRET", out_text)

            data = json.loads(out_text)
            self.assertEqual(len(data["sessions"]), 1)
            sess = data["sessions"][0]
            self.assertEqual(sess["summary"]["session_id"], "11111111-aaaa-bbbb-cccc-222222222222")
            self.assertEqual(sess["summary"]["turn0_input"], 12000)
            self.assertEqual(sess["summary"]["malformed_lines"], 1)
            self.assertEqual(sess["summary"]["error_steps"], 2)
            self.assertIn("gemini-pro-orchestrator-neon", sess["by_model"])
            self.assertIn("gemini-flash-worker-agy", sess["by_model"])

            det = sess["detectors"]
            self.assertTrue(det["cold_start"])
            spike_causes = [s["cause"] for s in det["cache_miss_spikes"]]
            self.assertEqual(spike_causes, ["model_switch", "idle_ttl_gap", "heavy_tool_output", "context_shift"])
            self.assertEqual(len(det["duplicate_reads"]), 1)
            self.assertIn("~/secret-proj/foo.py", det["duplicate_reads"][0]["path"])
            self.assertEqual(det["duplicate_reads"][0]["count"], 2)
            self.assertGreaterEqual(len(det["serial_read_turns"]), 1)
            self.assertEqual(len(det["retry_clusters"]), 1)
            self.assertEqual(det["retry_clusters"][0]["tool"], "run_command")
            self.assertEqual(det["retry_clusters"][0]["start_step"], 6)
            self.assertEqual(det["retry_clusters"][0]["end_step"], 8)
            self.assertEqual(det["thinking_heavy"]["count"], 1)

            # Relative path from session root resolves session_id accurately
            rel_res = subprocess.run(
                [script, "--transcript", ".system_generated/logs/transcript.jsonl", "--format", "json"],
                cwd=brain / "11111111-aaaa-bbbb-cccc-222222222222",
                capture_output=True,
                text=True,
            )
            self.assertEqual(rel_res.returncode, 0, rel_res.stderr)
            self.assertEqual(json.loads(rel_res.stdout)["sessions"][0]["summary"]["session_id"], "11111111-aaaa-bbbb-cccc-222222222222")

            # Strict privacy on JSON output must mask project directory names & commands too
            strict_json = subprocess.run([script, "--transcript", str(tr_path), "--strict-privacy", "--format", "json"], capture_output=True, text=True)
            self.assertEqual(strict_json.returncode, 0, strict_json.stderr)
            self.assertNotIn("11111111-aaaa-bbbb-cccc-222222222222", strict_json.stdout)
            self.assertNotIn("secret-proj", strict_json.stdout)
            self.assertNotIn("git status", strict_json.stdout)

            # CSV format exact header
            res_csv = subprocess.run([script, "--transcript", str(tr_path), "--format", "csv"], capture_output=True, text=True)
            self.assertEqual(res_csv.returncode, 0, res_csv.stderr)
            csv_lines = res_csv.stdout.strip().splitlines()
            self.assertEqual(
                csv_lines[0],
                "session_id,started_at,duration_s,turns,turn0_input,input_tokens,cache_read_tokens,cache_hit_pct,output_tokens,thinking_chars,error_steps,retry_clusters,duplicate_reads,serial_read_turns,models",
            )
            self.assertEqual(len(csv_lines), 2)

            # Markdown + --strict-privacy
            res_md = subprocess.run([script, "--transcript", str(tr_path), "--strict-privacy"], capture_output=True, text=True)
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertNotIn("11111111-aaaa-bbbb-cccc-222222222222", res_md.stdout)
            self.assertNotIn("secret-proj", res_md.stdout)

            # Unreadable brain directory must not crash
            locked_parent = Path(tmpdir) / "locked"
            locked_parent.mkdir()
            locked_brain = locked_parent / "brain"
            locked_brain.mkdir()
            os.chmod(locked_parent, 0o000)
            try:
                locked_res = subprocess.run([script, "--brain-dir", str(locked_brain), "--format", "json"], capture_output=True, text=True)
                self.assertEqual(locked_res.returncode, 0, locked_res.stderr)
                self.assertEqual(json.loads(locked_res.stdout)["aggregates"]["unreadable_sessions"], 1)
            finally:
                os.chmod(locked_parent, 0o755)

            # Resumed session (step 0 has cache_read_tokens > 0 -> turn0_input None) & zero-model-step session
            resumed_tr = brain / "22222222-aaaa-bbbb-cccc-333333333333" / ".system_generated" / "logs" / "transcript.jsonl"
            resumed_tr.parent.mkdir(parents=True)
            resumed_tr.write_text(
                json.dumps(
                    {
                        "step_index": 0,
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "status": "DONE",
                        "created_at": "2026-11-22T10:00:00Z",
                        "model": "gemini-4-neon-high",
                        "input_tokens": 500,
                        "cache_read_tokens": 10000,
                        "output_tokens": 50,
                        "thinking": "",
                        "tool_calls": [],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            empty_tr = brain / "33333333-aaaa-bbbb-cccc-444444444444" / ".system_generated" / "logs" / "transcript.jsonl"
            empty_tr.parent.mkdir(parents=True)
            empty_tr.write_text(
                json.dumps({"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE", "created_at": "2026-11-20T10:00:00Z", "content": "hi"}) + "\n",
                encoding="utf-8",
            )

            res_brain = subprocess.run([script, "--brain-dir", str(brain), "--days", "30", "--limit", "2", "--format", "json"], capture_output=True, text=True)
            self.assertEqual(res_brain.returncode, 0, res_brain.stderr)
            brain_data = json.loads(res_brain.stdout)
            self.assertEqual(len(brain_data["sessions"]), 2)

            res_resumed = subprocess.run([script, "--transcript", str(resumed_tr), "--format", "json"], capture_output=True, text=True)
            self.assertIsNone(json.loads(res_resumed.stdout)["sessions"][0]["summary"]["turn0_input"])

            res_empty = subprocess.run([script, "--transcript", str(empty_tr), "--format", "json"], capture_output=True, text=True)
            self.assertEqual(res_empty.returncode, 0, res_empty.stderr)
            self.assertIsNone(json.loads(res_empty.stdout)["sessions"][0]["summary"]["cache_hit_pct"])

    def test_mutating_find_negative_limit_and_duplicate_read_counts(self) -> None:
        script = str(PROJECT_ROOT / "skills" / "retro" / "scripts" / "analyze_usage.py")
        with tempfile.TemporaryDirectory() as tmpdir:
            brain = Path(tmpdir) / "brain"
            brain.mkdir()

            # Negative --limit rejected on both CLI and collect_transcripts API
            neg_res = subprocess.run(
                [script, "--brain-dir", str(brain), "--limit", "-1"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(neg_res.returncode, 0, "Expected CLI to reject --limit -1")
            zero_res = subprocess.run(
                [script, "--brain-dir", str(brain), "--limit", "0"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(zero_res.returncode, 0, zero_res.stderr)
            with self.assertRaises(ValueError):
                collect_transcripts(brain, days=None, limit=-1)

            # Mutating find commands must not count as read-only serial turns
            tr_dir = brain / "44444444-aaaa-bbbb-cccc-555555555555" / ".system_generated" / "logs"
            tr_dir.mkdir(parents=True)
            tr_path = tr_dir / "transcript.jsonl"
            records = [
                {
                    "step_index": 0,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-23T10:00:00Z",
                    "model": "gemini-4-neon-high",
                    "input_tokens": 1000,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "find . -delete"}}],
                },
                {
                    "step_index": 1,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-23T10:00:01Z",
                    "model": "gemini-4-neon-high",
                    "input_tokens": 200,
                    "cache_read_tokens": 1000,
                    "output_tokens": 20,
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "find . -exec rm {} +"}}],
                },
                {
                    "step_index": 2,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-23T10:00:02Z",
                    "model": "gemini-4-neon-high",
                    "input_tokens": 200,
                    "cache_read_tokens": 1000,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": "/home/alice/repo/a.py", "StartLine": "1", "EndLine": "50"}},
                        {"name": "read_file", "args": {"Path": "/home/alice/repo/a.py", "StartLine": "25", "EndLine": "75"}},
                        {"name": "read_file", "args": {"Path": "/home/alice/repo/a.py", "StartLine": "200", "EndLine": "250"}},
                        {"name": "read_file", "args": {"Path": "/home/alice/repo/b.py", "StartLine": "1", "EndLine": "50"}},
                        {"name": "read_file", "args": {"Path": "/home/alice/repo/b.py", "StartLine": "51", "EndLine": "100"}},
                        {"name": "read_file", "args": {"Path": "/home/alice/repo/b.py", "StartLine": "101", "EndLine": "150"}},
                    ],
                },
            ]
            tr_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

            res = subprocess.run([script, "--transcript", str(tr_path), "--format", "json"], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            det = json.loads(res.stdout)["sessions"][0]["detectors"]
            self.assertEqual(det["serial_read_turns"], [])
            self.assertEqual(len(det["duplicate_reads"]), 1)
            self.assertTrue(det["duplicate_reads"][0]["path"].endswith("/a.py"))
            self.assertEqual(det["duplicate_reads"][0]["count"], 2)

            # Read-only find across two turns still counts as serial read turns
            ro_path = tr_dir / "ro.jsonl"
            ro_records = [
                {
                    "step_index": 0,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-23T10:00:00Z",
                    "model": "gemini-4-neon-high",
                    "input_tokens": 1000,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "find . -name '*.py'"}}],
                },
                {
                    "step_index": 1,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-11-23T10:00:01Z",
                    "model": "gemini-4-neon-high",
                    "input_tokens": 200,
                    "cache_read_tokens": 1000,
                    "output_tokens": 20,
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "find . -type f"}}],
                },
            ]
            ro_path.write_text("\n".join(json.dumps(r) for r in ro_records) + "\n", encoding="utf-8")
            ro_res = subprocess.run([script, "--transcript", str(ro_path), "--format", "json"], capture_output=True, text=True)
            self.assertEqual(ro_res.returncode, 0, ro_res.stderr)
            self.assertEqual(len(json.loads(ro_res.stdout)["sessions"][0]["detectors"]["serial_read_turns"]), 1)

    def test_public_shim_exports_and_retro_loader_contract(self) -> None:
        import analyze_usage
        import usage_analyzer

        self.assertEqual(analyze_usage.__all__, list(usage_analyzer.__all__))
        for symbol_name in usage_analyzer.__all__:
            self.assertTrue(hasattr(analyze_usage, symbol_name), f"Missing shim export: {symbol_name}")
        for helper_name in ("unwrap_args", "_coerce_int", "_calc_cache_hit_pct"):
            self.assertIs(getattr(analyze_usage, helper_name), getattr(usage_analyzer, helper_name))


if __name__ == "__main__":
    unittest.main()
