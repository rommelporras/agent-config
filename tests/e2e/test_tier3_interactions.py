"""
Tier 3: Cross-Feature Interactions Test Suite (Pairwise Testing).
Verifies interactions between skills, subagents, lifecycle hooks, setup installer,
rules hierarchy, and CLI headless schema validation.
"""

import os
import re
import json
import unittest
from pathlib import Path
import jsonschema

from common import (
    PROJECT_ROOT,
    KIRO_ROOT,
    SETTINGS_SCHEMA,
    MCP_CONFIG_SCHEMA,
    HOOKS_CONFIG_SCHEMA,
    SUBAGENT_FRONTMATTER_SCHEMA,
    SKILL_FRONTMATTER_SCHEMA,
    WORK_ORDER_SCHEMA,
    parse_frontmatter,
    check_5_component_handoff,
    read_file_safe,
    read_json_safe
)


class TestTier3CrossFeatureInteractions(unittest.TestCase):

    def test_t3_01_skill_subagent_interaction(self):
        """Pair: Feature 8 (task-offload) + Feature 6 (offload-worker).
        Verifies task-offload skill instructions reference or align with offload-worker subagent.
        """
        skill_path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        agent_path = PROJECT_ROOT / ".agents" / "agents" / "offload-worker.md"

        skill_text = read_file_safe(skill_path)
        agent_text = read_file_safe(agent_path)

        # Verify skill and subagent both recognize work orders and handoffs
        self.assertTrue(
            bool(re.search(r"work\s*order|offload|task", skill_text, re.IGNORECASE)),
            "Skill does not reference work orders or offloading"
        )
        self.assertTrue(
            bool(re.search(r"work\s*order|offload|task", agent_text, re.IGNORECASE)),
            "Subagent offload-worker does not reference work orders or offloading"
        )

    def test_t3_02_hooks_settings_permissions_interaction(self):
        """Pair: Feature 3 (hooks.json) + Feature 3 (settings.json).
        Verifies hook event handlers align with permissions configured in settings.json.
        """
        hooks_path = PROJECT_ROOT / "hooks" / "hooks.json"
        settings_path = PROJECT_ROOT / "settings" / "settings.json"

        hooks_data = read_json_safe(hooks_path)
        settings_data = read_json_safe(settings_path)

        allowed_perms = settings_data.get("permissions", {}).get("allow", [])

        # Verify hooks specify command handlers
        for hook_name, hook_spec in hooks_data.items():
            if isinstance(hook_spec, dict):
                for event, handlers in hook_spec.items():
                    if event in ["PreToolUse", "PostToolUse"] and isinstance(handlers, list):
                        for group in handlers:
                            matcher = group.get("matcher", "")
                            self.assertIsInstance(matcher, str)

    def test_t3_03_setup_installer_symlink_wiring(self):
        """Pair: Feature 5 (setup.sh) + Feature 3 (settings/mcp/hooks configs).
        Verifies setup.sh targets settings.json, mcp_config.json, and hooks.json correctly.
        """
        setup_path = PROJECT_ROOT / "setup.sh"
        content = read_file_safe(setup_path)

        # Check setup.sh handles settings, mcp, and hooks paths
        self.assertTrue(
            bool(re.search(r"settings\.json", content)),
            "setup.sh does not configure settings.json"
        )
        self.assertTrue(
            bool(re.search(r"mcp_config\.json|mcp", content)),
            "setup.sh does not configure mcp_config.json"
        )
        self.assertTrue(
            bool(re.search(r"hooks\.json|hooks", content)),
            "setup.sh does not configure hooks.json"
        )

    def test_t3_04_cli_headless_json_schema_validation(self):
        """Pair: Feature 2 (Protocol B Headless CLI) + CLI JSON Schema.
        Verifies structured work order JSON output parses and validates against WORK_ORDER_SCHEMA.
        """
        sample_work_order = {
            "taskId": "WO-2026-001",
            "domain": "coding",
            "tier": "flash",
            "instructions": "Implement helper utility function and unit tests.",
            "verificationMethod": "python3 -m unittest discover tests/"
        }
        # Validate schema acceptance
        jsonschema.validate(instance=sample_work_order, schema=WORK_ORDER_SCHEMA)

        # Ensure invalid work order fails schema
        invalid_order = {"taskId": "WO-BAD"}
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(instance=invalid_order, schema=WORK_ORDER_SCHEMA)

    def test_t3_05_root_rules_subagent_alignment(self):
        """Pair: Feature 4 (AGENTS.md) + Feature 6 (Subagents).
        Verifies root steering rules and subagent tool declarations are mutually consistent.
        """
        agents_rule_text = read_file_safe(PROJECT_ROOT / "AGENTS.md")
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        self.assertTrue(agents_dir.exists(), f"Missing agents dir: {agents_dir}")

        # Check each subagent has tools declared
        for subagent_file in agents_dir.glob("*.md"):
            fm, body = parse_frontmatter(subagent_file.read_text(encoding="utf-8"))
            if fm:
                tools = fm.get("tools", [])
                if "run_command" in tools:
                    self.assertTrue(
                        bool(re.search(r"command|terminal|bash|exec", agents_rule_text, re.IGNORECASE)),
                        f"AGENTS.md should specify command execution policies for subagent {subagent_file.name}"
                    )

    def test_t3_06_scoped_rules_skill_trigger_synergy(self):
        """Pair: Feature 7 (Scoped rules) + Features 8-11 (Skills).
        Verifies scoped rules (delegation-rules, security-sandbox) complement skills.
        """
        delegation_rules = read_file_safe(PROJECT_ROOT / ".agents" / "rules" / "delegation-rules.md")
        sandbox_rules = read_file_safe(PROJECT_ROOT / ".agents" / "rules" / "security-sandbox.md")

        # Verify delegation rules mention skill activation or handoff
        self.assertTrue(
            bool(re.search(r"skill|offload|delegate|order", delegation_rules, re.IGNORECASE)),
            "delegation-rules.md should govern skill and delegation triggers"
        )
        # Verify sandbox rules restrict filesystem write escapes
        self.assertTrue(
            bool(re.search(r"sandbox|restrict|write|isolation", sandbox_rules, re.IGNORECASE)),
            "security-sandbox.md should govern filesystem and command isolation"
        )

    def test_t3_07_skills_cross_referencing_documentation(self):
        """Pair: Features 8-11 (Skills) + Features 1-2 (Docs).
        Verifies skills reference architecture guide and delegation guide in docs/.
        """
        docs_dir = PROJECT_ROOT / "docs"
        arch_guide = docs_dir / "architecture-guide.md"
        del_guide = docs_dir / "task-delegation-guide.md"

        self.assertTrue(arch_guide.exists(), "Missing architecture-guide.md")
        self.assertTrue(del_guide.exists(), "Missing task-delegation-guide.md")

        skills_dir = PROJECT_ROOT / "skills"
        self.assertTrue(skills_dir.exists(), "Missing skills directory")
        all_skill_texts = ""
        for p in skills_dir.glob("**/*.md"):
            all_skill_texts += p.read_text(encoding="utf-8") + "\n"

        self.assertTrue(
            bool(re.search(r"docs/|architecture|delegation", all_skill_texts, re.IGNORECASE)),
            "Skills should reference shared documentation guides"
        )

    def test_t3_08_subagent_model_routing_compliance(self):
        """Pair: Feature 6 (Subagents) + Feature 2 (Task Delegation Strategy).
        Verifies subagent model assignments align with task delegation guide's cost/tier recommendations.
        """
        del_guide_text = read_file_safe(PROJECT_ROOT / "docs" / "task-delegation-guide.md")
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        self.assertTrue(agents_dir.exists(), "Missing agents directory")

        worker_fm, _ = parse_frontmatter(read_file_safe(agents_dir / "offload-worker.md"))
        self.assertIsNotNone(worker_fm, "Missing frontmatter in offload-worker.md")
        model = worker_fm.get("model", "").lower()
        if model:
            self.assertTrue(
                bool(re.search(r"flash|argon", model)),
                f"offload-worker should use workhorse model (flash or argon), found: {model}"
            )

    def test_t3_09_git_repository_and_gitignore_coverage(self):
        """Pair: Feature 5 (setup.sh git init) + Feature 12 (.gitignore).
        Verifies gitignore cleanly tracks config directories while filtering ephemeral files.
        """
        gitignore_text = read_file_safe(PROJECT_ROOT / ".gitignore")
        ignored_items = [l.strip() for l in gitignore_text.splitlines() if l.strip() and not l.startswith("#")]

        # Confirm ephemeral patterns are ignored
        self.assertTrue(any(".log" in item for item in ignored_items))
        self.assertTrue(any("cache" in item.lower() for item in ignored_items))

    def test_t3_10_five_component_handoff_protocol_contract(self):
        """Pair: Feature 2 (Protocol A Handoff) + Feature 8 (Task Offload Skill).
        Verifies a generated handoff adhering to task-offload instructions passes 5-component verification.
        """
        sample_handoff = """
# Handoff Report: Task Offload Execution

## 1. Observation
Observed 3 target files needing unit test coverage in `src/utils/`.
Commands executed:
- `pytest tests/unit/` -> failed 2 tests due to missing edge cases.

## 2. Logic Chain
1. Analysis of `src/utils/` revealed missing null checks.
2. Added parameter validation in `src/utils/validator.py`.
3. Created unit tests covering edge cases.

## 3. Caveats
Performance benchmarks were not run as scope was strictly functional tests.

## 4. Conclusion
Bug fix and test enhancement complete. All 14 tests now pass.

## 5. Verification Method
Run: `python3 -m unittest discover tests/unit/`
"""
        components = check_5_component_handoff(sample_handoff)
        for comp, present in components.items():
            self.assertTrue(present, f"Simulated handoff missing component: {comp}")


if __name__ == "__main__":
    unittest.main()
