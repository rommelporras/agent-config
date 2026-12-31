"""GitHub dedup pagination, spoof filtering, closed-state freshness, and match ranking tests."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from .fixtures import BrainSweepTestCase


class TestBrainSweepGithubDedupMatching(BrainSweepTestCase):
    """GitHub dedup pagination, spoof filtering, closed-state freshness, and match ranking tests."""

    def test_dedup_pagination_ignores_third_party_spoof_and_handles_closed_states(self) -> None:
        p_spoof = self._valid_proposal("spoofed-topic")
        fp_spoof = self.scanner.compute_fingerprint(p_spoof["target_path"], p_spoof["target_anchor"], p_spoof["topic_slug"])
        body_spoof = self.scanner.render_issue_body(p_spoof, fp_spoof)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            page1 = [
                {
                    "number": i,
                    "state": "closed",
                    "state_reason": "not_planned",
                    "user": {"login": "octo"},
                    "body": f"Filler {i}",
                }
                for i in range(1, 102)
            ]
            page2 = [
                {
                    "number": 200,
                    "state": "closed",
                    "state_reason": "not_planned",
                    "user": {"login": "mallory"},
                    "body": body_spoof,
                },
                {
                    "number": 201,
                    "state": "closed",
                    "state_reason": "not_planned",
                    "user": {"login": "octo"},
                    "pull_request": {"url": "pr"},
                    "body": body_spoof,
                },
            ]
            cfg.write_text(json.dumps({"owner": "octo", "issue_pages": [page1, page2], "counter_file": str(root / "cnt")}), encoding="utf-8")
            shim = self._make_fake_gh(bin_dir, cfg, log, issue_number_base=500)
            owner, issues = self.scanner.fetch_owner_issues(str(shim), "octo/backlog")
            self.assertEqual(owner, "octo")
            self.assertEqual(len(issues), 101)
            self.assertTrue(all(item["user"]["login"] == "octo" and "pull_request" not in item for item in issues))

        # State transitions
        opts = {"max_issues_per_sweep": 3, "max_open_issues": 10, "created_this_sweep": 0, "now_utc": self.now_utc}
        self.assertEqual(
            self.scanner.decide_issue_action(
                p_spoof,
                fp_spoof,
                {"state": "closed", "state_reason": "not_planned", "issue_number": 1},
                0,
                opts,
            ),
            "suppress",
        )
        # Completed issue: session started BEFORE closed_at (even if ended after) -> suppress.
        self.assertEqual(
            self.scanner.decide_issue_action(
                p_spoof,
                fp_spoof,
                {
                    "state": "closed",
                    "state_reason": "completed",
                    "closed_at_iso": "2026-12-25T00:00:00Z",
                    "issue_number": 2,
                },
                0,
                {**opts, "qualifying_session_started_isos": ["2026-12-24T00:00:00Z"]},
            ),
            "suppress",
        )
        # Completed issue: session started STRICTLY AFTER closed_at -> create.
        self.assertEqual(
            self.scanner.decide_issue_action(
                p_spoof,
                fp_spoof,
                {
                    "state": "closed",
                    "state_reason": "completed",
                    "closed_at_iso": "2026-12-25T00:00:00Z",
                    "issue_number": 2,
                },
                0,
                {**opts, "qualifying_session_started_isos": ["2026-12-26T00:00:00Z"]},
            ),
            "create",
        )
        # Open issue: < +3 sessions -> suppress; >= +3 and >= 7d and comments < 3 -> comment.
        self.assertEqual(
            self.scanner.decide_issue_action(
                {**p_spoof, "distinct_root_sessions": 5},
                fp_spoof,
                {
                    "state": "open",
                    "last_session_count": 3,
                    "last_comment_at_iso": "2026-12-20T00:00:00Z",
                    "comment_count": 1,
                    "issue_number": 3,
                },
                1,
                opts,
            ),
            "suppress",
        )
        self.assertEqual(
            self.scanner.decide_issue_action(
                {**p_spoof, "distinct_root_sessions": 6},
                fp_spoof,
                {
                    "state": "open",
                    "last_session_count": 3,
                    "last_comment_at_iso": "2026-12-20T00:00:00Z",
                    "comment_count": 1,
                    "issue_number": 3,
                },
                1,
                opts,
            ),
            "comment",
        )
        # Comment cap (3) -> suppress.
        self.assertEqual(
            self.scanner.decide_issue_action(
                {**p_spoof, "distinct_root_sessions": 12},
                fp_spoof,
                {
                    "state": "open",
                    "last_session_count": 3,
                    "last_comment_at_iso": "2026-12-20T00:00:00Z",
                    "comment_count": 3,
                    "issue_number": 3,
                },
                1,
                opts,
            ),
            "suppress",
        )
        # Sweep cap & open cap.
        self.assertEqual(
            self.scanner.decide_issue_action(p_spoof, fp_spoof, None, 0, {**opts, "created_this_sweep": 3}),
            "skip_sweep_cap",
        )
        self.assertEqual(
            self.scanner.decide_issue_action(p_spoof, fp_spoof, None, 10, opts),
            "skip_open_cap",
        )
        # Fallback match on normalized (Target, Topic) when HTML comment stripped.
        stripped_body = "\n".join(line for line in body_spoof.splitlines() if not line.startswith("<!--"))
        matched = self.scanner.match_existing_issue(
            p_spoof,
            fp_spoof,
            [{"number": 77, "state": "open", "body": stripped_body, "user": {"login": "octo"}}],
        )
        self.assertIsNotNone(matched)
        assert matched is not None
        self.assertEqual(matched["number"], 77)


    def test_stale_closed_at_iso_does_not_shadow_live_github_closed_at(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            self._make_fake_gh(bin_dir, cfg, log, issue_number_base=100)
            state_dir = root / "state"
            self.scanner.open_state_dir(state_dir)
            p = self._valid_proposal("closed-shadow")
            fp = self.scanner.compute_fingerprint(p["target_path"], p["target_anchor"], p["topic_slug"])
            body = self.scanner.render_issue_body(p, fp)
            st = self.scanner.load_state(state_dir)
            st["fingerprints"][fp] = {
                "issue_number": 55,
                "state": "closed",
                "state_reason": "completed",
                "closed_at_iso": "2026-12-20T00:00:00Z",  # stale
                "last_comment_at_iso": None,
                "last_session_count": 2,
            }
            self.scanner.save_state_atomic(state_dir, st)
            sess_key = "desktop:" + "9" * 64
            self.scanner.save_json_atomic(
                state_dir / "last-scan-cursors.json",
                {
                    sess_key: {
                        "last_line_index": 2,
                        "byte_offset": 100,
                        "head_len": 100,
                        "head_hash": "a" * 16,
                        "started_at_iso": "2026-12-25T00:00:00Z",  # before live GitHub closed_at!
                        "ended_at_iso": "2026-12-25T01:00:00Z",
                        "status": "swept",
                        "quarantine_count": 0,
                        "updated_at_iso": "2026-12-30T12:00:00Z",
                    }
                },
            )
            cfg.write_text(
                json.dumps(
                    {
                        "counter_file": str(root / "cnt"),
                        "issues": [
                            {
                                "number": 55,
                                "state": "closed",
                                "state_reason": "completed",
                                "closed_at": "2026-12-28T00:00:00Z",  # fresher GitHub closed_at!
                                "user": {"login": "octo"},
                                "body": body,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            staged = root / "staged.json"
            staged.write_text(
                json.dumps(
                    {
                        "schema_version": "1",
                        "sweep_id": "20261230-160000-00000005",
                        "contributing_sessions": [sess_key],
                        "proposals": [p],
                    }
                ),
                encoding="utf-8",
            )
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged, state_dir, root / "r", root / "h"))
            finally:
                os.environ["PATH"] = old_path
            calls = [json.loads(line)["args"] for line in log.read_text().splitlines() if line.strip()]
            self.assertFalse(any(a[:2] == ["issue", "create"] for a in calls))


    def test_important_6_match_ranking_deferred_started_isos_and_create_stdout_none(self) -> None:
        import contextlib
        import io

        p = self._valid_proposal("rank-test")
        fp = self.scanner.compute_fingerprint(p["target_path"], p["target_anchor"], p["topic_slug"])
        body_fp = self.scanner.render_issue_body(p, fp)
        body_no_fp = f"Target: `{p['target_path']}`\nTopic: `{p['topic_slug']}`\n"
        issues = [
            {"number": 10, "state": "closed", "state_reason": "completed", "body": body_fp},
            {"number": 20, "state": "open", "comments": 0, "body": body_no_fp},
        ]
        matched = self.scanner.match_existing_issue(p, fp, issues)
        self.assertIsNotNone(matched)
        assert matched is not None
        self.assertEqual(matched["number"], 20)

        closed_only = [
            {"number": 10, "state": "closed", "state_reason": "completed", "body": body_fp},
            {"number": 12, "state": "closed", "state_reason": "not_planned", "body": body_fp},
        ]
        matched_closed = self.scanner.match_existing_issue(p, fp, closed_only)
        assert matched_closed is not None
        self.assertEqual(matched_closed["number"], 12)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            cfg = root / "cfg.json"
            log = root / "gh.log"
            self._make_fake_gh(bin_dir, cfg, log)
            state_dir = root / "state"
            sess_key = "desktop:" + "f" * 64
            self.scanner.open_state_dir(state_dir)
            self.scanner.save_json_atomic(
                state_dir / "last-scan-cursors.json",
                {
                    sess_key: {
                        "last_line_index": 2,
                        "byte_offset": 100,
                        "head_len": 100,
                        "head_hash": "a" * 16,
                        "started_at_iso": "2026-12-29T10:00:00Z",
                        "ended_at_iso": "2026-12-29T11:00:00Z",
                        "status": "swept",
                        "quarantine_count": 0,
                        "updated_at_iso": "2026-12-30T12:00:00Z",
                    }
                },
            )
            closed_issue = {
                "number": 55,
                "state": "closed",
                "state_reason": "completed",
                "closed_at": "2026-12-20T00:00:00Z",
                "user": {"login": "octo"},
                "body": body_fp,
            }
            staged = root / "staged.json"
            self._write_staged(staged, [p], "20261230-120000-00000008", [sess_key])
            staged_empty = root / "staged_empty.json"
            self._write_staged(staged_empty, [], "20261230-121000-00000009", ["desktop:" + "9" * 64])

            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            try:
                # 1. Cap-deferred regression queues pending_publish with started_isos.
                cfg.write_text(json.dumps({"counter_file": str(root / "c1"), "issues": [closed_issue]}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged, state_dir, root / "r", root / "h", max_open_issues=0))

                # 2. Intervening scan overwrites last-scan-cursors.json with unrelated sessions.
                self.scanner.save_json_atomic(
                    state_dir / "last-scan-cursors.json",
                    {
                        "desktop:" + "8" * 64: {
                            "started_at_iso": "2026-12-10T00:00:00Z",
                            "ended_at_iso": "2026-12-10T01:00:00Z",
                            "status": "swept",
                            "quarantine_count": 0,
                        }
                    },
                )

                # 3. Retry must still create follow-up issue AND store None (not old #55) when stdout unparseable.
                cfg.write_text(
                    json.dumps(
                        {
                            "counter_file": str(root / "c2"),
                            "issues": [closed_issue],
                            "create_stdout": "unexpected output without url",
                        }
                    ),
                    encoding="utf-8",
                )
                log.write_text("", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.scanner.run_publish(self._pub_ns(staged_empty, state_dir, root / "r", root / "h", max_open_issues=10))
                self.assertEqual(len([a for a in self._gh_calls(log) if a[:2] == ["issue", "create"]]), 1)
                fp_key = self.scanner._fingerprint_state_key(fp, "octo/repo-a")
                self.assertIsNone(self.scanner.load_state(state_dir)["fingerprints"][fp_key]["issue_number"])
            finally:
                os.environ["PATH"] = old_path


if __name__ == "__main__":
    unittest.main()
