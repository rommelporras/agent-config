"""Local digest publishing, public-repo gating, gh body safety, labels, and comment caps."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from typing import Any

from .fixtures import REPO_ROOT, BrainSweepTestCase


class TestBrainSweepPublishAndDedup(BrainSweepTestCase):
    """Local digest publishing, public-repo gating, gh body safety, labels, and comment caps."""

    def test_publish_local_mode_writes_0600_digest_and_zero_gh_calls(self) -> None:
        import argparse
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            cfg.write_text(json.dumps({"counter_file": str(root / "cnt")}), encoding="utf-8")
            self._make_fake_gh(bin_dir, cfg, log, issue_number_base=500)
            state_dir = root / "state"
            staged = root / "staged.json"
            prop = self._valid_proposal()
            self._write_staged(staged, [prop])
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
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
                os.environ["PATH"] = old_path

            self.assertEqual(rc, 0)
            self.assertEqual(self._read_log(log), [])
            reports = list((state_dir / "reports").glob("*.md"))
            self.assertEqual(len(reports), 1)
            self.assertEqual(stat.S_IMODE(reports[0].stat().st_mode), 0o600)
            outbox = list((state_dir / "outbox").glob("*.json"))
            self.assertEqual(len(outbox), 1)
            self.assertEqual(stat.S_IMODE(outbox[0].stat().st_mode), 0o600)
            self.assertEqual(json.loads(outbox[0].read_text())["status"], "held_local")


    def test_publish_private_repo_allowed_public_repo_fails_closed(self) -> None:
        import argparse
        import contextlib
        import io

        def run_case(is_private: bool, allow_public: bool, confirm_empty: bool) -> tuple[int, list[dict[str, Any]], Path]:
            tmp_obj = tempfile.TemporaryDirectory()
            self.addCleanup(tmp_obj.cleanup)
            root = Path(tmp_obj.name)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            cfg.write_text(
                json.dumps({"is_private": is_private, "counter_file": str(root / "cnt"), "issue_pages": [[]]}),
                encoding="utf-8",
            )
            self._make_fake_gh(bin_dir, cfg, log, issue_number_base=500)
            state_dir = root / "state"
            staged = root / "staged.json"
            self._write_staged(staged, [self._valid_proposal()])
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = self.scanner.run_publish(
                        argparse.Namespace(
                            proposals_file=staged,
                            state_dir=state_dir,
                            publish_mode="github-issue",
                            issue_repo="octo/backlog",
                            allow_public_repo=allow_public,
                            confirm_empty_blocklist=confirm_empty,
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
            return rc, self._read_log(log), state_dir

        rc_priv, log_priv, _ = run_case(True, False, False)
        self.assertEqual(rc_priv, 0)
        self.assertTrue(any(e["args"][:2] == ["issue", "create"] for e in log_priv))

        rc_pub_no_flag, log_pub_no_flag, st_pub_no_flag = run_case(False, False, False)
        self.assertEqual(rc_pub_no_flag, 0)
        self.assertFalse(any(e["args"][:2] == ["issue", "create"] for e in log_pub_no_flag))
        held = list((st_pub_no_flag / "outbox").glob("*.json"))
        self.assertEqual(json.loads(held[0].read_text())["status"], "held_local")

        rc_pub_no_confirm, log_pub_no_confirm, _ = run_case(False, True, False)
        self.assertEqual(rc_pub_no_confirm, 0)
        self.assertFalse(any(e["args"][:2] == ["issue", "create"] for e in log_pub_no_confirm))

        rc_pub_ok, log_pub_ok, _ = run_case(False, True, True)
        self.assertEqual(rc_pub_ok, 0)
        self.assertTrue(any(e["args"][:2] == ["issue", "create"] for e in log_pub_ok))


    def test_gh_stdin_body_file_preserves_shell_metacharacters(self) -> None:
        import argparse
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            cfg.write_text(json.dumps({"is_private": True, "counter_file": str(root / "cnt"), "issue_pages": [[]]}), encoding="utf-8")
            self._make_fake_gh(bin_dir, cfg, log, issue_number_base=500)
            staged = root / "staged.json"
            literal_token = "Check literal `id` and $HOME handling cleanly."
            self._write_staged(staged, [self._valid_proposal(pattern_summary=literal_token)])
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    rc = self.scanner.run_publish(
                        argparse.Namespace(
                            proposals_file=staged,
                            state_dir=root / "state",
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

            self.assertEqual(rc, 0)
            creates = [e for e in self._read_log(log) if e["args"][:2] == ["issue", "create"]]
            self.assertEqual(len(creates), 1)
            self.assertIn("--body-file", creates[0]["args"])
            self.assertIn(literal_token, creates[0]["stdin"])


    def test_missing_label_fails_cleanly_without_creating_label(self) -> None:
        import argparse
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            cfg.write_text(
                json.dumps({"is_private": True, "labels": ["bug"], "counter_file": str(root / "cnt"), "issue_pages": [[]]}),
                encoding="utf-8",
            )
            self._make_fake_gh(bin_dir, cfg, log, issue_number_base=500)
            staged = root / "staged.json"
            self._write_staged(staged, [self._valid_proposal()])
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    rc = self.scanner.run_publish(
                        argparse.Namespace(
                            proposals_file=staged,
                            state_dir=root / "state",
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

            self.assertNotEqual(rc, 0)
            invocations = self._read_log(log)
            self.assertFalse(any(e["args"][:2] == ["label", "create"] for e in invocations))
            self.assertFalse(any(e["args"][:2] == ["issue", "create"] for e in invocations))


    def test_publish_issue_number_comment_cap_cross_repo_retry_and_cap_deferral(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            cnt_file = root / "cnt"
            self._make_fake_gh(bin_dir, cfg, log, issue_number_base=100)
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                # A. Create records parsed issue_number (101) and respects max_open_issues deferral without closing outbox.
                state_dir = root / "state_a"
                cfg.write_text(json.dumps({"counter_file": str(cnt_file), "issues": []}), encoding="utf-8")
                staged = root / "staged_a.json"
                p = self._valid_proposal("cap-and-num")
                fp = self.scanner.compute_fingerprint(p["target_path"], p["target_anchor"], p["topic_slug"])
                staged.write_text(
                    json.dumps(
                        {
                            "schema_version": "1",
                            "sweep_id": "20261230-120000-00000001",
                            "contributing_sessions": ["desktop:" + "1" * 64],
                            "proposals": [p],
                        }
                    ),
                    encoding="utf-8",
                )
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged, state_dir, root / "r", root / "h", max_open_issues=0))
                ob = json.loads((state_dir / "outbox" / self.scanner._outbox_filename(fp, "repo:octo/repo-a")).read_text())
                self.assertEqual(ob["status"], "pending_publish")

                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged, state_dir, root / "r", root / "h", max_open_issues=10))
                st = self.scanner.load_state(state_dir)
                fp_key = self.scanner._fingerprint_state_key(fp, "octo/repo-a")
                self.assertEqual(st["fingerprints"][fp_key]["issue_number"], 101)

                # B. Open issue with GitHub API "comments": 3 suppresses further comments across NEW sweep_id.
                body_existing = self.scanner.render_issue_body(p, fp)
                cfg.write_text(
                    json.dumps(
                        {
                            "counter_file": str(cnt_file),
                            "issues": [
                                {
                                    "number": 101,
                                    "state": "open",
                                    "comments": 3,
                                    "user": {"login": "octo"},
                                    "body": body_existing,
                                }
                            ],
                        }
                    ),
                    encoding="utf-8",
                )
                staged_new = root / "staged_new.json"
                staged_new.write_text(
                    json.dumps(
                        {
                            "schema_version": "1",
                            "sweep_id": "20261230-130000-00000002",
                            "contributing_sessions": ["desktop:" + "2" * 64],
                            "proposals": [{**p, "distinct_root_sessions": 9}],
                        }
                    ),
                    encoding="utf-8",
                )
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_new, state_dir, root / "r", root / "h"))
                calls = [json.loads(line)["args"] for line in log.read_text().splitlines() if line.strip()]
                self.assertFalse(any(a[:2] == ["issue", "comment"] for a in calls))

                # C. Cross-repo retry isolation: pending_publish for octo/repo-a must NOT publish to octo/repo-b.
                state_c = root / "state_c"
                cfg.write_text(json.dumps({"counter_file": str(root / "cnt_c"), "issues": [], "fail_on_create": 1}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_c1 = self.scanner.run_publish(self._pub_ns(staged, state_c, root / "r", root / "h", issue_repo="octo/repo-a"))
                self.assertNotEqual(rc_c1, 0)
                cfg.write_text(json.dumps({"counter_file": str(root / "cnt_c2"), "issues": []}), encoding="utf-8")
                staged_b = root / "staged_b.json"
                staged_b.write_text(
                    json.dumps(
                        {
                            "schema_version": "1",
                            "sweep_id": "20261230-140000-00000003",
                            "contributing_sessions": ["desktop:" + "3" * 64],
                            "proposals": [],
                        }
                    ),
                    encoding="utf-8",
                )
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_b, state_c, root / "r", root / "h", issue_repo="octo/repo-b"))
                calls_b = [json.loads(line)["args"] for line in log.read_text().splitlines() if line.strip()]
                self.assertFalse(any(a[:2] == ["issue", "create"] for a in calls_b))

                # D. Non-list contributing_sessions must NOT pollute state["sessions"].
                state_d = root / "state_d"
                staged_d = root / "staged_d.json"
                staged_d.write_text(
                    json.dumps(
                        {
                            "schema_version": "1",
                            "sweep_id": "20261230-150000-00000004",
                            "contributing_sessions": "abc",
                            "proposals": [],
                        }
                    ),
                    encoding="utf-8",
                )
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_d = self.scanner.run_publish(self._pub_ns(staged_d, state_d, root / "r", root / "h", publish_mode="local"))
                self.assertNotEqual(rc_d, 0)
                self.assertEqual(self.scanner.load_state(state_d)["sessions"], {})

                # E. Invalid --issue-repo and leading-dash --label rejected.
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertNotEqual(
                        self.scanner.run_publish(self._pub_ns(staged_b, root / "state_e", root / "r", root / "h", issue_repo="--evil/repo")),
                        0,
                    )
                    self.assertNotEqual(
                        self.scanner.run_publish(self._pub_ns(staged_b, root / "state_e", root / "r", root / "h", label="--evil")),
                        0,
                    )
            finally:
                os.environ["PATH"] = old_path


if __name__ == "__main__":
    unittest.main()
