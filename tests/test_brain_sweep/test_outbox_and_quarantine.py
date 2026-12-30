"""Outbox persistence, HTTP failure retries, quarantine transitions, and error handling tests."""

from __future__ import annotations

import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from .fixtures import BrainSweepTestCase, REPO_ROOT


class TestBrainSweepOutboxAndQuarantine(BrainSweepTestCase):
    """Outbox persistence, HTTP failure retries, quarantine transitions, and error handling tests."""

    def test_partial_http_500_retains_outbox_and_does_not_advance_cursor(self) -> None:
        import argparse
        import io
        import contextlib

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            cnt_file = root / "cnt"
            cfg.write_text(
                json.dumps({"is_private": True, "counter_file": str(cnt_file), "issue_pages": [[]], "fail_on_create_call": 2}),
                encoding="utf-8",
            )
            self._make_fake_gh(bin_dir, cfg, log, issue_number_base=500)
            state_dir = root / "state"
            self.scanner.open_state_dir(state_dir)
            sess_key = "desktop:" + "b" * 64
            pending_cursors = {
                sess_key: {
                    "last_line_index": 10,
                    "byte_offset": 500,
                    "head_len": 100,
                    "head_hash": "1" * 16,
                    "started_at_iso": "2026-12-28T10:00:00Z",
                    "ended_at_iso": "2026-12-28T10:05:00Z",
                    "status": "swept",
                    "quarantine_count": 0,
                    "updated_at_iso": "2026-12-30T12:00:00Z",
                }
            }
            self.scanner.save_json_atomic(state_dir / "last-scan-cursors.json", pending_cursors)

            staged = root / "staged.json"
            self._write_staged(
                staged,
                [self._valid_proposal("topic-one"), self._valid_proposal("topic-two")],
                sessions=[sess_key],
            )
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_fail = self.scanner.run_publish(
                        argparse.Namespace(
                            proposals_file=staged,
                            state_dir=state_dir,
                            publish_mode="github-issue",
                            issue_repo="octo/backlog",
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
                    )
                self.assertNotEqual(rc_fail, 0)
                state_after_fail = self.scanner.load_state(state_dir)
                self.assertNotIn(sess_key, state_after_fail["sessions"])
                statuses = [json.loads(p.read_text())["status"] for p in (state_dir / "outbox").glob("*.json")]
                self.assertIn("published", statuses)
                self.assertIn("pending_publish", statuses)

                # Clear failure trigger -> retry succeeds and advances cursor.
                cfg.write_text(json.dumps({"is_private": True, "counter_file": str(cnt_file), "issue_pages": [[]]}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_retry = self.scanner.run_publish(
                        argparse.Namespace(
                            proposals_file=staged,
                            state_dir=state_dir,
                            publish_mode="github-issue",
                            issue_repo="octo/backlog",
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
                    )
            finally:
                os.environ["PATH"] = old_path

            self.assertEqual(rc_retry, 0)
            state_after_retry = self.scanner.load_state(state_dir)
            self.assertIn(sess_key, state_after_retry["sessions"])
            statuses_after = [json.loads(p.read_text())["status"] for p in (state_dir / "outbox").glob("*.json")]
            self.assertTrue(all(s == "published" for s in statuses_after))

    def test_two_strike_quarantine_transitions_to_skipped_unsanitizable(self) -> None:
        import argparse
        import io
        import contextlib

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

    def test_post_fix_child_cursors_repo_case_double_quarantine_resubmit_isos_and_synth_append(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Child-linked root emits child cursor so zero-new-line rescan returns Clean sweep.
            brain = root / "antigravity" / "brain"
            state_ch = root / "state_ch"
            old_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()
            root_id = "55555555-0000-0000-0000-000000000001"
            child_id = "55555555-0000-0000-0000-000000000002"
            self._write_jsonl(
                brain / root_id / ".system_generated" / "logs" / "transcript.jsonl",
                [
                    {"type": "USER_INPUT", "created_at": "2026-12-30T09:00:00Z", "content": "delegate"},
                    {
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-12-30T09:00:30Z",
                        "tool_calls": [{"name": "invoke_subagent", "args": {"Role": "Helper", "Prompt": "check"}}],
                    },
                    {"type": "GENERIC", "created_at": "2026-12-30T09:01:00Z", "content": f"conversationId: {child_id}"},
                    {"type": "USER_INPUT", "created_at": "2026-12-30T09:02:00Z", "content": "always run full tests in all repos"},
                ],
                old_ts,
            )
            self._write_jsonl(
                brain / child_id / ".system_generated" / "logs" / "transcript.jsonl",
                [{"type": "SYSTEM_MESSAGE", "created_at": "2026-12-30T09:00:40Z", "content": "subagent"}],
                old_ts,
            )
            b1 = io.StringIO()
            with contextlib.redirect_stdout(b1):
                self.scanner.run_scan(self._scan_ns([brain], state_ch, REPO_ROOT, root / "h"))
            d1 = json.loads(b1.getvalue())
            self.assertEqual(d1["flagged_count"], 1)
            self.assertEqual(len(d1["session_cursors"]), 2)
            st_ch = self.scanner.load_state(state_ch)
            st_ch["sessions"].update(d1["session_cursors"])
            self.scanner.save_state_atomic(state_ch, st_ch)
            b2 = io.StringIO()
            with contextlib.redirect_stdout(b2):
                self.scanner.run_scan(self._scan_ns([brain], state_ch, REPO_ROOT, root / "h"))
            self.assertTrue(b2.getvalue().startswith("Clean sweep"))

            # Setup fake gh for publish checks.
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            self._make_fake_gh(bin_dir, cfg, log)
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                # 2. Case-insensitive issue_repo retry.
                st_case = root / "state_case"
                p_case = self._valid_proposal("case-repo-retry")
                staged_case = root / "staged_case.json"
                staged_empty = root / "staged_empty.json"
                self._write_staged(staged_case, [p_case], "20261230-120000-00000010", ["desktop:" + "1" * 64])
                self._write_staged(staged_empty, [], "20261230-120500-00000011", ["desktop:" + "1" * 64])
                cfg.write_text(json.dumps({"counter_file": str(root / "cc1"), "issues": [], "fail_on_create": 1}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_case, st_case, root / "r", root / "h", issue_repo="Octo/Repo-A"))
                cfg.write_text(json.dumps({"counter_file": str(root / "cc2"), "issues": []}), encoding="utf-8")
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_empty, st_case, root / "r", root / "h", issue_repo="octo/repo-a"))
                self.assertEqual(len([a for a in self._gh_calls(log) if a[:2] == ["issue", "create"]]), 1)

                # 3. Same-fp resubmit on retry failing blocklist must quarantine ONCE (q=1, not 2).
                st_dq = root / "state_dq"
                s_dq = "desktop:" + "2" * 64
                p_dq = self._valid_proposal("double-q", pattern_summary="Hit secret-cobalt-svc workflow bug.")
                staged_dq = root / "staged_dq.json"
                self._write_staged(staged_dq, [p_dq], "20261230-121000-00000012", [s_dq])
                cfg.write_text(json.dumps({"counter_file": str(root / "cd1"), "issues": [], "fail_on_create": 1}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_dq, st_dq, root / "r", root / "h"))
                self.scanner.save_json_atomic(st_dq / "last-scan-blocklist.json", {"terms": ["secret-cobalt-svc"]})
                cfg.write_text(json.dumps({"counter_file": str(root / "cd2"), "issues": []}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_dq, st_dq, root / "r", root / "h"))
                s_entry = self.scanner.load_state(st_dq)["sessions"][s_dq]
                self.assertEqual(s_entry["quarantine_count"], 1)
                self.assertNotEqual(s_entry["status"], "skipped_unsanitizable")

                # 4. Same-fp resubmit after cap deferral & intervening scan preserves prior started_isos.
                st_rs = root / "state_rs"
                s_rs = "desktop:" + "3" * 64
                p_rs = self._valid_proposal("resubmit-isos")
                fp_rs = self.scanner.compute_fingerprint(p_rs["target_path"], p_rs["target_anchor"], p_rs["topic_slug"])
                closed_issue = {
                    "number": 77,
                    "state": "closed",
                    "state_reason": "completed",
                    "closed_at": "2026-12-20T00:00:00Z",
                    "user": {"login": "octo"},
                    "body": self.scanner.render_issue_body(p_rs, fp_rs),
                }
                self.scanner.open_state_dir(st_rs)
                self.scanner.save_json_atomic(
                    st_rs / "last-scan-cursors.json",
                    {s_rs: {"started_at_iso": "2026-12-29T10:00:00Z", "ended_at_iso": "2026-12-29T11:00:00Z", "status": "swept", "quarantine_count": 0}},
                )
                staged_rs = root / "staged_rs.json"
                self._write_staged(staged_rs, [p_rs], "20261230-121500-00000013", [s_rs])
                cfg.write_text(json.dumps({"counter_file": str(root / "cr1"), "issues": [closed_issue]}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_rs, st_rs, root / "r", root / "h", max_open_issues=0))
                self.scanner.save_json_atomic(
                    st_rs / "last-scan-cursors.json",
                    {"desktop:" + "4" * 64: {"started_at_iso": "2026-12-10T00:00:00Z", "ended_at_iso": "2026-12-10T01:00:00Z", "status": "swept", "quarantine_count": 0}},
                )
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_rs, st_rs, root / "r", root / "h", max_open_issues=10))
                self.assertEqual(len([a for a in self._gh_calls(log) if a[:2] == ["issue", "create"]]), 1)

                # 5. Unparseable create stdout must NOT append issue number 0 or emit `gh issue comment 0`.
                st_zero = root / "state_zero"
                p_a = self._valid_proposal("same-topic-zero", target_anchor="anchor-one")
                p_b = self._valid_proposal("same-topic-zero", target_anchor="anchor-two")
                staged_zero = root / "staged_zero.json"
                self._write_staged(staged_zero, [p_a, p_b], "20261230-122000-00000014", ["desktop:" + "5" * 64])
                cfg.write_text(
                    json.dumps({"counter_file": str(root / "cz1"), "issues": [], "create_stdout": "no url here"}),
                    encoding="utf-8",
                )
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_zero, st_zero, root / "r", root / "h"))
                self.assertFalse(any(a[:3] == ["issue", "comment", "0"] for a in self._gh_calls(log)))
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

    def test_audit_scan_oserror_quarantine_persist_label_limit_and_comment_state(self) -> None:
        import contextlib
        import io
        import subprocess
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Non-PermissionError OSError during transcript read increments unreadable_sessions.
            brain = root / "brain"
            tx = brain / "88888888-0000-0000-0000-000000000001" / ".system_generated" / "logs" / "transcript.jsonl"
            old_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()
            self._write_jsonl(tx, [{"type": "USER_INPUT", "created_at": "2026-12-30T09:00:00Z", "content": "hi"}], old_ts)
            state_dir_scan = root / "state_scan"
            out_scan = io.StringIO()
            with (
                mock.patch("brain_sweep.scanner.read_incremental_transcript", side_effect=OSError("disk error")),
                contextlib.redirect_stdout(out_scan),
            ):
                rc_scan = self.scanner.run_scan(self._scan_ns([brain], state_dir_scan, REPO_ROOT, root / "h"))
            self.assertEqual(rc_scan, 0)
            self.assertEqual(json.loads(out_scan.getvalue())["unreadable_sessions"], 1)

            # 2. Quarantine strike persists even when gh repo view fails after sanitizer rejection.
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            self._make_fake_gh(bin_dir, cfg, log)
            # Make fake gh fail on `repo view`.
            shim = bin_dir / "gh"
            orig_shim = shim.read_text(encoding="utf-8")
            shim.write_text(
                orig_shim.replace(
                    'if args[:2] == ["repo", "view"]:',
                    'if args[:2] == ["repo", "view"] and cfg.get("fail_repo_view"):\n    sys.exit(1)\nif args[:2] == ["repo", "view"]:',
                ),
                encoding="utf-8",
            )
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                st_q = root / "st_q"
                sess_key = "desktop:" + "c" * 64
                staged_bad = root / "staged_bad.json"
                bad_prop = self._valid_proposal("bad-key", pattern_summary="Key AKIA1234567890ABCDEF leaked.")
                self._write_staged(staged_bad, [bad_prop], "20261230-130500-00000002", [sess_key])
                cfg.write_text(json.dumps({"counter_file": str(root / "cq"), "issues": [], "fail_repo_view": True}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_q = self.scanner.run_publish(self._pub_ns(staged_bad, st_q, root / "r", root / "h"))
                self.assertEqual(rc_q, 1)
                self.assertEqual(self.scanner.load_state(st_q)["sessions"][sess_key]["quarantine_count"], 1)

                # 2b. TimeoutExpired on gh repo view and JSON null on gh label list must also persist quarantine.
                st_to = root / "st_to"
                real_subproc_run = subprocess.run

                def _timeout_gh(cmd: Any, *a: Any, **kw: Any) -> Any:
                    if isinstance(cmd, list) and cmd and "gh" in Path(str(cmd[0])).name and cmd[1:3] == ["repo", "view"]:
                        raise subprocess.TimeoutExpired(cmd=cmd, timeout=10)
                    return real_subproc_run(cmd, *a, **kw)

                with (
                    mock.patch("brain_sweep.github_publish.subprocess.run", side_effect=_timeout_gh),
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(subprocess.TimeoutExpired)
                ):
                    self.scanner.run_publish(self._pub_ns(staged_bad, st_to, root / "r", root / "h"))
                self.assertEqual(self.scanner.load_state(st_to)["sessions"][sess_key]["quarantine_count"], 1)

                st_null = root / "st_null"

                def _null_label_gh(cmd: Any, *a: Any, **kw: Any) -> Any:
                    if isinstance(cmd, list) and cmd and "gh" in Path(str(cmd[0])).name:
                        if cmd[1:3] == ["repo", "view"]:
                            return subprocess.CompletedProcess(
                                cmd, 0, json.dumps({"isPrivate": True, "owner": {"login": "octo"}}), ""
                            )
                        if cmd[1:3] == ["label", "list"]:
                            return subprocess.CompletedProcess(cmd, 0, "null", "")
                    return real_subproc_run(cmd, *a, **kw)

                with (
                    mock.patch("brain_sweep.github_publish.subprocess.run", side_effect=_null_label_gh),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    rc_null = self.scanner.run_publish(self._pub_ns(staged_bad, st_null, root / "r", root / "h"))
                self.assertEqual(rc_null, 1)
                self.assertEqual(self.scanner.load_state(st_null)["sessions"][sess_key]["quarantine_count"], 1)

                # 3. gh label list passes --limit 1000, and comment updates in-memory owner_issues.
                st_c = root / "st_c"
                seed_prop = self._valid_proposal(
                    "same-issue-topic-a",
                    target_path="shared/AGENTS.md",
                    target_anchor="sec-0",
                    distinct_root_sessions=1,
                )
                p1 = self._valid_proposal(
                    "same-issue-topic-a",
                    target_path="shared/AGENTS.md",
                    target_anchor="sec-1",
                    distinct_root_sessions=5,
                )
                p2 = self._valid_proposal(
                    "same-issue-topic-a",
                    target_path="shared/AGENTS.md",
                    target_anchor="sec-2",
                    distinct_root_sessions=5,
                )
                open_issue = {
                    "number": 42,
                    "state": "open",
                    "comments": 2,
                    "user": {"login": "octo"},
                    "body": self.scanner.render_issue_body(seed_prop, "0000000000000000"),
                }
                # Ensure p2 shares target_path + topic_slug and matches open_issue via fallback.
                cfg.write_text(json.dumps({"counter_file": str(root / "cc"), "issues": [open_issue]}), encoding="utf-8")
                log.write_text("", encoding="utf-8")
                staged_two = root / "staged_two.json"
                self._write_staged(staged_two, [p1, p2], "20261230-131000-00000003", ["desktop:" + "d" * 64])
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_c = self.scanner.run_publish(self._pub_ns(staged_two, st_c, root / "r", root / "h"))
                self.assertEqual(rc_c, 0)
                calls = self._gh_calls(log)
                label_calls = [c for c in calls if c[:2] == ["label", "list"]]
                self.assertTrue(label_calls)
                self.assertIn("--limit", label_calls[0])
                # open_issue started at comments=2; MAX_OPEN_COMMENTS=3 allows only 1 comment total, not 2!
                comment_calls = [c for c in calls if c[:2] == ["issue", "comment"]]
                self.assertEqual(len(comment_calls), 1, f"Expected comment cap 3 to stop 2nd comment, got: {calls}")
            finally:
                os.environ["PATH"] = old_path


if __name__ == "__main__":
    unittest.main()
