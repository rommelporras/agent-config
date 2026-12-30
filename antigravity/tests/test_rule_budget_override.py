"""Contract tests for dynamic rule discovery, setup.sh header extraction, and budget overrides."""

import datetime
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from hygiene_helpers import (
    collect_always_on_rule_texts,
    extract_rendered_shared_header,
    validate_rule_budget_override,
)
from schemas import (
    DEFAULT_MAX_COMBINED_RULE_TOKENS,
    DEFAULT_MAX_GLOBAL_RULE_TOKENS,
    MONOREPO_ROOT,
)


class TestRuleBudgetOverrideContract(unittest.TestCase):
    """Verify dynamic always-on rule discovery, rendered header sync, and expiring overrides."""

    @staticmethod
    def _valid_override_payload(
        global_cap: int = 3400,
        combined_cap: int = 4150,
    ) -> dict[str, Any]:
        return {
            "approved_global_cap": global_cap,
            "approved_combined_cap": combined_cap,
            "ablation_audit_ref": "PR #42",
            "rejected_alternatives": {
                "mechanical_check": "Cross-repo judgment invariant cannot be expressed as a shell deny rule.",
                "on_demand_skill": "Must apply on every turn before any skill trigger phrase is invoked.",
                "model_decision_rule": "Missed activation risks violating repository isolation on turn zero.",
            },
            "approved_by_human_pr": "#42",
            "approved_on": "2026-12-29",
            "expires_on": "2027-03-29",
        }

    def test_dynamic_discovery_includes_extra_always_on_and_root_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "antigravity"
            rules = proj / ".agents" / "rules"
            shared = root / "shared"
            rules.mkdir(parents=True)
            shared.mkdir(parents=True)

            (shared / "AGENTS.md").write_text("SHARED_RULE_MARKER\n", encoding="utf-8")
            (proj / "AGENTS.md").write_text("PROJ_AGENTS_MARKER\n", encoding="utf-8")
            (proj / "GEMINI.md").write_text("PROJ_GEMINI_MARKER\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("ROOT_AGENTS_MARKER\n", encoding="utf-8")
            (root / "GEMINI.md").write_text("ROOT_GEMINI_MARKER\n", encoding="utf-8")
            (rules / "antigravity-workflow.md").write_text(
                "---\ntrigger: always_on\n---\n\nWORKFLOW_RULE_MARKER\n",
                encoding="utf-8",
            )
            (rules / "shared-standards.md").write_text(
                "---\ntrigger: always_on\n---\n\nSHARED_RULE_MARKER\n",
                encoding="utf-8",
            )
            (rules / "extra-always.md").write_text(
                "---\ntrigger: always_on\n---\n\nEXTRA_ALWAYS_MARKER\n",
                encoding="utf-8",
            )
            (rules / "extra-decision.md").write_text(
                "---\ntrigger: model_decision\n---\n\nEXTRA_DECISION_MARKER\n",
                encoding="utf-8",
            )
            (rules / "extra-glob.md").write_text(
                "---\ntrigger: glob\n---\n\nEXTRA_GLOB_MARKER\n",
                encoding="utf-8",
            )
            (rules / "extra-manual.md").write_text(
                "---\ntrigger: manual\n---\n\nEXTRA_MANUAL_MARKER\n",
                encoding="utf-8",
            )
            (root / "setup.sh").write_text(
                (MONOREPO_ROOT / "setup.sh").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            global_text, combined_text = collect_always_on_rule_texts(root, proj)

            self.assertEqual(global_text.count("SHARED_RULE_MARKER"), 1)
            self.assertEqual(combined_text.count("SHARED_RULE_MARKER"), 1)
            for marker in ("WORKFLOW_RULE_MARKER", "EXTRA_ALWAYS_MARKER", "GENERATED FILE"):
                self.assertIn(marker, global_text)
                self.assertIn(marker, combined_text)
            for excluded in ("EXTRA_DECISION_MARKER", "EXTRA_GLOB_MARKER", "EXTRA_MANUAL_MARKER"):
                self.assertNotIn(excluded, global_text)
                self.assertNotIn(excluded, combined_text)
            for combined_only in ("PROJ_AGENTS_MARKER", "PROJ_GEMINI_MARKER", "ROOT_AGENTS_MARKER", "ROOT_GEMINI_MARKER"):
                self.assertNotIn(combined_only, global_text)
                self.assertIn(combined_only, combined_text)

    def test_extract_rendered_shared_header_matches_setup_sh(self) -> None:
        header = extract_rendered_shared_header(MONOREPO_ROOT / "setup.sh")
        self.assertTrue(header.startswith("---\ntrigger: always_on\n---"))
        self.assertIn("GENERATED FILE", header)
        self.assertTrue(header.endswith("\n\n"))
        self.assertEqual(len(header.encode("utf-8")), 128)

    def test_override_validator_accepts_default_caps_without_comment(self) -> None:
        validate_rule_budget_override(
            "# Architecture\nNo override block here.\n",
            DEFAULT_MAX_GLOBAL_RULE_TOKENS,
            DEFAULT_MAX_COMBINED_RULE_TOKENS,
            datetime.date(2026, 12, 30),
        )

    def test_override_validator_accepts_valid_90_day_lockstep_override(self) -> None:
        payload = self._valid_override_payload(3400, 4150)
        doc = f"<!-- rule-budget-override: {json.dumps(payload)} -->\n"
        validate_rule_budget_override(doc, 3400, 4150, datetime.date(2027, 1, 15))

    def test_override_validator_rejects_all_invalid_cases(self) -> None:
        today = datetime.date(2027, 1, 15)
        valid_json = json.dumps(self._valid_override_payload(3400, 4150))

        def make_doc(mutator: Any) -> str:
            data = self._valid_override_payload(3400, 4150)
            mutator(data)
            return f"<!-- rule-budget-override: {json.dumps(data)} -->\n"

        invalid_cases: list[tuple[str, str, int, int, datetime.date]] = [
            ("missing_comment_combined", "# No override\n", 3300, 4001, today),
            ("missing_comment_global", "# No override\n", 3301, 4000, today),
            (
                "duplicate_comments",
                f"<!-- rule-budget-override: {valid_json} -->\n<!-- rule-budget-override: {valid_json} -->\n",
                3400,
                4150,
                today,
            ),
            ("global_cap_mismatch", f"<!-- rule-budget-override: {valid_json} -->\n", 3401, 4150, today),
            ("combined_cap_mismatch", f"<!-- rule-budget-override: {valid_json} -->\n", 3400, 4151, today),
            (
                "global_above_hard_cap",
                make_doc(lambda d: d.update(approved_global_cap=3701)),
                3701,
                4150,
                today,
            ),
            (
                "combined_above_hard_cap",
                make_doc(lambda d: d.update(approved_combined_cap=4501)),
                3400,
                4501,
                today,
            ),
            (
                "short_rejected_alternative",
                make_doc(lambda d: d["rejected_alternatives"].update(mechanical_check="too short")),
                3400,
                4150,
                today,
            ),
            (
                "placeholder_tbd",
                make_doc(lambda d: d["rejected_alternatives"].update(on_demand_skill="TBD")),
                3400,
                4150,
                today,
            ),
            (
                "placeholder_todo",
                make_doc(lambda d: d["rejected_alternatives"].update(on_demand_skill="TODO")),
                3400,
                4150,
                today,
            ),
            (
                "placeholder_na",
                make_doc(lambda d: d["rejected_alternatives"].update(on_demand_skill="N/A")),
                3400,
                4150,
                today,
            ),
            (
                "placeholder_none",
                make_doc(lambda d: d["rejected_alternatives"].update(model_decision_rule="none")),
                3400,
                4150,
                today,
            ),
            (
                "placeholder_word",
                make_doc(lambda d: d["rejected_alternatives"].update(model_decision_rule="placeholder")),
                3400,
                4150,
                today,
            ),
            (
                "placeholder_repeated_chars",
                make_doc(lambda d: d["rejected_alternatives"].update(mechanical_check="a" * 25)),
                3400,
                4150,
                today,
            ),
            (
                "invalid_ablation_audit_ref",
                make_doc(lambda d: d.update(ablation_audit_ref="some-doc")),
                3400,
                4150,
                today,
            ),
            (
                "invalid_human_pr_ref",
                make_doc(lambda d: d.update(approved_by_human_pr="approved")),
                3400,
                4150,
                today,
            ),
            (
                "expires_over_90_days",
                make_doc(lambda d: d.update(expires_on="2027-03-30")),
                3400,
                4150,
                today,
            ),
            (
                "expires_before_approved",
                make_doc(lambda d: d.update(expires_on="2026-12-28")),
                3400,
                4150,
                today,
            ),
            (
                "future_approved_on",
                make_doc(lambda d: d.update(approved_on="2027-01-16", expires_on="2027-03-30")),
                3400,
                4150,
                today,
            ),
            (
                "expired_override",
                f"<!-- rule-budget-override: {valid_json} -->\n",
                3400,
                4150,
                datetime.date(2027, 3, 30),
            ),
            ("malformed_json", "<!-- rule-budget-override: {bad json -->\n", 3400, 4150, today),
            (
                "malformed_plus_valid_comment",
                f"<!-- rule-budget-override: not-json -->\n<!-- rule-budget-override: {valid_json} -->\n",
                3400,
                4150,
                today,
            ),
            (
                "bool_global_cap",
                make_doc(lambda d: d.update(approved_global_cap=True)),
                3400,
                4150,
                today,
            ),
            (
                "bool_combined_cap",
                make_doc(lambda d: d.update(approved_combined_cap=True)),
                3400,
                4150,
                today,
            ),
            (
                "missing_rejected_alt_key",
                make_doc(lambda d: d["rejected_alternatives"].pop("mechanical_check")),
                3400,
                4150,
                today,
            ),
            (
                "week_iso_date",
                make_doc(lambda d: d.update(approved_on="2026-W53-2")),
                3400,
                4150,
                today,
            ),
            (
                "compact_iso_date",
                make_doc(lambda d: d.update(approved_on="20261229", expires_on="20270329")),
                3400,
                4150,
                today,
            ),
            (
                "invalid_calendar_date",
                make_doc(lambda d: d.update(approved_on="2026-02-30")),
                3400,
                4150,
                today,
            ),
            (
                "repeated_placeholder_word",
                make_doc(lambda d: d["rejected_alternatives"].update(mechanical_check="placeholder placeholder placeholder")),
                3400,
                4150,
                today,
            ),
            (
                "multiline_pr_ref",
                make_doc(lambda d: d.update(ablation_audit_ref="PR\n#42")),
                3400,
                4150,
                today,
            ),
            (
                "zero_pr_ref",
                make_doc(lambda d: d.update(approved_by_human_pr="#0")),
                3400,
                4150,
                today,
            ),
            (
                "unknown_override_key",
                make_doc(lambda d: d.update(foo="bar")),
                3400,
                4150,
                today,
            ),
        ]

        for name, doc, g_cap, c_cap, check_date in invalid_cases:
            with self.subTest(case=name), self.assertRaises(AssertionError):
                validate_rule_budget_override(doc, g_cap, c_cap, check_date)

        # Boundary equalities must be accepted.
        same_day_doc = make_doc(lambda d: d.update(approved_on="2026-12-29", expires_on="2026-12-29"))
        validate_rule_budget_override(same_day_doc, 3400, 4150, datetime.date(2026, 12, 29))
        validate_rule_budget_override(
            f"<!-- rule-budget-override: {valid_json} -->\n",
            3400,
            4150,
            datetime.date(2027, 3, 29),
        )


if __name__ == "__main__":
    unittest.main()
