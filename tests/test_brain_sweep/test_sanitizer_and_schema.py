"""Proposal schema validation, sanitizer bypass defenses, and blocklist confinement tests."""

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


class TestBrainSweepSanitizerAndSchema(BrainSweepTestCase):
    """Proposal schema validation, sanitizer bypass defenses, and blocklist confinement tests."""

    def test_schema_validator_closed_fields_enums_and_verification_cmd(self) -> None:
        valid = self.scanner.validate_proposals_schema(self._valid_payload(), self.tracked_files)
        self.assertEqual(len(valid), 1)

        # Allowed new skill / rule paths even if not yet tracked.
        for allowed_new in (
            ".agents/skills/new-helper/SKILL.md",
            "shared/skills/new-shared/SKILL.md",
            "antigravity/skills/new-agy/SKILL.md",
            "antigravity/.agents/rules/new-rule.md",
        ):
            self.assertEqual(
                len(
                    self.scanner.validate_proposals_schema(
                        self._valid_payload(self._valid_proposal(target_path=allowed_new)),
                        self.tracked_files,
                    )
                ),
                1,
            )

        bad_payloads: list[tuple[str, dict[str, Any]]] = [
            ("unknown_top_key", {**self._valid_payload(), "extra": 1}),
            ("unknown_proposal_key", self._valid_payload(self._valid_proposal(extra_field="x"))),
            ("blind_verifier_not_pass", self._valid_payload(self._valid_proposal(blind_verifier="FAIL"))),
            ("bad_topic_slug", self._valid_payload(self._valid_proposal(topic_slug="Bad_Slug!"))),
            ("bad_signal_class", self._valid_payload(self._valid_proposal(signal_class="unknown"))),
            ("bad_enforcement_level", self._valid_payload(self._valid_proposal(enforcement_level="hook"))),
            ("bad_verification_prefix", self._valid_payload(self._valid_proposal(verification_cmd="rm -rf /tmp"))),
            ("verification_semicolon", self._valid_payload(self._valid_proposal(verification_cmd="git diff --stat; id"))),
            ("verification_and", self._valid_payload(self._valid_proposal(verification_cmd="git diff --stat && id"))),
            ("verification_pipe", self._valid_payload(self._valid_proposal(verification_cmd="git diff --stat | cat"))),
            ("verification_backtick", self._valid_payload(self._valid_proposal(verification_cmd="git diff --stat `id`"))),
            ("verification_cmdsub", self._valid_payload(self._valid_proposal(verification_cmd="git diff --stat $(id)"))),
            ("verification_redir", self._valid_payload(self._valid_proposal(verification_cmd="git diff --stat > out"))),
            (
                "missing_ablation_offset",
                self._valid_payload(
                    self._valid_proposal(estimated_always_on_token_delta=20, ablation_offset_target="")
                ),
            ),
            (
                "untracked_target",
                self._valid_payload(self._valid_proposal(target_path="random/outside.md")),
            ),
            (
                "blockquote",
                self._valid_payload(self._valid_proposal(pattern_summary="> quoted transcript line here")),
            ),
            (
                "long_quoted_span",
                self._valid_payload(
                    self._valid_proposal(pattern_summary='Saw "' + ("a" * 35) + '" in session.')
                ),
            ),
            (
                "long_code_fence",
                self._valid_payload(
                    self._valid_proposal(proposed_change="```\nl1\nl2\nl3\nl4\nl5\n```")
                ),
            ),
            (
                "url_in_text",
                self._valid_payload(self._valid_proposal(root_cause="See https://example.com/path for details.")),
            ),
            (
                "html_comment",
                self._valid_payload(self._valid_proposal(proposed_change="Note <!-- hidden --> change.")),
            ),
            (
                "granular_timestamp",
                self._valid_payload(self._valid_proposal(pattern_summary="Failed repeatedly at 14:23 in session.")),
            ),
        ]
        for label, payload in bad_payloads:
            with self.subTest(case=label):
                with self.assertRaises(ValueError):
                    self.scanner.validate_proposals_schema(payload, self.tracked_files)

    def test_sanitizer_catches_split_fragment_secrets_pii_entropy_and_attribution(self) -> None:
        runtime_terms = {"janedoe", "workstation99", "j.doe@example.org"}
        high_ent = "aB3$kL9@mN2#pQ7!rT5%xZ8&"
        cases: list[tuple[str, str]] = [
            ("private_key", "-----BEGIN " + "RSA " + "PRIVATE KEY-----"),
            ("aws_key", "AK" + "IA" + "0123456789ABCDEF"),
            ("gh_token", "gh" + "p_" + "A" * 36),
            ("gl_token", "gl" + "pat-" + "b" * 22),
            ("api_sk", "sk" + "-" + "c" * 24),
            ("jwt", "eyJ" + "abcDEF123" + ".eyJ" + "xyz987654" + ".sig" + "123456789"),
            ("env_assign", "DB_PASS" + "WORD=supersecret"),
            ("secret_uri", "o" + "p://vault/item/key"),
            ("email", "alice" + "@" + "corp-example.test"),
            ("url", "ht" + "tps://internal.example.test/api"),
            ("ipv4", "10." + "24." + "8." + "19"),
            ("aws_arn", "arn:aws:" + "iam::123456789012:role/demo"),
            ("account_id", "Account 123456" + "789012 had error"),
            ("raw_uuid", "11111111-" + "2222-3333-4444-555555555555"),
            ("home_path", "/ho" + "me/someuser/repo"),
            ("users_path", "/Us" + "ers/someuser/repo"),
            ("win_path", "C:\\Us" + "ers\\someuser\\repo"),
            ("mnt_path", "/mnt/c/Us" + "ers/someuser/repo"),
            ("runtime_user", "Mentioned janedoe in summary"),
            ("runtime_host", "Observed on workstation99 node"),
            ("forbidden_local", "Environment uses W" + "SL" + "2 bridge"),
            ("entropy", f"Saw token {high_ent} inside output"),
            ("ai_coauthor", "Co-" + "Authored-By: Helper Model"),
            ("ai_generated", "Gen" + "erated by automated model"),
        ]
        for label, bad_text in cases:
            with self.subTest(case=label):
                proposal = self._valid_proposal(pattern_summary=bad_text)
                ok, category = self.scanner.sanitize_proposal(
                    proposal, set(), self.tracked_files, runtime_terms
                )
                self.assertFalse(ok, f"Expected sanitizer to reject {label}")
                self.assertIsNotNone(category)
                assert category is not None
                self.assertNotIn(bad_text, category)

        clean_ok, clean_cat = self.scanner.sanitize_proposal(
            self._valid_proposal(), set(), self.tracked_files, runtime_terms
        )
        self.assertTrue(clean_ok)
        self.assertIsNone(clean_cat)

    def test_auto_blocklist_handles_missing_cli_settings_and_blocks_sibling_slugs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            home.mkdir()
            fake_repo = root / "agent-config"
            (fake_repo / ".local").mkdir(parents=True)
            (fake_repo / ".env.local").write_text("AGY_PRIMARY_WORKSPACE=/work/acme-billing\n", encoding="utf-8")
            (fake_repo / ".local" / "mcp_config.json").write_text(
                json.dumps({"mcpServers": {"fs": {"args": ["/work/zephyr-portal"]}}}),
                encoding="utf-8",
            )
            (fake_repo / ".local" / "privacy-blocklist.txt").write_text(
                "# comment\n\nmeridian-core\n",
                encoding="utf-8",
            )
            # Note: home/.gemini/antigravity-cli/settings.json intentionally absent (ENOENT).
            blocklist = self.scanner.build_auto_blocklist(
                {"/work/orion-payments/src/app.py", str(fake_repo / "shared/AGENTS.md")},
                home,
                fake_repo,
            )
            for slug in ("acme-billing", "zephyr-portal", "meridian-core", "orion-payments"):
                self.assertIn(slug, blocklist)
                proposal = self._valid_proposal(pattern_summary=f"Issue seen in {slug} pipeline.")
                ok, category = self.scanner.sanitize_proposal(proposal, blocklist, self.tracked_files, set())
                self.assertFalse(ok)
                self.assertEqual(category, "blocklist_term")

    def test_scan_and_publish_wire_transcript_workspace_blocklist_in_memory(self) -> None:
        import argparse, contextlib, io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            brain = home / ".gemini" / "antigravity" / "brain"
            state_dir = root / "state"
            old_ts = (self.now_utc - datetime.timedelta(hours=2)).timestamp()
            for idx in (1, 2):
                sdir = brain / f"00000000-0000-0000-0000-00000000000{idx}"
                tx = sdir / ".system_generated" / "logs" / "transcript.jsonl"
                write_jsonl(
                    tx,
                    [
                        {"type": "USER_INPUT", "created_at": "2026-12-28T10:00:00Z", "content": "check"},
                        {
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-12-28T10:01:00Z",
                            "model": "m",
                            "tool_calls": [
                                {"name": "read_file", "args": {"Path": "/work/secret-phoenix-app/main.py"}}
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
            # Workspace slug must NOT exist in state.json.
            self.assertNotIn("secret-phoenix-app", (state_dir / "state.json").read_text(encoding="utf-8"))

            staged = root / "staged.json"
            staged.write_text(
                json.dumps(
                    {
                        "schema_version": "1",
                        "sweep_id": "20261230-120000-11112222",
                        "contributing_sessions": ["desktop:" + "d" * 64],
                        "proposals": [
                            self._valid_proposal(pattern_summary="Repeated issue seen in secret-phoenix-app builds.")
                        ],
                    }
                ),
                encoding="utf-8",
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.scanner.run_publish(
                    self._pub_ns(staged, state_dir, root / "agent-config", home, publish_mode="local")
                )
            self.assertIn("held back: blocklist_term", buf.getvalue())

    def test_validator_and_sanitizer_bypass_regressions(self) -> None:
        # 1. Exact path segment match for agent-config (not substring).
        self.assertIn(
            "secret-client",
            self.scanner._extract_workspace_slugs("/work/secret-client/agent-config-notes/a.py", "agent-config"),
        )
        # 2. Exact tracked-file match for entropy check (not startswith).
        high_ent = "aB3$kL9@mN2#pQ7!rT5%xZ8&"
        ok, cat = self.scanner.sanitize_proposal(
            self._valid_proposal(pattern_summary=f"README.md{high_ent}"),
            set(),
            self.tracked_files,
            set(),
        )
        self.assertFalse(ok)
        self.assertEqual(cat, "high_entropy_token")

        # 3. Compressed IPv6, lowercase Windows path, single-digit hour, Written by credit.
        for label, text in (
            ("compressed_ipv6", "Host fe80::1 timed out"),
            ("lower_win_path", "c:\\users\\bob\\repo\\file.py"),
            ("written_by", "Written by automated model"),
        ):
            with self.subTest(case=label):
                s_ok, _ = self.scanner.sanitize_proposal(
                    self._valid_proposal(pattern_summary=text), set(), self.tracked_files, set()
                )
                self.assertFalse(s_ok)

        # 4. verification_cmd prefix boundary and &, $, \x00 rejection + single-digit hour.
        for bad_cmd in (
            "python3 -m unittest_evil",
            "git diff --stat & id",
            "git diff --stat $HOME",
            "git diff --stat\x00id",
        ):
            with self.subTest(cmd=bad_cmd):
                with self.assertRaises(ValueError):
                    self.scanner.validate_proposals_schema(
                        {
                            "schema_version": "1",
                            "sweep_id": "20261230-120000-abcdef01",
                            "contributing_sessions": ["desktop:" + "a" * 64],
                            "proposals": [self._valid_proposal(verification_cmd=bad_cmd)],
                        },
                        self.tracked_files,
                    )
        with self.assertRaises(ValueError):
            self.scanner.validate_proposals_schema(
                {
                    "schema_version": "1",
                    "sweep_id": "20261230-120000-abcdef01",
                    "contributing_sessions": ["desktop:" + "a" * 64],
                    "proposals": [self._valid_proposal(pattern_summary="Failed at 9:30 repeatedly")],
                },
                self.tracked_files,
            )

    def test_critical_2_ephemeral_blocklist_fails_closed(self) -> None:
        import contextlib, io

        for case in ("corrupt_json", "non_list_terms", "symlink"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                state_dir = root / "state"
                self.scanner.open_state_dir(state_dir)
                bl_path = state_dir / "last-scan-blocklist.json"
                if case == "corrupt_json":
                    bl_path.write_text("{corrupt", encoding="utf-8")
                    bl_path.chmod(0o600)
                elif case == "non_list_terms":
                    self.scanner.save_json_atomic(bl_path, {"terms": "secret-phoenix-app"})
                else:
                    target = root / "outside.json"
                    target.write_text(json.dumps({"terms": []}), encoding="utf-8")
                    bl_path.symlink_to(target)

                staged = root / "staged.json"
                self._write_staged(
                    staged,
                    [self._valid_proposal("bl-fail-closed", pattern_summary="Hit secret-phoenix-app error.")],
                    "20261230-120000-00000003",
                    ["desktop:" + "b" * 64],
                )
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = self.scanner.run_publish(
                        self._pub_ns(staged, state_dir, root / "r", root / "h", publish_mode="local")
                    )
                self.assertNotEqual(rc, 0)
                self.assertIn("held back: ephemeral_blocklist_error", buf.getvalue())
                reports_dir = state_dir / "reports"
                self.assertEqual(list(reports_dir.glob("*.md")) if reports_dir.exists() else [], [])

    def test_important_7_trailing_newline_regexes_rejected(self) -> None:
        self.assertIsNone(self.scanner.ISSUE_REPO_RE.match("octo/repo\n"))
        self.assertIsNone(self.scanner.TOPIC_SLUG_RE.match("valid-slug\n"))
        self.assertIsNone(self.scanner.ALLOWED_NEW_TARGET_RES[0].match("shared/skills/foo/SKILL.md\n"))
        self.assertIsNone(self.scanner.ALLOWED_NEW_TARGET_RES[1].match("antigravity/.agents/rules/foo.md\n"))

        for field, bad_val in (
            ("sweep_id", "20261230-120000-abcdef01\n"),
            ("target_anchor", "audit-dimensions\n"),
            ("topic_slug", "valid-slug\n"),
        ):
            payload = {
                "schema_version": "1",
                "sweep_id": "20261230-120000-abcdef01",
                "contributing_sessions": ["desktop:" + "a" * 64],
                "proposals": [self._valid_proposal()],
            }
            if field == "sweep_id":
                payload["sweep_id"] = bad_val
            else:
                payload["proposals"][0][field] = bad_val
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.scanner.validate_proposals_schema(payload, self.tracked_files)

    def test_safe_minors_ipv6_and_written_by_prose(self) -> None:
        for bad_text in ("Loopback ::1 refused", "Link-local fe80:: seen", "Written by Claude"):
            with self.subTest(bad=bad_text):
                ok, _ = self.scanner.sanitize_proposal(
                    self._valid_proposal(pattern_summary=bad_text), set(), self.tracked_files, set()
                )
                self.assertFalse(ok)
        for good_text in (
            "Matches fp:v1:aabbccdd in marker checks.",
            "Documented std::vector guidance for callers.",
            "Written by the maintainer in docs.",
        ):
            with self.subTest(good=good_text):
                ok, cat = self.scanner.sanitize_proposal(
                    self._valid_proposal(pattern_summary=good_text), set(), self.tracked_files, set()
                )
                self.assertTrue(ok, f"Unexpected rejection for {good_text!r}: {cat}")
        fp_ok, fp_cat = self.scanner.sanitize_proposal(
            self._valid_proposal(pattern_summary="Matches fp:v1:0123456789abcdef in marker checks."),
            set(),
            self.tracked_files,
            set(),
        )
        self.assertFalse(fp_ok)
        self.assertNotEqual(fp_cat, "ipv6")

    def test_final_review_target_line_re_matches_stripped_rendered_body(self) -> None:
        proposal = self._valid_proposal("target-re-match")
        fp = self.scanner.compute_fingerprint(
            proposal["target_path"], proposal["target_anchor"], proposal["topic_slug"]
        )
        rendered = self.scanner.render_issue_body(proposal, fp)
        stripped = "\n".join(
            line
            for line in rendered.splitlines()
            if "Fingerprint:" not in line and "learn-brain-sweep:fp=" not in line
        )
        matched = self.scanner.match_existing_issue(
            proposal, fp, [{"number": 42, "state": "open", "body": stripped}]
        )
        self.assertIsNotNone(matched)
        assert matched is not None
        self.assertEqual(matched["number"], 42)

        no_backticks = (
            f"Target: {proposal['target_path']} (anchor: {proposal['target_anchor']})\n"
            f"Topic: {proposal['topic_slug']}\n"
        )
        matched_plain = self.scanner.match_existing_issue(
            proposal, fp, [{"number": 43, "state": "open", "body": no_backticks}]
        )
        self.assertIsNotNone(matched_plain)
        assert matched_plain is not None
        self.assertEqual(matched_plain["number"], 43)

        no_anchor = f"Target: `{proposal['target_path']}`\nTopic: `{proposal['topic_slug']}`\n"
        matched_no_anchor = self.scanner.match_existing_issue(
            proposal, fp, [{"number": 44, "state": "open", "body": no_anchor}]
        )
        self.assertIsNotNone(matched_no_anchor)
        assert matched_no_anchor is not None
        self.assertEqual(matched_no_anchor["number"], 44)

        wrong_prefix = (
            f"Target: `{proposal['target_path']}.bak` (anchor: `{proposal['target_anchor']}`)\n"
            f"Topic: `{proposal['topic_slug']}`\n"
        )
        self.assertIsNone(
            self.scanner.match_existing_issue(
                proposal, fp, [{"number": 45, "state": "open", "body": wrong_prefix}]
            )
        )

    def test_audit_blocklist_monorepo_paths_and_symlink_proposals_and_cwd_root(self) -> None:
        import contextlib, io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_repo = root / "agent-config"
            (fake_repo / "antigravity" / ".local").mkdir(parents=True)
            (fake_repo / "antigravity" / ".env.local").write_text(
                'AGY_PRIMARY_WORKSPACE="/work/secret-aurora-app"\n', encoding="utf-8"
            )
            (fake_repo / "antigravity" / ".local" / "mcp_config.json").write_text(
                json.dumps({"mcpServers": {"fs": {"args": ["-y", "srv", "/work/secret-mercury-svc"]}}}),
                encoding="utf-8",
            )
            terms = self.scanner.build_auto_blocklist(set(), root / "empty-home", fake_repo)
            self.assertIn("secret-aurora-app", terms)
            self.assertIn("secret-mercury-svc", terms)

            # Symlinked --proposals-file must fail closed without publishing.
            state_dir = root / "state"
            target = root / "real_proposals.json"
            self._write_staged(
                target,
                [self._valid_proposal("sym-prop")],
                "20261230-130000-00000001",
                ["desktop:" + "a" * 64],
            )
            sym_proposals = root / "sym_proposals.json"
            sym_proposals.symlink_to(target)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = self.scanner.run_publish(
                    self._pub_ns(sym_proposals, state_dir, fake_repo, root / "h", publish_mode="local")
                )
            self.assertNotEqual(rc, 0)
            self.assertIn("held back: schema_validation", buf.getvalue())
            self.assertFalse((state_dir / "reports").exists())

            # _default_repo_root resolves monorepo root independently of CWD.
            self.assertEqual(self.scanner._default_repo_root(), REPO_ROOT)
            parser = self.scanner.build_parser()
            scan_args = parser.parse_args(["scan", "--repo-root", str(fake_repo)])
            pub_args = parser.parse_args(["publish", "--proposals-file", str(target), "--repo-root", str(fake_repo)])
            self.assertEqual(scan_args.repo_root, fake_repo)
            self.assertEqual(pub_args.repo_root, fake_repo)


if __name__ == "__main__":
    unittest.main()
