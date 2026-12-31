"""Two-strike quarantine, retry sanitization, repo scoping, and batch dedup guard tests."""

from __future__ import annotations

import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from .fixtures import REPO_ROOT, BrainSweepTestCase


class TestBrainSweepQuarantineAndRetryGuards(BrainSweepTestCase):
    """Two-strike quarantine, retry sanitization, repo scoping, and batch dedup guard tests."""

    def test_two_strike_quarantine_transitions_to_skipped_unsanitizable(self) -> None:
        import argparse
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "state"
            sess_key = "desktop:" + "c" * 64
            staged = root / "staged.json"
            bad_email = "leak" + "@" + "example.test"
            self._write_staged(staged, [self._valid_proposal(pattern_summary=f"Seen {bad_email} here")], sessions=[sess_key])

            ns = argparse.Namespace(
                proposals_file=staged,
                state_dir=state_dir,
                publish_mode="local",
                issue_repo=None,
                allow_public_repo=False,
                confirm_empty_blocklist=False,
                label="enhancement",
                max_issues_per_sweep=3,
                max_open_issues=10,
                repo_root=root / "empty-repo",
                home=root / "home",
                tracked_files=self.tracked_files,
                now_utc=self.now_utc,
            )
            buf1 = io.StringIO()
            with contextlib.redirect_stdout(buf1):
                self.scanner.run_publish(ns)
            st1 = self.scanner.load_state(state_dir)
            self.assertEqual(st1["sessions"][sess_key]["quarantine_count"], 1)
            self.assertNotEqual(st1["sessions"][sess_key]["status"], "skipped_unsanitizable")
            self.assertNotIn(bad_email, buf1.getvalue())

            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                self.scanner.run_publish(ns)
            st2 = self.scanner.load_state(state_dir)
            self.assertEqual(st2["sessions"][sess_key]["quarantine_count"], 2)
            self.assertEqual(st2["sessions"][sess_key]["status"], "skipped_unsanitizable")
            self.assertNotIn(bad_email, (state_dir / "state.json").read_text())


    def test_critical_1_retry_sanitization_failure_quarantines_and_keeps_blocklist(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            self._make_fake_gh(bin_dir, cfg, log)
            state_dir = root / "state"
            sess_key = "desktop:" + "a" * 64
            prop = self._valid_proposal(
                "retry-slug-leak",
                pattern_summary="Repeated failures occurred inside secret-phoenix-app workflow.",
            )
            staged_1 = root / "staged_1.json"
            staged_empty = root / "staged_empty.json"
            self._write_staged(staged_1, [prop], "20261230-120000-00000001", [sess_key])
            self._write_staged(staged_empty, [], "20261230-120500-00000002", [sess_key])

            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                # Run 1 queues pending_publish and fails HTTP 500.
                cfg.write_text(json.dumps({"counter_file": str(root / "c1"), "issues": [], "fail_on_create": 1}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    rc1 = self.scanner.run_publish(self._pub_ns(staged_1, state_dir, root / "r", root / "h"))
                self.assertNotEqual(rc1, 0)

                # Run 2 has ephemeral blocklist containing secret-phoenix-app.
                bl_path = state_dir / "last-scan-blocklist.json"
                self.scanner.save_json_atomic(bl_path, {"terms": ["secret-phoenix-app"]})
                cfg.write_text(json.dumps({"counter_file": str(root / "c2"), "issues": []}), encoding="utf-8")
                out2 = io.StringIO()
                with contextlib.redirect_stdout(out2):
                    self.scanner.run_publish(self._pub_ns(staged_empty, state_dir, root / "r", root / "h"))
                self.assertIn("held back: blocklist_term", out2.getvalue())

                ob_files = list((state_dir / "outbox").glob("*.json"))
                self.assertEqual(len(ob_files), 1)
                self.assertEqual(json.loads(ob_files[0].read_text())["status"], "rejected_retry")
                self.assertEqual(self.scanner.load_state(state_dir)["sessions"][sess_key]["quarantine_count"], 1)
                self.assertTrue(bl_path.exists())

                # Run 3 must NOT publish the held-back item even after blocklist disappears.
                bl_path.unlink(missing_ok=True)
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_empty, state_dir, root / "r", root / "h"))
                self.assertFalse(any(a[:2] == ["issue", "create"] for a in self._gh_calls(log)))
            finally:
                os.environ["PATH"] = old_path


    def test_important_5_outbox_repo_scoping_nondict_guard_and_batch_dedup(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            self._make_fake_gh(bin_dir, cfg, log)
            state_dir = root / "state"
            prop = self._valid_proposal("scoped-outbox")
            staged = root / "staged.json"
            self._write_staged(staged, [prop], "20261230-120000-00000005", ["desktop:" + "c" * 64])
            staged_empty = root / "staged_empty.json"
            self._write_staged(staged_empty, [], "20261230-120500-00000006", ["desktop:" + "d" * 64])

            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                # 1. octo/repo-a fails HTTP 500 -> pending_publish; keep blocklist file.
                bl_path = state_dir / "last-scan-blocklist.json"
                cfg.write_text(json.dumps({"counter_file": str(root / "c1"), "issues": [], "fail_on_create": 1}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_a = self.scanner.run_publish(self._pub_ns(staged, state_dir, root / "r", root / "h", issue_repo="octo/repo-a"))
                self.assertNotEqual(rc_a, 0)
                self.scanner.save_json_atomic(bl_path, {"terms": ["acme-internal"]})

                # 2. Publishing same fp to octo/repo-b and local must NOT overwrite repo-a outbox or delete blocklist.
                cfg.write_text(json.dumps({"counter_file": str(root / "c2"), "issues": []}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged, state_dir, root / "r", root / "h", issue_repo="octo/repo-b"))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged, state_dir, root / "r", root / "h", publish_mode="local"))
                self.assertTrue(bl_path.exists())

                # 3. Non-dict JSON in outbox must not crash valid sibling retry, and must fail closed.
                corrupt_list = state_dir / "outbox" / "corrupt-list.json"
                corrupt_list.write_text("[]", encoding="utf-8")

                # 4. Retry octo/repo-a creates the queued issue, while corrupt sibling fails closed.
                cfg.write_text(json.dumps({"counter_file": str(root / "c3"), "issues": []}), encoding="utf-8")
                log.write_text("", encoding="utf-8")
                out_retry = io.StringIO()
                with contextlib.redirect_stdout(out_retry):
                    rc_retry = self.scanner.run_publish(self._pub_ns(staged_empty, state_dir, root / "r", root / "h", issue_repo="octo/repo-a"))
                self.assertEqual(rc_retry, 1)
                self.assertIn("held back: outbox_state_error", out_retry.getvalue())
                self.assertTrue(bl_path.exists())
                create_calls = [a for a in self._gh_calls(log) if a[:2] == ["issue", "create"]]
                self.assertEqual(len(create_calls), 1)
                self.assertIn("octo/repo-a", create_calls[0])

                # Once corrupt outbox file is removed, subsequent retry succeeds cleanly.
                corrupt_list.unlink()
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_clean = self.scanner.run_publish(self._pub_ns(staged_empty, state_dir, root / "r", root / "h", issue_repo="octo/repo-a"))
                self.assertEqual(rc_clean, 0)

                # 5. Duplicate fp entries in one batch create only 1 issue.
                state_dup = root / "state_dup"
                staged_dup = root / "staged_dup.json"
                self._write_staged(staged_dup, [prop, dict(prop)], "20261230-121000-00000007", ["desktop:" + "e" * 64])
                cfg.write_text(json.dumps({"counter_file": str(root / "c4"), "issues": []}), encoding="utf-8")
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_dup, state_dup, root / "r", root / "h", issue_repo="octo/repo-a"))
                self.assertEqual(len([a for a in self._gh_calls(log) if a[:2] == ["issue", "create"]]), 1)
            finally:
                os.environ["PATH"] = old_path


    def test_final_review_duplicate_contributing_sessions_quarantines_once(self) -> None:
        import contextlib
        import io

        sess_key = "desktop:" + "7" * 64
        state: dict[str, Any] = {"sessions": {}}
        self.scanner._quarantine_sessions(state, [sess_key, sess_key], self.now_utc)
        self.assertEqual(state["sessions"][sess_key]["quarantine_count"], 1)
        self.assertEqual(state["sessions"][sess_key]["status"], "swept")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "state"
            staged = root / "staged.json"
            self.scanner.open_state_dir(state_dir)
            self.scanner.save_json_atomic(state_dir / "last-scan-blocklist.json", {"terms": ["secret-orchid-svc"]})
            bad_prop = self._valid_proposal(
                "dup-quarantine",
                pattern_summary="Repeated secret-orchid-svc failures occurred during tests.",
            )
            self._write_staged(staged, [bad_prop], "20261230-123000-00000020", [sess_key, sess_key])
            with contextlib.redirect_stdout(io.StringIO()):
                rc = self.scanner.run_publish(
                    self._pub_ns(staged, state_dir, root / "r", root / "h", publish_mode="local")
                )
            self.assertEqual(rc, 0)
            entry = self.scanner.load_state(state_dir)["sessions"][sess_key]
            self.assertEqual(entry["quarantine_count"], 1)
            self.assertNotEqual(entry["status"], "skipped_unsanitizable")


    def test_final_review_retry_shape_blocklist_union_empty_sessions_and_zero_max_flagged(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            self._make_fake_gh(bin_dir, cfg, log)
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                # 1. Retry proposal shape rejects non-string surfaces_seen and blind_verifier != PASS.
                st_shape = root / "st_shape"
                self.scanner.open_state_dir(st_shape / "outbox")
                bad_surfaces = self._valid_proposal("bad-surfaces", surfaces_seen=[123])
                bad_verifier = self._valid_proposal("bad-verifier", blind_verifier="PENDING")
                for idx, prop in enumerate((bad_surfaces, bad_verifier)):
                    fp = self.scanner.compute_fingerprint(prop["target_path"], prop["target_anchor"], prop["topic_slug"])
                    self.scanner.save_json_atomic(
                        st_shape / "outbox" / self.scanner._outbox_filename(fp, "repo:octo/repo-a"),
                        {
                            "fingerprint": fp,
                            "sweep_id": f"20261230-12400{idx}-0000003{idx}",
                            "issue_repo": "octo/repo-a",
                            "contributing_sessions": ["desktop:" + "c" * 64],
                            "proposal": prop,
                            "body": "placeholder",
                            "status": "pending_publish",
                            "updated_at_iso": "2026-12-30T12:00:00Z",
                        },
                    )
                staged_empty = root / "staged_empty.json"
                self._write_staged(staged_empty, [], "20261230-124100-00000032", ["desktop:" + "d" * 64])
                cfg.write_text(json.dumps({"counter_file": str(root / "c_shape"), "issues": []}), encoding="utf-8")
                buf_shape = io.StringIO()
                with contextlib.redirect_stdout(buf_shape):
                    rc_shape = self.scanner.run_publish(self._pub_ns(staged_empty, st_shape, root / "r", root / "h"))
                self.assertEqual(rc_shape, 0)
                self.assertEqual(buf_shape.getvalue().count("held back: schema_validation"), 2)
                for ob_file in (st_shape / "outbox").glob("*.json"):
                    self.assertEqual(json.loads(ob_file.read_text(encoding="utf-8"))["status"], "rejected_retry")

                # 2. run_scan unions prior blocklist terms when pending_outbox > 0 and preserves corrupt blocklist.
                brain_u = root / "brain_union"
                old_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()
                self._write_jsonl(
                    brain_u / "66666666-0000-0000-0000-000000000001" / ".system_generated" / "logs" / "transcript.jsonl",
                    [
                        {"type": "USER_INPUT", "created_at": "2026-12-30T09:00:00Z", "content": "read file"},
                        {
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-12-30T09:01:00Z",
                            "tool_calls": [{"name": "read_file", "args": {"Path": "/work/newer-client-slug/app.py"}}],
                        },
                    ],
                    old_ts,
                )
                st_u = root / "st_union"
                self.scanner.open_state_dir(st_u / "outbox")
                p_u = self._valid_proposal("union-pending")
                fp_u = self.scanner.compute_fingerprint(p_u["target_path"], p_u["target_anchor"], p_u["topic_slug"])
                self.scanner.save_json_atomic(
                    st_u / "outbox" / self.scanner._outbox_filename(fp_u, "repo:octo/repo-a"),
                    {
                        "fingerprint": fp_u,
                        "sweep_id": "20261230-124200-00000033",
                        "issue_repo": "octo/repo-a",
                        "contributing_sessions": [],
                        "proposal": p_u,
                        "body": "body",
                        "status": "pending_publish",
                        "updated_at_iso": "2026-12-30T12:00:00Z",
                    },
                )
                bl_u = st_u / "last-scan-blocklist.json"
                self.scanner.save_json_atomic(bl_u, {"terms": ["legacy-client-slug"]})
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_scan(self._scan_ns([brain_u], st_u, REPO_ROOT, root / "h"))
                terms_u = set(json.loads(bl_u.read_text(encoding="utf-8"))["terms"])
                self.assertIn("legacy-client-slug", terms_u)
                self.assertIn("newer-client-slug", terms_u)

                # Corrupt blocklist preserved while pending_outbox > 0 so publish fails closed.
                bl_u.write_text("{corrupt-bl", encoding="utf-8")
                bl_u.chmod(0o600)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_scan(self._scan_ns([brain_u], st_u, REPO_ROOT, root / "h"))
                self.assertEqual(bl_u.read_text(encoding="utf-8"), "{corrupt-bl")
                buf_bl = io.StringIO()
                with contextlib.redirect_stdout(buf_bl):
                    rc_bl = self.scanner.run_publish(self._pub_ns(staged_empty, st_u, root / "r", root / "h"))
                self.assertEqual(rc_bl, 1)
                self.assertIn("held back: ephemeral_blocklist_error", buf_bl.getvalue())

                # 3. Retried record with empty contributing_sessions must NOT inherit current batch timestamps.
                st_emp = root / "st_empty_sess"
                self.scanner.open_state_dir(st_emp / "outbox")
                p_emp = self._valid_proposal("empty-sessions-retry")
                fp_emp = self.scanner.compute_fingerprint(p_emp["target_path"], p_emp["target_anchor"], p_emp["topic_slug"])
                closed_issue = {
                    "number": 88,
                    "state": "closed",
                    "state_reason": "completed",
                    "closed_at": "2026-12-20T00:00:00Z",
                    "user": {"login": "octo"},
                    "body": self.scanner.render_issue_body(p_emp, fp_emp),
                }
                self.scanner.save_json_atomic(
                    st_emp / "outbox" / self.scanner._outbox_filename(fp_emp, "repo:octo/repo-a"),
                    {
                        "fingerprint": fp_emp,
                        "sweep_id": "20261230-124300-00000034",
                        "issue_repo": "octo/repo-a",
                        "contributing_sessions": [],
                        "started_isos": ["2026-12-10T00:00:00Z"],
                        "proposal": p_emp,
                        "body": "body",
                        "status": "pending_publish",
                        "updated_at_iso": "2026-12-30T12:00:00Z",
                    },
                )
                new_sess = "desktop:" + "f" * 64
                self.scanner.save_json_atomic(
                    st_emp / "last-scan-cursors.json",
                    {
                        new_sess: {
                            "started_at_iso": "2026-12-29T00:00:00Z",
                            "ended_at_iso": "2026-12-29T01:00:00Z",
                            "status": "swept",
                            "quarantine_count": 0,
                        }
                    },
                )
                staged_new = root / "staged_new.json"
                self._write_staged(staged_new, [], "20261230-124400-00000035", [new_sess])
                cfg.write_text(json.dumps({"counter_file": str(root / "c_emp"), "issues": [closed_issue]}), encoding="utf-8")
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_new, st_emp, root / "r", root / "h"))
                self.assertEqual([a for a in self._gh_calls(log) if a[:2] == ["issue", "create"]], [])

                # 4. max_flagged_sessions=0 must NOT print Clean sweep or unlink blocklist when sessions qualified.
                brain_z = root / "brain_zero"
                self._write_jsonl(
                    brain_z / "77777777-0000-0000-0000-000000000001" / ".system_generated" / "logs" / "transcript.jsonl",
                    [
                        {"type": "USER_INPUT", "created_at": "2026-12-30T09:00:00Z", "content": "start"},
                        {"type": "PLANNER_RESPONSE", "created_at": "2026-12-30T09:01:00Z", "tool_calls": []},
                        {"type": "USER_INPUT", "created_at": "2026-12-30T09:02:00Z", "content": "always run full tests in all repos"},
                    ],
                    old_ts,
                )
                st_z = root / "st_zero"
                bl_z = st_z / "last-scan-blocklist.json"
                self.scanner.save_json_atomic(bl_z, {"terms": ["keep-zero-slug"]})
                buf_z = io.StringIO()
                with contextlib.redirect_stdout(buf_z):
                    rc_z = self.scanner.run_scan(
                        self._scan_ns([brain_z], st_z, REPO_ROOT, root / "h", max_flagged_sessions=0)
                    )
                self.assertEqual(rc_z, 0)
                self.assertFalse(buf_z.getvalue().startswith("Clean sweep"))
                self.assertEqual(json.loads(buf_z.getvalue())["flagged_count"], 0)
                self.assertTrue(bl_z.exists())
            finally:
                os.environ["PATH"] = old_path


if __name__ == "__main__":
    unittest.main()
