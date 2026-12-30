"""Pure stdlib unit and boundary tests for `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py`."""

from __future__ import annotations

import datetime
import importlib.util
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / ".agents" / "skills" / "learn-brain-sweep" / "scripts" / "scan_brain_sessions.py"


def load_scanner_module() -> Any:
    """Load `scan_brain_sessions.py` directly without modifying global sys.path."""
    spec = importlib.util.spec_from_file_location("scan_brain_sessions", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module from {SCRIPT_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_jsonl(path: Path, records: list[dict[str, Any]], trailing_raw: str = "") -> None:
    """Write JSONL records (plus optional raw trailing text) ensuring parent directories exist."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(record) for record in records]
    payload = ("\n".join(lines) + "\n") if lines else ""
    payload += trailing_raw
    path.write_text(payload, encoding="utf-8")


class TestStateSecurityDiscoveryAndCursor(unittest.TestCase):
    """T1: Surface discovery, sandbox detection, state confinement, locking, and incremental cursor."""

    def setUp(self) -> None:
        self.scanner = load_scanner_module()
        self.now_utc = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.timezone.utc)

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

    def test_state_dir_rejects_symlinks_and_enforces_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real_target = root / "real"
            real_target.mkdir()
            linked_dir = root / "linked-state"
            linked_dir.symlink_to(real_target)
            with self.assertRaises((ValueError, PermissionError)):
                self.scanner.open_state_dir(linked_dir)

            state_dir = root / "state"
            self.scanner.open_state_dir(state_dir)
            self.assertEqual(stat.S_IMODE(state_dir.stat().st_mode), 0o700)

            state = self.scanner.load_state(state_dir)
            self.assertEqual(state["schema_version"], "1")
            self.assertEqual(len(state["install_salt"]), 32)
            self.scanner.save_state_atomic(state_dir, state)
            state_file = state_dir / "state.json"
            self.assertEqual(stat.S_IMODE(state_file.stat().st_mode), 0o600)

            # Symlinked state.json rejected on load and save.
            outside_json = root / "outside.json"
            outside_json.write_text("{}", encoding="utf-8")
            state_file.unlink()
            state_file.symlink_to(outside_json)
            with self.assertRaises((ValueError, PermissionError)):
                self.scanner.load_state(state_dir)
            with self.assertRaises((ValueError, PermissionError)):
                self.scanner.save_state_atomic(state_dir, state)

            # Non-blocking flock conflict raises LockBusyError.
            state_file.unlink()
            lock_fd = self.scanner.acquire_sweep_lock(state_dir)
            try:
                with self.assertRaises(self.scanner.LockBusyError):
                    self.scanner.acquire_sweep_lock(state_dir)
            finally:
                os.close(lock_fd)

    def test_state_json_stores_no_raw_session_uuid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            self.scanner.open_state_dir(state_dir)
            state = self.scanner.load_state(state_dir)
            raw_uuid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
            key = self.scanner.hash_session_key("desktop", raw_uuid, state["install_salt"])
            self.assertTrue(key.startswith("desktop:"))
            self.assertNotIn(raw_uuid, key)
            state["sessions"][key] = {
                "last_line_index": 1,
                "byte_offset": 100,
                "head_hash": "0" * 16,
                "started_at_iso": "2026-12-28T10:00:00Z",
                "ended_at_iso": "2026-12-28T10:05:00Z",
                "status": "swept",
                "quarantine_count": 0,
                "updated_at_iso": "2026-12-30T12:00:00Z",
            }
            self.scanner.save_state_atomic(state_dir, state)
            serialized = (state_dir / "state.json").read_text(encoding="utf-8")
            self.assertNotIn(raw_uuid, serialized)


if __name__ == "__main__":
    unittest.main()
