"""State confinement, symlink rejection, lock contention, and nofollow JSON loading tests."""

from __future__ import annotations

import datetime
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from typing import Any

from .fixtures import BrainSweepTestCase, REPO_ROOT, SCRIPT_PATH, write_jsonl


class TestBrainSweepStateAndSecurity(BrainSweepTestCase):
    """State confinement, symlink rejection, lock contention, and nofollow JSON loading tests."""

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

    def test_concurrent_flock_exits_75(self) -> None:
        import argparse, io, contextlib

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "state"
            staged = root / "staged.json"
            self._write_staged(staged, [self._valid_proposal()])
            lock_fd = self.scanner.acquire_sweep_lock(state_dir)
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    rc = self.scanner.run_publish(
                        argparse.Namespace(
                            proposals_file=staged,
                            state_dir=state_dir,
                            publish_mode="local",
                            issue_repo=None,
                            allow_public_repo=False,
                            confirm_empty_blocklist=False,
                            label="enhancement",
                            max_issues_per_sweep=3,
                            max_open_issues=10,
                            repo_root=REPO_ROOT,
                            home=root / "home",
                            tracked_files=self.tracked_files,
                            now_utc=self.now_utc,
                        )
                    )
            finally:
                os.close(lock_fd)
            self.assertEqual(rc, 75)

    def test_persist_local_digest_rejects_symlink_report_before_writing_outbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "state"
            reports_dir = state_dir / "reports"
            self.scanner.open_state_dir(reports_dir)
            outside = root / "outside.md"
            outside.write_text("KEEP\n", encoding="utf-8")
            sweep_id = "20261230-120000-deadbeef"
            linked_report = reports_dir / f"{self.now_utc.date().isoformat()}-{sweep_id}.md"
            linked_report.symlink_to(outside)
            p = self._valid_proposal("sym-report")
            fp = self.scanner.compute_fingerprint(p["target_path"], p["target_anchor"], p["topic_slug"])
            with self.assertRaises(ValueError):
                self.scanner._persist_local_digest(state_dir, sweep_id, self.now_utc, [(fp, p, "body")])
            self.assertEqual(list((state_dir / "outbox").glob("*.json")), [])
            self.assertEqual(outside.read_text(encoding="utf-8"), "KEEP\n")

    def test_final_review_load_json_nofollow_fstat_and_fail_closed_callers(self) -> None:
        import contextlib, io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. _load_json_nofollow rejects FIFO, symlink, and directory without blocking.
            fifo_path = root / "pipe.json"
            os.mkfifo(fifo_path)
            with self.assertRaises(ValueError):
                self.scanner._load_json_nofollow(fifo_path)
            target = root / "real.json"
            target.write_text("{}", encoding="utf-8")
            link_path = root / "link.json"
            link_path.symlink_to(target)
            with self.assertRaises(ValueError):
                self.scanner._load_json_nofollow(link_path)
            dir_path = root / "dir.json"
            dir_path.mkdir()
            with self.assertRaises(ValueError):
                self.scanner._load_json_nofollow(dir_path)

            # 2. Corrupt/non-dict/symlink last-scan-cursors.json fails closed before writing/suppressing outbox.
            for case in ("corrupt_json", "non_dict", "symlink"):
                with self.subTest(cursors_case=case):
                    st_dir = root / f"st_cur_{case}"
                    self.scanner.open_state_dir(st_dir)
                    cur_path = st_dir / "last-scan-cursors.json"
                    if case == "corrupt_json":
                        cur_path.write_text("{bad", encoding="utf-8")
                        cur_path.chmod(0o600)
                    elif case == "non_dict":
                        cur_path.write_text("[]", encoding="utf-8")
                        cur_path.chmod(0o600)
                    else:
                        ext = root / f"ext_cur_{case}.json"
                        ext.write_text("{}", encoding="utf-8")
                        cur_path.symlink_to(ext)
                    staged = root / f"staged_cur_{case}.json"
                    self._write_staged(
                        staged,
                        [self._valid_proposal("cursor-fail-closed")],
                        "20261230-123100-00000021",
                        ["desktop:" + "8" * 64],
                    )
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        rc = self.scanner.run_publish(
                            self._pub_ns(staged, st_dir, root / "r", root / "h", publish_mode="local")
                        )
                    self.assertEqual(rc, 1)
                    self.assertIn("held back: ephemeral_cursors_error", buf.getvalue())
                    ob_dir = st_dir / "outbox"
                    self.assertEqual(list(ob_dir.glob("*.json")) if ob_dir.exists() else [], [])

            # 3. Symlinked outbox/ raises ValueError in _find_pending_outbox_count.
            st_sym_ob = root / "st_sym_ob"
            self.scanner.open_state_dir(st_sym_ob)
            ext_ob = root / "ext_ob"
            ext_ob.mkdir()
            (st_sym_ob / "outbox").symlink_to(ext_ob)
            with self.assertRaises(ValueError):
                self.scanner._find_pending_outbox_count(st_sym_ob)

            # 4. Corrupt/symlink outbox/*.json blocks Clean sweep, local cursor advance, and blocklist unlink.
            for case in ("corrupt_json", "symlink"):
                with self.subTest(outbox_case=case):
                    st_ob = root / f"st_ob_{case}"
                    brain = root / f"brain_{case}"
                    brain.mkdir()
                    self.scanner.open_state_dir(st_ob / "outbox")
                    bad_file = st_ob / "outbox" / "broken.json"
                    if case == "corrupt_json":
                        bad_file.write_text("{corrupt", encoding="utf-8")
                        bad_file.chmod(0o600)
                    else:
                        ext_f = root / f"ext_ob_{case}.json"
                        ext_f.write_text("{}", encoding="utf-8")
                        bad_file.symlink_to(ext_f)
                    self.assertGreaterEqual(self.scanner._find_pending_outbox_count(st_ob), 1)
                    bl_path = st_ob / "last-scan-blocklist.json"
                    self.scanner.save_json_atomic(bl_path, {"terms": ["keep-this-slug"]})
                    scan_buf = io.StringIO()
                    with contextlib.redirect_stdout(scan_buf):
                        self.scanner.run_scan(self._scan_ns([brain], st_ob, REPO_ROOT, root / "h"))
                    self.assertFalse(scan_buf.getvalue().startswith("Clean sweep"))
                    self.assertTrue(bl_path.exists())

                    sess_key = "desktop:" + "a" * 64
                    self.scanner.save_json_atomic(
                        st_ob / "last-scan-cursors.json",
                        {
                            sess_key: {
                                "last_line_index": 1,
                                "byte_offset": 10,
                                "head_len": 10,
                                "head_hash": "a" * 16,
                                "started_at_iso": "2026-12-30T09:00:00Z",
                                "ended_at_iso": "2026-12-30T09:01:00Z",
                                "status": "swept",
                                "quarantine_count": 0,
                                "updated_at_iso": "2026-12-30T10:00:00Z",
                            }
                        },
                    )
                    staged = root / f"staged_ob_{case}.json"
                    self._write_staged(staged, [], "20261230-123200-00000022", [sess_key])
                    pub_buf = io.StringIO()
                    with contextlib.redirect_stdout(pub_buf):
                        rc_loc = self.scanner.run_publish(
                            self._pub_ns(staged, st_ob, root / "r", root / "h", publish_mode="local")
                        )
                    self.assertEqual(rc_loc, 1)
                    self.assertIn("held back: outbox_state_error", pub_buf.getvalue())
                    self.assertNotIn(sess_key, self.scanner.load_state(st_ob)["sessions"])
                    self.assertTrue(bl_path.exists())

            # 5. local mode must NOT write digest or overwrite corrupt *-local.json when outbox has errors.
            st_loc_ord = root / "st_loc_ord"
            self.scanner.open_state_dir(st_loc_ord / "outbox")
            loc_prop = self._valid_proposal("local-order-corrupt")
            loc_fp = self.scanner.compute_fingerprint(
                loc_prop["target_path"], loc_prop["target_anchor"], loc_prop["topic_slug"]
            )
            loc_ob = st_loc_ord / "outbox" / self.scanner._outbox_filename(loc_fp, "local")
            loc_ob.write_text("{corrupt-local", encoding="utf-8")
            loc_ob.chmod(0o600)
            staged_loc = root / "staged_loc_ord.json"
            self._write_staged(staged_loc, [loc_prop], "20261230-123250-00000024", ["desktop:" + "9" * 64])
            loc_buf = io.StringIO()
            with contextlib.redirect_stdout(loc_buf):
                rc_loc_ord = self.scanner.run_publish(
                    self._pub_ns(staged_loc, st_loc_ord, root / "r", root / "h", publish_mode="local")
                )
            self.assertEqual(rc_loc_ord, 1)
            self.assertIn("held back: outbox_state_error", loc_buf.getvalue())
            self.assertEqual(loc_ob.read_text(encoding="utf-8"), "{corrupt-local")
            reports_loc = st_loc_ord / "reports"
            self.assertEqual(list(reports_loc.glob("*.md")) if reports_loc.exists() else [], [])

            # 6. Unreadable outbox/ (chmod 000) must fail closed in _inspect_outbox() (skip as root).
            if os.geteuid() != 0:
                st_unr_ob = root / "st_unr_ob"
                unr_ob = st_unr_ob / "outbox"
                self.scanner.open_state_dir(unr_ob)
                unr_ob.chmod(0o000)
                try:
                    pending_u, errors_u = self.scanner._inspect_outbox(st_unr_ob)
                    self.assertEqual(pending_u, 0)
                    self.assertGreaterEqual(errors_u, 1)
                    self.assertGreaterEqual(self.scanner._find_pending_outbox_count(st_unr_ob), 1)
                finally:
                    unr_ob.chmod(0o700)

            # 7. github-issue mode refuses to overwrite existing corrupt same-fp outbox record.
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            self._make_fake_gh(bin_dir, cfg, log)
            st_same = root / "st_same_corrupt"
            self.scanner.open_state_dir(st_same / "outbox")
            prop = self._valid_proposal("same-fp-corrupt")
            fp = self.scanner.compute_fingerprint(prop["target_path"], prop["target_anchor"], prop["topic_slug"])
            ob_name = self.scanner._outbox_filename(fp, "repo:octo/repo-a")
            ob_path = st_same / "outbox" / ob_name
            ob_path.write_text("{broken-same-fp", encoding="utf-8")
            ob_path.chmod(0o600)
            staged_same = root / "staged_same.json"
            self._write_staged(staged_same, [prop], "20261230-123300-00000023", ["desktop:" + "b" * 64])
            cfg.write_text(json.dumps({"counter_file": str(root / "cs"), "issues": []}), encoding="utf-8")
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                out_same = io.StringIO()
                with contextlib.redirect_stdout(out_same):
                    rc_same = self.scanner.run_publish(self._pub_ns(staged_same, st_same, root / "r", root / "h"))
                self.assertEqual(rc_same, 1)
                self.assertIn("held back: outbox_state_error", out_same.getvalue())
                self.assertEqual(ob_path.read_text(encoding="utf-8"), "{broken-same-fp")
                self.assertEqual([a for a in self._gh_calls(log) if a[:2] == ["issue", "create"]], [])
            finally:
                os.environ["PATH"] = old_path


if __name__ == "__main__":
    unittest.main()
