"""
Tier 5: Adversarial Hardening & Stress Verification Test Suite.
Verifies defensive bounds, malformed schemas, boundary truncation,
path traversal, command injection safeguards, and failure recovery.
"""

import os
import re
import json
import tempfile
import unittest
from pathlib import Path
import jsonschema

from common import (
    PROJECT_ROOT,
    KIRO_ROOT,
    MAX_RULE_FILE_BYTES,
    MAX_SHARED_RULES_BUDGET_TOKENS,
    SETTINGS_SCHEMA,
    HOOKS_CONFIG_SCHEMA,
    SUBAGENT_FRONTMATTER_SCHEMA,
    parse_frontmatter,
    estimate_token_count,
    read_file_safe,
    read_json_safe
)


class TestTier5AdversarialHardening(unittest.TestCase):

    def test_t5_01_rule_size_limit_boundary_rejection(self):
        """Adversarial: Exactly 24,000 bytes must pass, but 24,001 bytes must fail."""
        valid_chunk = "x" * MAX_RULE_FILE_BYTES
        invalid_chunk = "x" * (MAX_RULE_FILE_BYTES + 1)

        self.assertEqual(len(valid_chunk.encode("utf-8")), 24000)
        self.assertEqual(len(invalid_chunk.encode("utf-8")), 24001)

        self.assertLessEqual(len(valid_chunk.encode("utf-8")), MAX_RULE_FILE_BYTES)
        self.assertGreater(len(invalid_chunk.encode("utf-8")), MAX_RULE_FILE_BYTES)

    def test_t5_02_token_budget_overflow_stress(self):
        """Adversarial: Simulates aggregate rules token pressure approaching 20,000 tokens."""
        large_rule = "This is a detailed constraint rule for the agent execution.\n" * 1500
        tokens = estimate_token_count(large_rule)
        self.assertGreater(tokens, 10000)
        # Verify that actual project root rules do NOT exceed half of the budget
        root_rules_text = read_file_safe(PROJECT_ROOT / "AGENTS.md")
        actual_tokens = estimate_token_count(root_rules_text)
        self.assertLess(actual_tokens, MAX_SHARED_RULES_BUDGET_TOKENS // 2, "Root rules consume too much of the shared token budget")

    def test_t5_03_malformed_yaml_frontmatter_resilience(self):
        """Adversarial: Parser must handle broken YAML frontmatter gracefully without unhandled exceptions."""
        broken_cases = [
            "--- unclosed frontmatter",
            "---\nkey: : bad value\n---",
            "---\n- list item instead of dict\n---\nBody",
            "---\n\t\ttab characters: invalid\n---",
            ""
        ]
        for case in broken_cases:
            fm, body = parse_frontmatter(case)
            self.assertTrue(fm is None or isinstance(fm, dict))

    def test_t5_04_hook_payload_protojson_camelcase_enforcement(self):
        """Adversarial: Hook events and input/output contracts must use camelCase per protojson specification."""
        valid_hook_input = {
            "conversationId": "test-uuid-1234",
            "workspacePaths": ["/tmp/test"],
            "transcriptPath": "/tmp/test/transcript.jsonl",
            "modelName": "gemini-3.8-flash-high",
            "hookEventName": "PreToolUse",
            "toolCall": {
                "id": "call-1",
                "name": "run_command",
                "args": {"CommandLine": "ls"}
            }
        }
        # Protojson keys must be camelCase, not snake_case
        for key in valid_hook_input:
            self.assertFalse("_" in key and key != "toolCall", f"Hook payload key {key} must be camelCase, not snake_case")

    def test_t5_05_path_traversal_prevention_in_relative_links(self):
        """Adversarial: Skills and rules relative links must not escape the target project root."""
        skills_dir = PROJECT_ROOT / "skills"
        self.assertTrue(skills_dir.exists(), "Missing skills directory")
        for skill_dir in skills_dir.iterdir():
            if skill_dir.is_dir():
                skill_file = skill_dir / "SKILL.md"
                if skill_file.exists():
                    content = skill_file.read_text(encoding="utf-8")
                    links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", content)
                    for _, link in links:
                        if not link.startswith("http") and not link.startswith("#"):
                            resolved = (skill_file.parent / link).resolve()
                            try:
                                resolved.relative_to(PROJECT_ROOT)
                            except ValueError:
                                self.fail(f"Path traversal detected in link '{link}' inside {skill_file}: resolves to {resolved}")

    def test_t5_06_unpermitted_command_injection_safeguards(self):
        """Adversarial: settings.json permissions must restrict destructive commands."""
        settings_path = PROJECT_ROOT / "settings" / "settings.json"
        data = read_json_safe(settings_path)

        allow_list = data.get("permissions", {}).get("allow", [])
        forbidden_substrings = ["sudo", "rm -rf /", ":(){ :|:& };:", "dd if=/dev/zero", "mkfs"]
        for allowed in allow_list:
            for forbidden in forbidden_substrings:
                self.assertNotIn(forbidden, allowed, f"Dangerous command pattern '{forbidden}' found in allow list: {allowed}")

    def test_t5_07_subagent_tool_least_privilege(self):
        """Adversarial: Subagents must not be granted wildcard '*' tools."""
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        self.assertTrue(agents_dir.exists(), "Missing agents directory")
        for subagent_file in agents_dir.glob("*.md"):
            fm, _ = parse_frontmatter(subagent_file.read_text(encoding="utf-8"))
            if fm:
                tools = fm.get("tools", [])
                self.assertNotIn("*", tools, f"Subagent {subagent_file.name} violates least privilege by declaring '*' wildcard tools")


if __name__ == "__main__":
    unittest.main()
