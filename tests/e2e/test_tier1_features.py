"""
Tier 1: Feature Coverage Test Suite.
Verifies basic functionality, existence, and syntax for all 15 features in PROJECT.md.
Each feature has >= 5 test cases.
"""

import os
import re
import json
import stat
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
    RULE_FRONTMATTER_SCHEMA,
    parse_frontmatter,
    check_5_component_handoff,
    read_file_safe,
    read_json_safe
)


class TestTier1FeatureCoverage(unittest.TestCase):

    # --------------------------------------------------------------------------
    # Feature 1: Architectural Analysis Document (docs/architecture-guide.md)
    # --------------------------------------------------------------------------
    def test_f1_01_architecture_guide_exists(self):
        """F1: docs/architecture-guide.md must exist and be a regular file."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        self.assertTrue(path.exists(), f"Missing architectural guide: {path}")
        self.assertTrue(path.is_file(), f"Not a regular file: {path}")
        self.assertGreater(path.stat().st_size, 200, "File is too small/empty")

    def test_f1_02_cli_version_analyzed(self):
        """F1: docs/architecture-guide.md must analyze Antigravity CLI version capabilities."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"v1\.5|Antigravity\s+CLI", content, re.IGNORECASE)),
            "Architectural guide does not mention Antigravity CLI version or capabilities"
        )

    def test_f1_03_three_tier_hierarchy_documented(self):
        """F1: docs/architecture-guide.md must describe 3-tier customization hierarchy."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(path)
        self.assertIn(".agents", content, "Missing reference to project .agents customization tier")
        self.assertTrue(
            "GEMINI.md" in content or "AGENTS.md" in content,
            "Missing reference to root rules tier (GEMINI.md / AGENTS.md)"
        )
        self.assertTrue(
            ".gemini/config" in content or "Global" in content,
            "Missing reference to global configuration tier"
        )

    def test_f1_04_execution_modes_detailed(self):
        """F1: docs/architecture-guide.md must document CLI execution modes."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(path)
        has_print = bool(re.search(r"--print|-p\b", content))
        has_interactive = "interactive" in content.lower()
        has_sandbox = "--sandbox" in content or "sandbox" in content.lower()
        self.assertTrue(has_print, "Guide must cover print / non-interactive mode (-p)")
        self.assertTrue(has_interactive, "Guide must cover interactive mode")
        self.assertTrue(has_sandbox, "Guide must cover sandbox execution mode")

    def test_f1_05_model_tiers_and_topology(self):
        """F1: docs/architecture-guide.md must detail model tiers and dual-agent topology."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"Flash|Argon", content, re.IGNORECASE)),
            "Guide must cover Gemini 3.8 Flash / Gemini 4 Argon model tiers"
        )
        self.assertTrue(
            bool(re.search(r"Kiro|Sonnet|Opus", content, re.IGNORECASE)),
            "Guide must cover primary Kiro / Claude tier in dual-agent topology"
        )

    # --------------------------------------------------------------------------
    # Feature 2: Task Delegation Strategy Guide (docs/task-delegation-guide.md)
    # --------------------------------------------------------------------------
    def test_f2_01_delegation_guide_exists(self):
        """F2: docs/task-delegation-guide.md must exist and be readable."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        self.assertTrue(path.exists(), f"Missing task delegation guide: {path}")
        self.assertTrue(path.is_file(), f"Not a regular file: {path}")
        self.assertGreater(path.stat().st_size, 200, "File is too small/empty")

    def test_f2_02_four_domains_covered(self):
        """F2: docs/task-delegation-guide.md must cover all 4 core task domains."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        content = read_file_safe(path).lower()
        for domain in ["coding", "research", "documentation", "audit"]:
            self.assertIn(domain, content, f"Task delegation guide missing domain: {domain}")

    def test_f2_03_token_conservation_economics(self):
        """F2: docs/task-delegation-guide.md must define token conservation and routing logic."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"token|conservation|cost|quota|offload", content, re.IGNORECASE)),
            "Guide missing token conservation rationale and routing rules"
        )

    def test_f2_04_protocols_specified(self):
        """F2: docs/task-delegation-guide.md must specify interaction protocols (A, B, C)."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"Protocol\s+A|handoff\.md|file\s+handoff", content, re.IGNORECASE)),
            "Guide missing Protocol A (File Handoff)"
        )
        self.assertTrue(
            bool(re.search(r"Protocol\s+B|headless|json-schema|cli", content, re.IGNORECASE)),
            "Guide missing Protocol B (Headless CLI)"
        )
        self.assertTrue(
            bool(re.search(r"Protocol\s+C|interactive|dual-harness|terminal", content, re.IGNORECASE)),
            "Guide missing Protocol C (Interactive Dual Harness)"
        )

    def test_f2_05_five_component_handoff_defined(self):
        """F2: docs/task-delegation-guide.md must specify all 5 components of the handoff format."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        content = read_file_safe(path)
        for comp in ["Observation", "Logic Chain", "Caveats", "Conclusion", "Verification Method"]:
            self.assertTrue(
                bool(re.search(rf"\b{re.escape(comp)}\b", content, re.IGNORECASE)),
                f"Guide missing required handoff component: {comp}"
            )

    # --------------------------------------------------------------------------
    # Feature 3: Standalone Directory & Settings Scaffolding
    # --------------------------------------------------------------------------
    def test_f3_01_settings_json_exists_and_valid(self):
        """F3: settings/settings.json must exist and parse as valid JSON."""
        path = PROJECT_ROOT / "settings" / "settings.json"
        data = read_json_safe(path)
        self.assertIsInstance(data, dict, "settings.json must be a JSON object")

    def test_f3_02_mcp_config_exists_and_valid(self):
        """F3: mcp/mcp_config.json must exist and parse as valid JSON."""
        path = PROJECT_ROOT / "mcp" / "mcp_config.json"
        data = read_json_safe(path)
        self.assertIsInstance(data, dict, "mcp_config.json must be a JSON object")

    def test_f3_03_hooks_config_exists_and_valid(self):
        """F3: hooks/hooks.json must exist and parse as valid JSON."""
        path = PROJECT_ROOT / "hooks" / "hooks.json"
        data = read_json_safe(path)
        self.assertIsInstance(data, dict, "hooks.json must be a JSON object")

    def test_f3_04_dot_agents_directory_structure(self):
        """F3: .agents directory must exist for project customizations."""
        dot_agents = PROJECT_ROOT / ".agents"
        self.assertTrue(dot_agents.exists() and dot_agents.is_dir(), f"Missing .agents dir at {dot_agents}")

    def test_f3_05_settings_schema_conformance(self):
        """F3: settings/settings.json must conform to SETTINGS_SCHEMA."""
        path = PROJECT_ROOT / "settings" / "settings.json"
        data = read_json_safe(path)
        jsonschema.validate(instance=data, schema=SETTINGS_SCHEMA)

    # --------------------------------------------------------------------------
    # Feature 4: Root Steering Rules (AGENTS.md & GEMINI.md)
    # --------------------------------------------------------------------------
    def test_f4_01_agents_md_exists(self):
        """F4: AGENTS.md must exist at root of antigravity-config."""
        path = PROJECT_ROOT / "AGENTS.md"
        self.assertTrue(path.exists(), f"Missing AGENTS.md at {path}")
        self.assertGreater(path.stat().st_size, 50, "AGENTS.md is empty")

    def test_f4_02_gemini_md_exists(self):
        """F4: GEMINI.md must exist at root of antigravity-config."""
        path = PROJECT_ROOT / "GEMINI.md"
        self.assertTrue(path.exists(), f"Missing GEMINI.md at {path}")
        self.assertGreater(path.stat().st_size, 50, "GEMINI.md is empty")

    def test_f4_03_no_frontmatter_in_root_rules(self):
        """F4: AGENTS.md and GEMINI.md must NOT have YAML frontmatter per AGY specification."""
        for filename in ["AGENTS.md", "GEMINI.md"]:
            path = PROJECT_ROOT / filename
            content = read_file_safe(path).strip()
            self.assertFalse(
                content.startswith("---"),
                f"{filename} must not contain YAML frontmatter (rules are pure Markdown)"
            )

    def test_f4_04_safety_and_integrity_directives(self):
        """F4: Root rules must define safety and operational guardrails."""
        path = PROJECT_ROOT / "AGENTS.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"safety|sandbox|permission|integrity|guard", content, re.IGNORECASE)),
            "AGENTS.md missing safety / guardrail directives"
        )

    def test_f4_05_zero_pollution_directive(self):
        """F4: Root rules must enforce repository isolation and zero pollution."""
        path = PROJECT_ROOT / "AGENTS.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"isolation|pollution|boundary|kiro", content, re.IGNORECASE)),
            "AGENTS.md missing repository boundary / zero pollution instructions"
        )

    # --------------------------------------------------------------------------
    # Feature 5: Setup & Symlink Installer (setup.sh)
    # --------------------------------------------------------------------------
    def test_f5_01_setup_sh_exists(self):
        """F5: setup.sh must exist at repository root."""
        path = PROJECT_ROOT / "setup.sh"
        self.assertTrue(path.exists(), f"Missing setup.sh at {path}")

    def test_f5_02_setup_sh_executable(self):
        """F5: setup.sh must have executable permissions."""
        path = PROJECT_ROOT / "setup.sh"
        self.assertTrue(path.exists(), f"Missing setup.sh at {path}")
        mode = path.stat().st_mode
        self.assertTrue(bool(mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)), "setup.sh is not executable")

    def test_f5_03_setup_sh_shebang(self):
        """F5: setup.sh must start with a valid POSIX shebang."""
        path = PROJECT_ROOT / "setup.sh"
        self.assertTrue(path.exists(), f"Missing setup.sh at {path}")
        with open(path, "r", encoding="utf-8") as f:
            first_line = f.readline().strip()
        self.assertTrue(
            first_line.startswith("#!/bin/sh") or first_line.startswith("#!/usr/bin/env bash") or first_line.startswith("#!/bin/bash"),
            f"Invalid shebang in setup.sh: {first_line}"
        )

    def test_f5_04_setup_sh_git_initialization(self):
        """F5: setup.sh must include git initialization logic."""
        path = PROJECT_ROOT / "setup.sh"
        content = read_file_safe(path)
        self.assertIn("git", content, "setup.sh missing git initialization commands")

    def test_f5_05_setup_sh_symlink_logic(self):
        """F5: setup.sh must contain logic linking configuration to ~/.gemini/."""
        path = PROJECT_ROOT / "setup.sh"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"ln\s+-s|symlink|\.gemini", content)),
            "setup.sh missing symlink/installation logic targeting ~/.gemini"
        )

    # --------------------------------------------------------------------------
    # Feature 6: Custom Subagent Definitions (.agents/agents/)
    # --------------------------------------------------------------------------
    def test_f6_01_offload_worker_exists(self):
        """F6: .agents/agents/offload-worker.md must exist."""
        path = PROJECT_ROOT / ".agents" / "agents" / "offload-worker.md"
        self.assertTrue(path.exists(), f"Missing subagent: {path}")

    def test_f6_02_researcher_exists(self):
        """F6: .agents/agents/researcher.md must exist."""
        path = PROJECT_ROOT / ".agents" / "agents" / "researcher.md"
        self.assertTrue(path.exists(), f"Missing subagent: {path}")

    def test_f6_03_code_auditor_exists(self):
        """F6: .agents/agents/code-auditor.md must exist."""
        path = PROJECT_ROOT / ".agents" / "agents" / "code-auditor.md"
        self.assertTrue(path.exists(), f"Missing subagent: {path}")

    def test_f6_04_subagents_valid_frontmatter_schema(self):
        """F6: All subagents must conform to SUBAGENT_FRONTMATTER_SCHEMA."""
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        for agent_file in ["offload-worker.md", "researcher.md", "code-auditor.md"]:
            path = agents_dir / agent_file
            content = read_file_safe(path)
            fm, body = parse_frontmatter(content)
            self.assertIsNotNone(fm, f"Missing or invalid frontmatter in {path}")
            jsonschema.validate(instance=fm, schema=SUBAGENT_FRONTMATTER_SCHEMA)
            self.assertTrue(fm.get("subagent") is True, f"subagent property must be true in {path}")

    def test_f6_05_subagents_markdown_prompt_persona(self):
        """F6: Subagents must contain substantial Markdown persona instructions."""
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        for agent_file in ["offload-worker.md", "researcher.md", "code-auditor.md"]:
            path = agents_dir / agent_file
            content = read_file_safe(path)
            _, body = parse_frontmatter(content)
            self.assertGreater(len(body.strip()), 150, f"Subagent persona body too brief in {path}")

    # --------------------------------------------------------------------------
    # Feature 7: Modular Scoped Rules (.agents/rules/)
    # --------------------------------------------------------------------------
    def test_f7_01_delegation_rules_exists(self):
        """F7: .agents/rules/delegation-rules.md must exist."""
        path = PROJECT_ROOT / ".agents" / "rules" / "delegation-rules.md"
        self.assertTrue(path.exists(), f"Missing scoped rule: {path}")

    def test_f7_02_security_sandbox_rules_exists(self):
        """F7: .agents/rules/security-sandbox.md must exist."""
        path = PROJECT_ROOT / ".agents" / "rules" / "security-sandbox.md"
        self.assertTrue(path.exists(), f"Missing scoped rule: {path}")

    def test_f7_03_rules_frontmatter_schema(self):
        """F7: Scoped rules must conform to RULE_FRONTMATTER_SCHEMA."""
        rules_dir = PROJECT_ROOT / ".agents" / "rules"
        for rule_file in ["delegation-rules.md", "security-sandbox.md"]:
            path = rules_dir / rule_file
            content = read_file_safe(path)
            fm, body = parse_frontmatter(content)
            self.assertIsNotNone(fm, f"Missing or invalid frontmatter in {path}")
            jsonschema.validate(instance=fm, schema=RULE_FRONTMATTER_SCHEMA)

    def test_f7_04_rules_trigger_enums_valid(self):
        """F7: Scoped rules triggers must be one of allowed AGY trigger types."""
        rules_dir = PROJECT_ROOT / ".agents" / "rules"
        valid_triggers = {"always_on", "glob", "model_decision", "manual"}
        for rule_file in ["delegation-rules.md", "security-sandbox.md"]:
            path = rules_dir / rule_file
            content = read_file_safe(path)
            fm, _ = parse_frontmatter(content)
            self.assertIsNotNone(fm, f"Missing frontmatter in {path}")
            self.assertIn(fm["trigger"], valid_triggers, f"Invalid trigger in {path}")

    def test_f7_05_rules_body_content_actionable(self):
        """F7: Scoped rules must have non-empty markdown bodies with actionable instructions."""
        rules_dir = PROJECT_ROOT / ".agents" / "rules"
        for rule_file in ["delegation-rules.md", "security-sandbox.md"]:
            path = rules_dir / rule_file
            content = read_file_safe(path)
            _, body = parse_frontmatter(content)
            self.assertGreater(len(body.strip()), 100, f"Rule body too short in {path}")

    # --------------------------------------------------------------------------
    # Feature 8: Starter Skill: Task Offloading (skills/task-offload/SKILL.md)
    # --------------------------------------------------------------------------
    def test_f8_01_skill_file_exists(self):
        """F8: skills/task-offload/SKILL.md must exist."""
        path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        self.assertTrue(path.exists(), f"Missing skill file: {path}")

    def test_f8_02_skill_frontmatter_valid(self):
        """F8: skills/task-offload/SKILL.md frontmatter conforms to SKILL_FRONTMATTER_SCHEMA."""
        path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Frontmatter invalid in {path}")
        jsonschema.validate(instance=fm, schema=SKILL_FRONTMATTER_SCHEMA)
        self.assertEqual(fm["name"], "task-offload")

    def test_f8_03_skill_description_third_person(self):
        """F8: skills/task-offload/SKILL.md description must be in third person."""
        path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Frontmatter invalid in {path}")
        desc = fm["description"].lower()
        self.assertTrue(
            bool(re.search(r"\buse this skill\b|\bparses\b|\bexecutes\b|\boffloads\b", desc)),
            "Description should specify when and how the agent uses this skill"
        )

    def test_f8_04_skill_references_directory(self):
        """F8: skills/task-offload must contain a references/ directory."""
        ref_dir = PROJECT_ROOT / "skills" / "task-offload" / "references"
        self.assertTrue(ref_dir.exists() and ref_dir.is_dir(), f"Missing references dir: {ref_dir}")

    def test_f8_05_skill_workflow_instructions(self):
        """F8: skills/task-offload/SKILL.md must define offload lifecycle and validation."""
        path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"stage|execute|handoff|work\s*order", content, re.IGNORECASE)),
            "Skill instructions missing offload workflow lifecycle"
        )

    # --------------------------------------------------------------------------
    # Feature 9: Starter Skill: Codebase Research (skills/codebase-research/SKILL.md)
    # --------------------------------------------------------------------------
    def test_f9_01_skill_file_exists(self):
        """F9: skills/codebase-research/SKILL.md must exist."""
        path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        self.assertTrue(path.exists(), f"Missing skill file: {path}")

    def test_f9_02_skill_frontmatter_valid(self):
        """F9: skills/codebase-research/SKILL.md frontmatter conforms to schema."""
        path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Frontmatter invalid in {path}")
        jsonschema.validate(instance=fm, schema=SKILL_FRONTMATTER_SCHEMA)
        self.assertEqual(fm["name"], "codebase-research")

    def test_f9_03_skill_description_guidance(self):
        """F9: skills/codebase-research/SKILL.md description specifies research triggers."""
        path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Frontmatter invalid in {path}")
        desc = fm["description"].lower()
        self.assertTrue(
            bool(re.search(r"research|investigat|explor|ast|symbol", desc)),
            "Description must cover research and exploration triggers"
        )

    def test_f9_04_skill_references_directory(self):
        """F9: skills/codebase-research must contain a references/ directory."""
        ref_dir = PROJECT_ROOT / "skills" / "codebase-research" / "references"
        self.assertTrue(ref_dir.exists() and ref_dir.is_dir(), f"Missing references dir: {ref_dir}")

    def test_f9_05_skill_procedures_documented(self):
        """F9: skills/codebase-research/SKILL.md must detail AST, grep, or structural mapping."""
        path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"ast|grep|search|dependenc|map", content, re.IGNORECASE)),
            "Skill missing AST/grep search procedures"
        )

    # --------------------------------------------------------------------------
    # Feature 10: Starter Skill: Documentation Synthesizer (skills/doc-synthesizer/SKILL.md)
    # --------------------------------------------------------------------------
    def test_f10_01_skill_file_exists(self):
        """F10: skills/doc-synthesizer/SKILL.md must exist."""
        path = PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md"
        self.assertTrue(path.exists(), f"Missing skill file: {path}")

    def test_f10_02_skill_frontmatter_valid(self):
        """F10: skills/doc-synthesizer/SKILL.md frontmatter conforms to schema."""
        path = PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Frontmatter invalid in {path}")
        jsonschema.validate(instance=fm, schema=SKILL_FRONTMATTER_SCHEMA)
        self.assertEqual(fm["name"], "doc-synthesizer")

    def test_f10_03_skill_description_guidance(self):
        """F10: skills/doc-synthesizer/SKILL.md description specifies doc generation triggers."""
        path = PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Frontmatter invalid in {path}")
        desc = fm["description"].lower()
        self.assertTrue(
            bool(re.search(r"doc|synthesiz|api|markdown|changelog", desc)),
            "Description must cover documentation triggers"
        )

    def test_f10_04_skill_references_directory(self):
        """F10: skills/doc-synthesizer must contain a references/ directory."""
        ref_dir = PROJECT_ROOT / "skills" / "doc-synthesizer" / "references"
        self.assertTrue(ref_dir.exists() and ref_dir.is_dir(), f"Missing references dir: {ref_dir}")

    def test_f10_05_skill_synthesis_procedures(self):
        """F10: skills/doc-synthesizer/SKILL.md must cover docstrings, guides, or API refs."""
        path = PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"docstring|api|guide|changelog|markdown", content, re.IGNORECASE)),
            "Skill missing documentation synthesis workflows"
        )

    # --------------------------------------------------------------------------
    # Feature 11: Starter Skill: Code Audit & Verification (skills/code-audit/SKILL.md)
    # --------------------------------------------------------------------------
    def test_f11_01_skill_file_exists(self):
        """F11: skills/code-audit/SKILL.md must exist."""
        path = PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md"
        self.assertTrue(path.exists(), f"Missing skill file: {path}")

    def test_f11_02_skill_frontmatter_valid(self):
        """F11: skills/code-audit/SKILL.md frontmatter conforms to schema."""
        path = PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Frontmatter invalid in {path}")
        jsonschema.validate(instance=fm, schema=SKILL_FRONTMATTER_SCHEMA)
        self.assertEqual(fm["name"], "code-audit")

    def test_f11_03_skill_description_guidance(self):
        """F11: skills/code-audit/SKILL.md description specifies audit/verification triggers."""
        path = PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Frontmatter invalid in {path}")
        desc = fm["description"].lower()
        self.assertTrue(
            bool(re.search(r"audit|lint|verif|secur|test", desc)),
            "Description must cover audit/verification triggers"
        )

    def test_f11_04_skill_references_directory(self):
        """F11: skills/code-audit must contain a references/ directory."""
        ref_dir = PROJECT_ROOT / "skills" / "code-audit" / "references"
        self.assertTrue(ref_dir.exists() and ref_dir.is_dir(), f"Missing references dir: {ref_dir}")

    def test_f11_05_skill_audit_procedures(self):
        """F11: skills/code-audit/SKILL.md must cover static analysis, test runs, or security checks."""
        path = PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"static|analysis|lint|test|security|scan", content, re.IGNORECASE)),
            "Skill missing static analysis or audit workflows"
        )

    # --------------------------------------------------------------------------
    # Feature 12: Standalone Project Documentation & Quickstart (README.md & .gitignore)
    # --------------------------------------------------------------------------
    def test_f12_01_readme_exists(self):
        """F12: README.md must exist at repository root."""
        path = PROJECT_ROOT / "README.md"
        self.assertTrue(path.exists(), f"Missing README.md at {path}")
        self.assertGreater(path.stat().st_size, 200, "README.md is too short")

    def test_f12_02_gitignore_exists(self):
        """F12: .gitignore must exist at repository root."""
        path = PROJECT_ROOT / ".gitignore"
        self.assertTrue(path.exists(), f"Missing .gitignore at {path}")

    def test_f12_03_readme_setup_instructions(self):
        """F12: README.md must document setup.sh execution."""
        path = PROJECT_ROOT / "README.md"
        content = read_file_safe(path)
        self.assertIn("setup.sh", content, "README missing setup.sh reference")

    def test_f12_04_readme_direct_cli_usage(self):
        """F12: README.md must document interactive CLI usage."""
        path = PROJECT_ROOT / "README.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"\bagy\b", content)),
            "README missing agy interactive command examples"
        )

    def test_f12_05_readme_headless_mode(self):
        """F12: README.md must document headless execution (-p / --print)."""
        path = PROJECT_ROOT / "README.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"-p\b|--print", content)),
            "README missing headless -p / --print execution examples"
        )

    # --------------------------------------------------------------------------
    # Feature 13: Zero-Pollution & Isolation Assertion
    # --------------------------------------------------------------------------
    def test_f13_01_no_agents_md_in_kiro_root(self):
        """F13: AGENTS.md must NOT exist in kiro-config root."""
        path = KIRO_ROOT / "AGENTS.md"
        self.assertFalse(path.exists(), f"Pollution detected: {path} exists")

    def test_f13_02_no_gemini_md_in_kiro_root(self):
        """F13: GEMINI.md must NOT exist in kiro-config root."""
        path = KIRO_ROOT / "GEMINI.md"
        self.assertFalse(path.exists(), f"Pollution detected: {path} exists")

    def test_f13_03_no_gemini_dir_in_kiro_root(self):
        """F13: .gemini/ directory must NOT exist in kiro-config root."""
        path = KIRO_ROOT / ".gemini"
        self.assertFalse(path.exists(), f"Pollution detected: {path} directory exists")

    def test_f13_04_no_antigravity_skills_in_kiro_skills(self):
        """F13: Starter skills (task-offload, etc.) must NOT be placed in kiro-config/skills."""
        for skill in ["task-offload", "codebase-research", "doc-synthesizer", "code-audit"]:
            path = KIRO_ROOT / "skills" / skill
            self.assertFalse(path.exists(), f"Pollution detected: {path} exists inside kiro-config")

    def test_f13_05_no_antigravity_settings_in_kiro_settings(self):
        """F13: Antigravity settings/hooks/mcp files must NOT exist inside kiro-config/settings."""
        kiro_settings = KIRO_ROOT / "settings"
        if kiro_settings.exists():
            for item in ["hooks.json", "mcp_config.json"]:
                path = kiro_settings / item
                self.assertFalse(path.exists(), f"Pollution detected: {path} exists inside kiro-config")

    # --------------------------------------------------------------------------
    # Feature 14: E2E Test Suite & Infrastructure
    # --------------------------------------------------------------------------
    def test_f14_01_test_runner_script_exists(self):
        """F14: run_e2e_tests.sh must exist in tests/ directory."""
        path = PROJECT_ROOT / "tests" / "run_e2e_tests.sh"
        self.assertTrue(path.exists(), f"Missing test runner: {path}")

    def test_f14_02_test_runner_script_executable(self):
        """F14: run_e2e_tests.sh must be executable."""
        path = PROJECT_ROOT / "tests" / "run_e2e_tests.sh"
        self.assertTrue(path.exists(), f"Missing test runner: {path}")
        mode = path.stat().st_mode
        self.assertTrue(bool(mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)), "run_e2e_tests.sh not executable")

    def test_f14_03_e2e_dir_exists(self):
        """F14: tests/e2e directory must exist."""
        path = PROJECT_ROOT / "tests" / "e2e"
        self.assertTrue(path.exists() and path.is_dir(), f"Missing e2e directory: {path}")

    def test_f14_04_test_infra_md_exists(self):
        """F14: TEST_INFRA.md must exist in docs/ or primary directory."""
        candidates = [
            PROJECT_ROOT / "docs" / "TEST_INFRA.md",
            PROJECT_ROOT / "TEST_INFRA.md",
            KIRO_ROOT / "TEST_INFRA.md"
        ]
        found = [p for p in candidates if p.exists()]
        self.assertTrue(len(found) > 0, "Missing TEST_INFRA.md")
        self.assertGreater(found[0].stat().st_size, 200, "TEST_INFRA.md is too short")

    def test_f14_05_test_runner_supports_help(self):
        """F14: run_e2e_tests.sh must support --help flag."""
        path = PROJECT_ROOT / "tests" / "run_e2e_tests.sh"
        content = read_file_safe(path)
        self.assertIn("--help", content, "run_e2e_tests.sh missing --help support")

    # --------------------------------------------------------------------------
    # Feature 15: Full E2E Verification & Adversarial Hardening
    # --------------------------------------------------------------------------
    def test_f15_01_test_ready_md_exists(self):
        """F15: TEST_READY.md must exist in docs/ or primary directory."""
        candidates = [
            PROJECT_ROOT / "docs" / "TEST_READY.md",
            PROJECT_ROOT / "TEST_READY.md",
            KIRO_ROOT / "TEST_READY.md"
        ]
        found = [p for p in candidates if p.exists()]
        self.assertTrue(len(found) > 0, "Missing TEST_READY.md")

    def test_f15_02_test_tier1_suite_registered(self):
        """F15: Tier 1 suite file test_tier1_features.py exists."""
        path = PROJECT_ROOT / "tests" / "e2e" / "test_tier1_features.py"
        self.assertTrue(path.exists(), f"Missing Tier 1 suite: {path}")

    def test_f15_03_test_tier2_suite_registered(self):
        """F15: Tier 2 suite file test_tier2_boundaries.py exists."""
        path = PROJECT_ROOT / "tests" / "e2e" / "test_tier2_boundaries.py"
        self.assertTrue(path.exists(), f"Missing Tier 2 suite: {path}")

    def test_f15_04_test_tier3_suite_registered(self):
        """F15: Tier 3 suite file test_tier3_interactions.py exists."""
        path = PROJECT_ROOT / "tests" / "e2e" / "test_tier3_interactions.py"
        self.assertTrue(path.exists(), f"Missing Tier 3 suite: {path}")

    def test_f15_05_test_tier4_suite_registered(self):
        """F15: Tier 4 suite file test_tier4_workloads.py exists."""
        path = PROJECT_ROOT / "tests" / "e2e" / "test_tier4_workloads.py"
        self.assertTrue(path.exists(), f"Missing Tier 4 suite: {path}")


if __name__ == "__main__":
    unittest.main()
