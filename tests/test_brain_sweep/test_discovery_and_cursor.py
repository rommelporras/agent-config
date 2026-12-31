"""Surface discovery, sandbox detection, incremental cursor, and CLI path parsing tests."""

from __future__ import annotations

import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from .fixtures import BrainSweepTestCase, REPO_ROOT, SCRIPT_PATH, write_jsonl


class TestBrainSweepDiscoveryAndCursor(BrainSweepTestCase):
    """Surface discovery, sandbox detection, incremental cursor, and CLI path parsing tests."""

    def test_enoent_surface_ignored_and_eacces_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            home.mkdir()
            missing_dir = root / "missing-brain"
            denied_dir = root / "denied-brain"
            denied_dir.mkdir()
            if os.geteuid() != 0:
                denied_dir.chmod(0o000)
            try:
                result = self.scanner.discover_surfaces([missing_dir, denied_dir], {}, home)
            finally:
                if os.geteuid() != 0:
                    denied_dir.chmod(0o755)
            self.assertIn(str(missing_dir), result["missing_surfaces"])
            if os.geteuid() != 0:
                self.assertIn(str(denied_dir), result["unreadable_surfaces"])
            else:
                self.assertEqual(result["unreadable_surfaces"], [])
            self.assertEqual(result["surfaces"], [])

    def test_sandbox_suspected_on_single_dir_or_hidden_cli_brain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            desktop_brain = home / ".gemini" / "antigravity" / "brain"
            (desktop_brain / "11111111-1111-1111-1111-111111111111").mkdir(parents=True)
            res_single = self.scanner.discover_surfaces(None, {}, home)
            self.assertTrue(res_single["sandbox_suspected"])
            self.assertTrue(res_single["sandbox_reasons"])

            # Add second Desktop dir, plus antigravity-cli without brain/ -> still suspected.
            (desktop_brain / "22222222-2222-2222-2222-222222222222").mkdir(parents=True)
            cli_root = home / ".gemini" / "antigravity-cli"
            cli_root.mkdir(parents=True)
            res_hidden_cli = self.scanner.discover_surfaces(None, {}, home)
            self.assertTrue(res_hidden_cli["sandbox_suspected"])
            self.assertTrue(any("antigravity-cli" in reason for reason in res_hidden_cli["sandbox_reasons"]))

            # Make CLI brain visible -> sandbox no longer suspected.
            (cli_root / "brain").mkdir(parents=True)
            res_clean = self.scanner.discover_surfaces(None, {}, home)
            self.assertFalse(res_clean["sandbox_suspected"])
            self.assertEqual(res_clean["sandbox_reasons"], [])

    def test_live_session_skipped_and_touched_old_file_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            live_tx = root / "live" / ".system_generated" / "logs" / "transcript.jsonl"
            write_jsonl(
                live_tx,
                [{"type": "USER_INPUT", "created_at": "2026-12-30T11:55:00Z", "content": "hi"}],
            )
            recent_ts = (self.now_utc - datetime.timedelta(minutes=5)).timestamp()
            os.utime(live_tx, (recent_ts, recent_ts))

            records, cursor = self.scanner.read_incremental_transcript(
                live_tx, None, min_age_minutes=15, days=30, now_utc=self.now_utc
            )
            self.assertEqual(records, [])
            self.assertIsNone(cursor)

            old_tx = root / "old" / ".system_generated" / "logs" / "transcript.jsonl"
            write_jsonl(
                old_tx,
                [{"type": "USER_INPUT", "created_at": "2026-10-01T10:00:00Z", "content": "old"}],
            )
            # Touch mtime to look recent (1 hour ago), ended_at stays > 30 days old.
            one_hour_ago = (self.now_utc - datetime.timedelta(hours=1)).timestamp()
            os.utime(old_tx, (one_hour_ago, one_hour_ago))

            records_old, cursor_old = self.scanner.read_incremental_transcript(
                old_tx, None, min_age_minutes=15, days=30, now_utc=self.now_utc
            )
            self.assertEqual(records_old, [])
            self.assertIsNone(cursor_old)

    def test_incremental_cursor_resumes_and_resets_on_truncate_or_head_hash_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tx = Path(tmp) / "sess" / ".system_generated" / "logs" / "transcript.jsonl"
            rec1 = {"type": "USER_INPUT", "created_at": "2026-12-28T10:00:00Z", "content": "first"}
            rec2 = {"type": "PLANNER_RESPONSE", "created_at": "2026-12-28T10:01:00Z", "content": "reply"}
            write_jsonl(tx, [rec1], trailing_raw='{"type":"GENERIC","incomplete":')
            stale_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()
            os.utime(tx, (stale_ts, stale_ts))

            records_initial, cursor1 = self.scanner.read_incremental_transcript(
                tx, None, min_age_minutes=15, days=30, now_utc=self.now_utc
            )
            self.assertEqual(len(records_initial), 1)
            assert cursor1 is not None
            self.assertEqual(cursor1["last_line_index"], 1)
            self.assertEqual(cursor1["byte_offset"], len((json.dumps(rec1) + "\n").encode("utf-8")))

            # Rewrite with valid trailing line + rec2 -> resume reads only rec2.
            write_jsonl(tx, [rec1, rec2])
            os.utime(tx, (stale_ts, stale_ts))
            records_resumed, cursor2 = self.scanner.read_incremental_transcript(
                tx, cursor1, min_age_minutes=15, days=30, now_utc=self.now_utc
            )
            self.assertEqual(records_resumed, [rec2])
            assert cursor2 is not None
            self.assertEqual(cursor2["last_line_index"], 2)

            # Truncate file -> cursor resets to 0 and reads new record from start.
            rec_trunc = {"type": "USER_INPUT", "created_at": "2026-12-28T11:00:00Z", "content": "short"}
            write_jsonl(tx, [rec_trunc])
            os.utime(tx, (stale_ts, stale_ts))
            records_trunc, cursor_trunc = self.scanner.read_incremental_transcript(
                tx, cursor2, min_age_minutes=15, days=30, now_utc=self.now_utc
            )
            self.assertEqual(records_trunc, [rec_trunc])
            assert cursor_trunc is not None
            self.assertEqual(cursor_trunc["last_line_index"], 1)

            # Mutate first bytes while keeping size >= previous offset -> head_hash mismatch resets cursor.
            rec_mod1 = {"type": "USER_INPUT", "created_at": "2026-12-28T10:00:00Z", "content": "MODIFIED"}
            rec_mod2 = {"type": "PLANNER_RESPONSE", "created_at": "2026-12-28T10:02:00Z", "content": "longer reply"}
            write_jsonl(tx, [rec_mod1, rec_mod2])
            os.utime(tx, (stale_ts, stale_ts))
            records_mod, cursor_mod = self.scanner.read_incremental_transcript(
                tx, cursor_trunc, min_age_minutes=15, days=30, now_utc=self.now_utc
            )
            self.assertEqual(records_mod, [rec_mod1, rec_mod2])
            assert cursor_mod is not None
            self.assertEqual(cursor_mod["last_line_index"], 2)

    def test_scan_persists_install_salt_and_preserves_resumed_session_state(self) -> None:
        import argparse
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            brain = home / ".gemini" / "antigravity" / "brain"
            fake_repo = root / "agent-config"
            fake_repo.mkdir()
            state_dir = root / "state"
            old_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()

            # 1. Applied learning_proposal.md session must STAY suppressed after cursor advance.
            s1 = brain / "11111111-1111-1111-1111-111111111111"
            (s1 / "learning_proposal.md").parent.mkdir(parents=True)
            (s1 / "learning_proposal.md").write_text("# Proposal\n", encoding="utf-8")
            tx1 = s1 / ".system_generated" / "logs" / "transcript.jsonl"
            rec_init: list[dict[str, Any]] = [
                {"type": "USER_INPUT", "created_at": "2026-12-28T10:00:00Z", "content": "apply it"},
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-28T10:01:00Z",
                    "model": "m",
                    "tool_calls": [{"name": "write_file", "args": {"Path": str(s1 / "learning_proposal.md")}}],
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-28T10:02:00Z",
                    "model": "m",
                    "tool_calls": [{"name": "edit_file", "args": {"Path": str(fake_repo / "shared/AGENTS.md")}}],
                },
            ]
            write_jsonl(tx1, rec_init)
            os.utime(tx1, (old_ts, old_ts))

            # 2. Second desktop session so sandbox_suspected stays False.
            s2 = brain / "22222222-2222-2222-2222-222222222222"
            tx2 = s2 / ".system_generated" / "logs" / "transcript.jsonl"
            write_jsonl(tx2, [{"type": "USER_INPUT", "created_at": "2026-12-28T10:00:00Z", "content": "hi"}])
            os.utime(tx2, (old_ts, old_ts))

            scan_ns = argparse.Namespace(
                brain_dir=[brain],
                state_dir=state_dir,
                days=30,
                min_age_minutes=15,
                max_flagged_sessions=10,
                repo_root=fake_repo,
                home=home,
                now_utc=self.now_utc,
            )
            buf1 = io.StringIO()
            with contextlib.redirect_stdout(buf1):
                self.assertEqual(self.scanner.run_scan(scan_ns), 0)
            self.assertTrue((state_dir / "state.json").is_file())
            salt1 = self.scanner.load_state(state_dir)["install_salt"]
            self.assertIn("Clean sweep", buf1.getvalue())

            # Save cursor for s1 as if previously swept, then run scan again with 0 new lines.
            st = self.scanner.load_state(state_dir)
            k1 = self.scanner.hash_session_key("desktop", s1.name, salt1)
            _, cur1 = self.scanner.read_incremental_transcript(tx1, None, 15, 30, self.now_utc)
            assert cur1 is not None
            st["sessions"][k1] = cur1
            self.scanner.save_state_atomic(state_dir, st)

            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                self.assertEqual(self.scanner.run_scan(scan_ns), 0)
            self.assertEqual(self.scanner.load_state(state_dir)["install_salt"], salt1)
            self.assertIn("Clean sweep", buf2.getvalue())

            # 3. EACCES surface must NOT print "Clean sweep".
            denied = root / "denied"
            denied.mkdir()
            if os.geteuid() != 0:
                denied.chmod(0o000)
                try:
                    buf3 = io.StringIO()
                    ns_denied = argparse.Namespace(**{**vars(scan_ns), "brain_dir": [brain, denied]})
                    with contextlib.redirect_stdout(buf3):
                        self.assertEqual(self.scanner.run_scan(ns_denied), 0)
                    self.assertNotIn("Clean sweep", buf3.getvalue())
                    self.assertIn("unreadable_surfaces", buf3.getvalue())
                finally:
                    denied.chmod(0o755)

    def test_important_3_already_swept_session_not_reflagged_until_new_records(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brain = root / "antigravity" / "brain"
            state_dir = root / "state"
            old_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()
            s1_tx = brain / "11111111-0000-0000-0000-000000000001" / ".system_generated" / "logs" / "transcript.jsonl"
            s1_recs: list[dict[str, Any]] = [
                {"type": "USER_INPUT", "created_at": "2026-12-30T09:00:00Z", "content": "always run full tests"},
                {"type": "PLANNER_RESPONSE", "created_at": "2026-12-30T09:01:00Z", "tool_calls": []},
                {"type": "USER_INPUT", "created_at": "2026-12-30T09:02:00Z", "content": "always run full tests in all repos"},
            ]
            self._write_jsonl(s1_tx, s1_recs, old_ts)

            # Scan 1 flags S1.
            buf1 = io.StringIO()
            with contextlib.redirect_stdout(buf1):
                self.scanner.run_scan(self._scan_ns([brain], state_dir, REPO_ROOT, root / "h"))
            data1 = json.loads(buf1.getvalue())
            self.assertEqual(data1["flagged_count"], 1)
            s1_key = data1["flagged_sessions"][0]["session_key"]

            # Local publish persists S1 cursor.
            staged = root / "staged.json"
            self._write_staged(staged, [self._valid_proposal("swept-once")], "20261230-120000-00000004", [s1_key])
            with contextlib.redirect_stdout(io.StringIO()):
                rc_p = self.scanner.run_publish(
                    self._pub_ns(staged, state_dir, REPO_ROOT, root / "h", publish_mode="local")
                )
            self.assertEqual(rc_p, 0)

            # Scan 2 with zero new lines returns Clean sweep.
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                self.scanner.run_scan(self._scan_ns([brain], state_dir, REPO_ROOT, root / "h"))
            self.assertTrue(buf2.getvalue().startswith("Clean sweep"))

            # Adding S2 with same passive signal class hits >=2 recurrence via swept S1 and flags ONLY S2.
            err_recs: list[dict[str, Any]] = [
                {"type": "USER_INPUT", "created_at": "2026-12-30T09:00:00Z", "content": "fix build"},
                {"type": "RUN_COMMAND", "status": "ERROR", "created_at": "2026-12-30T09:01:00Z", "content": "fail 1"},
                {"type": "RUN_COMMAND", "status": "ERROR", "created_at": "2026-12-30T09:02:00Z", "content": "fail 2"},
            ]
            self._write_jsonl(s1_tx, s1_recs + err_recs[1:], old_ts)
            # First rescan & publish updated S1 with repeated_error so S1 is already swept again.
            with contextlib.redirect_stdout(io.StringIO()):
                self.scanner.run_scan(self._scan_ns([brain], state_dir, REPO_ROOT, root / "h"))
            with contextlib.redirect_stdout(io.StringIO()):
                self.scanner.run_publish(self._pub_ns(staged, state_dir, REPO_ROOT, root / "h", publish_mode="local"))

            s2_tx = brain / "11111111-0000-0000-0000-000000000002" / ".system_generated" / "logs" / "transcript.jsonl"
            self._write_jsonl(s2_tx, err_recs, old_ts)
            buf3 = io.StringIO()
            with contextlib.redirect_stdout(buf3):
                self.scanner.run_scan(self._scan_ns([brain], state_dir, REPO_ROOT, root / "h"))
            data3 = json.loads(buf3.getvalue())
            self.assertEqual(data3["flagged_count"], 1)
            self.assertNotEqual(data3["flagged_sessions"][0]["session_key"], s1_key)

    def test_important_4_eacces_session_subdir_and_read_all_records_counted(self) -> None:
        import contextlib
        import io
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brain = root / "antigravity" / "brain"
            state_dir = root / "state"
            old_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()

            # A. Mid-scan PermissionError in _read_all_records on resumed session.
            s1_tx = brain / "22222222-0000-0000-0000-000000000001" / ".system_generated" / "logs" / "transcript.jsonl"
            self._write_jsonl(
                s1_tx,
                [
                    {"type": "USER_INPUT", "created_at": "2026-12-30T09:00:00Z", "content": "hello"},
                    {"type": "USER_INPUT", "created_at": "2026-12-30T09:01:00Z", "content": "always check"},
                ],
                old_ts,
            )
            with contextlib.redirect_stdout(io.StringIO()):
                self.scanner.run_scan(self._scan_ns([brain], state_dir, REPO_ROOT, root / "h"))
            st = self.scanner.load_state(state_dir)
            s1_key = self.scanner.hash_session_key("desktop", "22222222-0000-0000-0000-000000000001", st["install_salt"])
            st["sessions"][s1_key] = {
                "last_line_index": 1,
                "byte_offset": 10,
                "head_len": 10,
                "head_hash": "0" * 16,
                "started_at_iso": "2026-12-30T09:00:00Z",
                "ended_at_iso": "2026-12-30T09:01:00Z",
                "status": "swept",
                "quarantine_count": 0,
                "updated_at_iso": "2026-12-30T10:00:00Z",
            }
            self.scanner.save_state_atomic(state_dir, st)

            buf = io.StringIO()
            with (
                mock.patch("brain_sweep.scanner._read_all_records", side_effect=PermissionError("denied")),
                contextlib.redirect_stdout(buf),
            ):
                rc = self.scanner.run_scan(self._scan_ns([brain], state_dir, REPO_ROOT, root / "h"))
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["unreadable_sessions"], 1)

            # B. chmod 000 on session .system_generated subdir (skip when running as root).
            if os.geteuid() != 0:
                s2_sys = brain / "22222222-0000-0000-0000-000000000002" / ".system_generated"
                (s2_sys / "logs").mkdir(parents=True)
                s2_sys.chmod(0o000)
                try:
                    buf_b = io.StringIO()
                    with contextlib.redirect_stdout(buf_b):
                        rc_b = self.scanner.run_scan(self._scan_ns([brain], state_dir, REPO_ROOT, root / "h"))
                    self.assertEqual(rc_b, 0)
                    payload_b = json.loads(buf_b.getvalue())
                    self.assertGreaterEqual(payload_b["unreadable_sessions"], 1)
                finally:
                    s2_sys.chmod(0o700)

    def test_cli_subprocess_blank_repo_root_from_tmp(self) -> None:
        import subprocess
        import sys

        parsed = self.scanner.build_parser().parse_args(
            ["scan", "--brain-dir", "/tmp/example", "--repo-root", ""]
        )
        self.assertIsNone(parsed.repo_root)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brain_dir = root / "brain"
            state_dir = root / "state"
            brain_dir.mkdir()
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "scan",
                    "--brain-dir",
                    str(brain_dir),
                    "--state-dir",
                    str(state_dir),
                    "--repo-root",
                    "",
                ],
                cwd="/tmp",
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, msg=completed.stderr)
            self.assertIn("Clean sweep — 0 root sessions checked", completed.stdout)


if __name__ == "__main__":
    unittest.main()
