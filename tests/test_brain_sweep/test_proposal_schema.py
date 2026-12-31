"""Proposal schema validation, trailing-newline regexes, and rendered target line tests."""

from __future__ import annotations

import unittest
from typing import Any

from .fixtures import BrainSweepTestCase


class TestBrainSweepProposalSchema(BrainSweepTestCase):
    """Proposal schema validation, trailing-newline regexes, and rendered target line tests."""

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
            with self.subTest(case=label), self.assertRaises(ValueError):
                self.scanner.validate_proposals_schema(payload, self.tracked_files)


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
            proposals_list: list[dict[str, Any]] = [self._valid_proposal()]
            payload: dict[str, Any] = {
                "schema_version": "1",
                "sweep_id": "20261230-120000-abcdef01",
                "contributing_sessions": ["desktop:" + "a" * 64],
                "proposals": proposals_list,
            }
            if field == "sweep_id":
                payload["sweep_id"] = bad_val
            else:
                proposals_list[0][field] = bad_val
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.scanner.validate_proposals_schema(payload, self.tracked_files)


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


if __name__ == "__main__":
    unittest.main()
