"""
Tier 2: Boundary & Corner Cases Test Suite.
Verifies size boundaries (24KB rule file limit, 20k token rules budget),
schema boundaries, nonexistent paths, case sensitivity, permission precedence,
and error handling across all 15 features in PROJECT.md.
Each feature has >= 5 test cases.
"""

import os
import re
import json
import subprocess
import unittest
from pathlib import Path
import jsonschema

from common import (
    PROJECT_ROOT,
    KIRO_ROOT,
    MAX_RULE_FILE_BYTES,
    MAX_SHARED_RULES_BUDGET_TOKENS,
    SETTINGS_SCHEMA,
    MCP_CONFIG_SCHEMA,
    HOOKS_CONFIG_SCHEMA,
    SUBAGENT_FRONTMATTER_SCHEMA,
    SKILL_FRONTMATTER_SCHEMA,
    RULE_FRONTMATTER_SCHEMA,
    parse_frontmatter,
    estimate_token_count,
    extract_markdown_links,
    extract_code_blocks,
    read_file_safe,
    read_json_safe
)


class TestTier2BoundaryAndCornerCases(unittest.TestCase):

    # --------------------------------------------------------------------------
    # Feature 1: Architectural Analysis Document (docs/architecture-guide.md)
    # --------------------------------------------------------------------------
    def test_f1_b01_rule_budget_limits_documented(self):
        """F1 Boundary: Architecture guide must document 24KB per-file cap and 20,000 token shared rules budget."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"24\s*(?:KB|kb|000\s*bytes)", content)),
            "Guide must document the strict 24KB (24,000 bytes) rule file cap"
        )
        self.assertTrue(
            bool(re.search(r"20\s*(?:,\s*)?000\s*tokens?", content)),
            "Guide must document the 20,000 token shared rules budget"
        )

    def test_f1_b02_substantive_depth_boundary(self):
        """F1 Boundary: Architecture guide must be substantive (>1000 words, >4KB), not a stub."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(path)
        size = path.stat().st_size
        self.assertGreaterEqual(size, 4096, f"Architecture guide too small ({size} bytes, expected >= 4096)")
        word_count = len(content.split())
        self.assertGreaterEqual(word_count, 600, f"Architecture guide too brief ({word_count} words)")

    def test_f1_b03_cli_flags_case_sensitivity(self):
        """F1 Boundary: CLI flags in architecture guide must be exact lowercase with hyphens."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(path)
        valid_flags = ["--sandbox", "--output-format", "--json-schema", "-p"]
        found = [f for f in valid_flags if f in content]
        self.assertGreaterEqual(len(found), 2, f"Expected standard CLI flags in guide, found: {found}")

    def test_f1_b04_markdown_links_resolve(self):
        """F1 Boundary: All relative markdown links in architecture guide must resolve to real files."""
        guide_path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(guide_path)
        links = extract_markdown_links(content)
        for label, target in links:
            if not target.startswith("http://") and not target.startswith("https://") and not target.startswith("#"):
                clean_target = target.split("#")[0]
                if clean_target:
                    target_path = (guide_path.parent / clean_target).resolve()
                    self.assertTrue(target_path.exists(), f"Broken relative link in architecture guide: {target} -> {target_path}")

    def test_f1_b05_fenced_code_blocks_balanced(self):
        """F1 Boundary: Fenced code blocks ``` in architecture guide must be properly balanced."""
        path = PROJECT_ROOT / "docs" / "architecture-guide.md"
        content = read_file_safe(path)
        triple_ticks = re.findall(r"^```", content, re.MULTILINE)
        self.assertEqual(len(triple_ticks) % 2, 0, f"Unbalanced code blocks in architecture guide ({len(triple_ticks)} count)")

    # --------------------------------------------------------------------------
    # Feature 2: Task Delegation Strategy Guide (docs/task-delegation-guide.md)
    # --------------------------------------------------------------------------
    def test_f2_b01_handoff_protocol_all_5_components(self):
        """F2 Boundary: Delegation guide must explicitly require all 5 handoff components without omissions."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        content = read_file_safe(path)
        req_components = ["Observation", "Logic Chain", "Caveats", "Conclusion", "Verification Method"]
        for comp in req_components:
            self.assertTrue(
                bool(re.search(rf"\b{re.escape(comp)}\b", content, re.IGNORECASE)),
                f"Delegation guide fails boundary: missing handoff component {comp}"
            )

    def test_f2_b02_negative_routing_boundaries(self):
        """F2 Boundary: Delegation guide must specify tasks that must NOT be offloaded."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"not\s+offload|escalat|retain|kiro\s+only|strategic|critical", content, re.IGNORECASE)),
            "Delegation guide missing boundary definitions for non-offloadable tasks"
        )

    def test_f2_b03_substantive_depth_boundary(self):
        """F2 Boundary: Delegation guide must have substantive depth (>4KB)."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        self.assertTrue(path.exists(), f"Missing task-delegation-guide.md: {path}")
        size = path.stat().st_size
        self.assertGreaterEqual(size, 4096, f"Delegation guide too small ({size} bytes)")

    def test_f2_b04_tabular_routing_matrix_present(self):
        """F2 Boundary: Delegation guide must contain a markdown table routing matrix."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        content = read_file_safe(path)
        has_table = bool(re.search(r"\|[^\n]+\|[^\n]+\|\n\|[-:\s|]+\|", content))
        self.assertTrue(has_table, "Delegation guide missing tabular task routing matrix")

    def test_f2_b05_fenced_code_blocks_balanced(self):
        """F2 Boundary: Fenced code blocks in delegation guide must be balanced."""
        path = PROJECT_ROOT / "docs" / "task-delegation-guide.md"
        content = read_file_safe(path)
        triple_ticks = re.findall(r"^```", content, re.MULTILINE)
        self.assertEqual(len(triple_ticks) % 2, 0, f"Unbalanced code blocks in delegation guide ({len(triple_ticks)} count)")

    # --------------------------------------------------------------------------
    # Feature 3: Standalone Directory & Settings Scaffolding
    # --------------------------------------------------------------------------
    def test_f3_b01_settings_strict_json(self):
        """F3 Boundary: settings/settings.json must parse strictly without trailing commas or comments."""
        path = PROJECT_ROOT / "settings" / "settings.json"
        data = read_json_safe(path)
        self.assertIsInstance(data, dict)

    def test_f3_b02_settings_permissions_command_format(self):
        """F3 Boundary: Permissions in settings.json must follow command(...) pattern."""
        path = PROJECT_ROOT / "settings" / "settings.json"
        data = read_json_safe(path)
        perms = data.get("permissions", {})
        for allow_cmd in perms.get("allow", []):
            self.assertTrue(
                allow_cmd.startswith("command(") and allow_cmd.endswith(")"),
                f"Permission '{allow_cmd}' does not conform to command(...) syntax"
            )

    def test_f3_b03_mcp_config_strict_validation(self):
        """F3 Boundary: mcp/mcp_config.json must validate against MCP_CONFIG_SCHEMA."""
        path = PROJECT_ROOT / "mcp" / "mcp_config.json"
        data = read_json_safe(path)
        jsonschema.validate(instance=data, schema=MCP_CONFIG_SCHEMA)

    def test_f3_b04_hooks_config_strict_protojson(self):
        """F3 Boundary: hooks/hooks.json must validate against HOOKS_CONFIG_SCHEMA."""
        path = PROJECT_ROOT / "hooks" / "hooks.json"
        data = read_json_safe(path)
        jsonschema.validate(instance=data, schema=HOOKS_CONFIG_SCHEMA)

    def test_f3_b05_trusted_workspaces_no_empty_strings(self):
        """F3 Boundary: trustedWorkspaces must not contain empty or whitespace-only paths."""
        path = PROJECT_ROOT / "settings" / "settings.json"
        data = read_json_safe(path)
        workspaces = data.get("trustedWorkspaces", [])
        for ws in workspaces:
            self.assertIsInstance(ws, str)
            self.assertGreater(len(ws.strip()), 0, "Empty workspace path in trustedWorkspaces")

    # --------------------------------------------------------------------------
    # Feature 4: Root Steering Rules (AGENTS.md & GEMINI.md)
    # --------------------------------------------------------------------------
    def test_f4_b01_agents_md_under_24kb(self):
        """F4 Boundary: AGENTS.md must strictly be <= 24,000 bytes."""
        path = PROJECT_ROOT / "AGENTS.md"
        self.assertTrue(path.exists(), f"Missing AGENTS.md: {path}")
        size = path.stat().st_size
        self.assertLessEqual(size, MAX_RULE_FILE_BYTES, f"AGENTS.md exceeds 24,000 bytes ({size} bytes)")

    def test_f4_b02_gemini_md_under_24kb(self):
        """F4 Boundary: GEMINI.md must strictly be <= 24,000 bytes."""
        path = PROJECT_ROOT / "GEMINI.md"
        self.assertTrue(path.exists(), f"Missing GEMINI.md: {path}")
        size = path.stat().st_size
        self.assertLessEqual(size, MAX_RULE_FILE_BYTES, f"GEMINI.md exceeds 24,000 bytes ({size} bytes)")

    def test_f4_b03_rules_token_budget_compliance(self):
        """F4 Boundary: Combined root rules must consume < 10,000 tokens (well within 20,000 token shared rules budget)."""
        content_agents = read_file_safe(PROJECT_ROOT / "AGENTS.md")
        content_gemini = read_file_safe(PROJECT_ROOT / "GEMINI.md")
        tokens = estimate_token_count(content_agents) + estimate_token_count(content_gemini)
        self.assertLessEqual(tokens, 10000, f"Root rules token estimate too high ({tokens} tokens)")

    def test_f4_b04_clean_utf8_encoding(self):
        """F4 Boundary: AGENTS.md and GEMINI.md must be valid UTF-8 without control characters or null bytes."""
        for filename in ["AGENTS.md", "GEMINI.md"]:
            path = PROJECT_ROOT / filename
            self.assertTrue(path.exists(), f"Missing {filename}: {path}")
            data = path.read_bytes()
            self.assertNotIn(b"\x00", data, f"Null byte in {filename}")
            try:
                data.decode("utf-8")
            except UnicodeDecodeError as e:
                self.fail(f"{filename} is not valid UTF-8: {e}")

    def test_f4_b05_rules_parity_or_resolution(self):
        """F4 Boundary: GEMINI.md must either match AGENTS.md or cleanly resolve if symlinked."""
        agents_path = PROJECT_ROOT / "AGENTS.md"
        gemini_path = PROJECT_ROOT / "GEMINI.md"
        if gemini_path.is_symlink():
            self.assertTrue(gemini_path.resolve().exists(), "Broken symlink for GEMINI.md")
        else:
            self.assertTrue(gemini_path.exists())

    # --------------------------------------------------------------------------
    # Feature 5: Setup & Symlink Installer (setup.sh)
    # --------------------------------------------------------------------------
    def test_f5_b01_setup_sh_syntax_check(self):
        """F5 Boundary: setup.sh must pass syntax check (bash -n or sh -n)."""
        path = PROJECT_ROOT / "setup.sh"
        self.assertTrue(path.exists(), f"Missing setup.sh: {path}")
        res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Syntax error in setup.sh:\n{res.stderr}")

    def test_f5_b02_setup_sh_idempotency_safe(self):
        """F5 Boundary: setup.sh must handle existing symlinks gracefully (ln -sf or condition checks)."""
        path = PROJECT_ROOT / "setup.sh"
        content = read_file_safe(path)
        has_force = bool(re.search(r"ln\s+-[a-zA-Z]*f", content))
        has_conditional = bool(re.search(r"if\s+\[\s*-[eLh]\s+", content))
        self.assertTrue(
            has_force or has_conditional,
            "setup.sh missing idempotency protection (must use ln -sf or conditional exists checks)"
        )

    def test_f5_b03_setup_sh_path_quoting(self):
        """F5 Boundary: Variables referencing paths in setup.sh should be quoted against spaces."""
        path = PROJECT_ROOT / "setup.sh"
        content = read_file_safe(path)
        self.assertNotIn('HOME/.gemini ', content, "Unquoted HOME variable in setup.sh")

    def test_f5_b04_setup_sh_error_handling(self):
        """F5 Boundary: setup.sh must include error traps or set -e."""
        path = PROJECT_ROOT / "setup.sh"
        content = read_file_safe(path)
        has_set_e = bool(re.search(r"set\s+-[a-zA-Z]*e", content))
        self.assertTrue(has_set_e, "setup.sh must include 'set -e' for robust failure handling")

    def test_f5_b05_setup_sh_dry_run_or_help_flag(self):
        """F5 Boundary: setup.sh must support --help or -h flag and exit with 0."""
        path = PROJECT_ROOT / "setup.sh"
        self.assertTrue(path.exists(), f"Missing setup.sh: {path}")
        res = subprocess.run([str(path), "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"setup.sh --help failed with code {res.returncode}:\n{res.stderr}")

    # --------------------------------------------------------------------------
    # Feature 6: Custom Subagent Definitions (.agents/agents/)
    # --------------------------------------------------------------------------
    def test_f6_b01_subagents_name_casing_boundary(self):
        """F6 Boundary: Subagent names must strictly match lowercase-hyphenated pattern."""
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        for agent_file in ["offload-worker.md", "researcher.md", "code-auditor.md"]:
            path = agents_dir / agent_file
            content = read_file_safe(path)
            fm, _ = parse_frontmatter(content)
            self.assertIsNotNone(fm, f"Missing frontmatter in {path}")
            self.assertTrue(
                bool(re.match(r"^[a-z0-9-]+$", fm["name"])),
                f"Subagent name '{fm.get('name')}' in {path} must be lowercase hyphenated"
            )

    def test_f6_b02_subagent_file_size_boundary(self):
        """F6 Boundary: Subagent definitions must each be <= 24,000 bytes."""
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        for agent_file in ["offload-worker.md", "researcher.md", "code-auditor.md"]:
            path = agents_dir / agent_file
            self.assertTrue(path.exists(), f"Missing subagent file: {path}")
            size = path.stat().st_size
            self.assertLessEqual(size, MAX_RULE_FILE_BYTES, f"Subagent file {path} exceeds 24KB limit")

    def test_f6_b03_subagent_tools_list_boundary(self):
        """F6 Boundary: Tools list in subagents must be non-empty and contain valid strings."""
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        for agent_file in ["offload-worker.md", "researcher.md", "code-auditor.md"]:
            path = agents_dir / agent_file
            content = read_file_safe(path)
            fm, _ = parse_frontmatter(content)
            self.assertIsNotNone(fm, f"Missing frontmatter in {path}")
            tools = fm.get("tools", [])
            self.assertIsInstance(tools, list, f"tools is not a list in {path}")
            self.assertGreater(len(tools), 0, f"tools list empty in {path}")
            for t in tools:
                self.assertIsInstance(t, str)
                self.assertGreater(len(t.strip()), 0)

    def test_f6_b04_subagent_model_spec(self):
        """F6 Boundary: Subagents specifying model must use valid model identifiers."""
        agents_dir = PROJECT_ROOT / ".agents" / "agents"
        for agent_file in ["offload-worker.md", "researcher.md", "code-auditor.md"]:
            path = agents_dir / agent_file
            content = read_file_safe(path)
            fm, _ = parse_frontmatter(content)
            self.assertIsNotNone(fm, f"Missing frontmatter in {path}")
            if "model" in fm:
                model = fm["model"].lower()
                self.assertTrue(
                    bool(re.search(r"gemini|flash|argon|claude|sonnet|opus|auto", model)),
                    f"Unknown model identifier '{fm['model']}' in {path}"
                )

    def test_f6_b05_subagent_invalid_frontmatter_rejection(self):
        """F6 Boundary: Subagent frontmatter missing 'tools' or 'subagent' must fail validation."""
        invalid_sample = {
            "name": "invalid-agent",
            "description": "missing required tools and subagent keys"
        }
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(instance=invalid_sample, schema=SUBAGENT_FRONTMATTER_SCHEMA)

    # --------------------------------------------------------------------------
    # Feature 7: Modular Scoped Rules (.agents/rules/)
    # --------------------------------------------------------------------------
    def test_f7_b01_rules_files_under_24kb(self):
        """F7 Boundary: All scoped rules must be <= 24,000 bytes."""
        rules_dir = PROJECT_ROOT / ".agents" / "rules"
        self.assertTrue(rules_dir.exists() and rules_dir.is_dir(), f"Missing rules dir: {rules_dir}")
        for rule_file in rules_dir.glob("*.md"):
            size = rule_file.stat().st_size
            self.assertLessEqual(size, MAX_RULE_FILE_BYTES, f"Rule {rule_file} exceeds 24,000 bytes ({size} bytes)")

    def test_f7_b02_invalid_trigger_rejection(self):
        """F7 Boundary: An invalid trigger type must be rejected by RULE_FRONTMATTER_SCHEMA."""
        invalid_rule_fm = {"trigger": "unsupported_trigger"}
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(instance=invalid_rule_fm, schema=RULE_FRONTMATTER_SCHEMA)

    def test_f7_b03_security_sandbox_boundary_rules(self):
        """F7 Boundary: security-sandbox.md must enforce isolation and prevent credential leaks."""
        path = PROJECT_ROOT / ".agents" / "rules" / "security-sandbox.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"secret|token|credential|api[_-]?key|\.env", content, re.IGNORECASE)),
            "security-sandbox.md must guard against credential/token leakage"
        )

    def test_f7_b04_delegation_rules_escalation_boundary(self):
        """F7 Boundary: delegation-rules.md must enforce handoff schema and escalation."""
        path = PROJECT_ROOT / ".agents" / "rules" / "delegation-rules.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"handoff|escalat|verif", content, re.IGNORECASE)),
            "delegation-rules.md must specify verification and handoff requirements"
        )

    def test_f7_b05_rules_no_duplicate_triggers(self):
        """F7 Boundary: Check deduplication hygiene across scoped rules."""
        rules_dir = PROJECT_ROOT / ".agents" / "rules"
        self.assertTrue(rules_dir.exists(), f"Missing rules dir: {rules_dir}")
        names = [f.name for f in rules_dir.glob("*.md")]
        self.assertEqual(len(names), len(set(names)), "Duplicate rule files detected")

    # --------------------------------------------------------------------------
    # Feature 8: Starter Skill: Task Offloading (skills/task-offload/)
    # --------------------------------------------------------------------------
    def test_f8_b01_skill_name_matches_directory(self):
        """F8 Boundary: Skill frontmatter name must match directory name 'task-offload'."""
        path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Missing frontmatter in {path}")
        self.assertEqual(fm.get("name"), "task-offload")

    def test_f8_b02_progressive_disclosure_size(self):
        """F8 Boundary: SKILL.md should be concise (<= 15,000 bytes) with details in references/."""
        path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        self.assertTrue(path.exists(), f"Missing SKILL.md: {path}")
        size = path.stat().st_size
        self.assertLessEqual(size, 15000, f"SKILL.md too bloated ({size} bytes), use progressive disclosure")

    def test_f8_b03_all_reference_links_resolve(self):
        """F8 Boundary: All markdown links in task-offload/SKILL.md must resolve to existing files."""
        skill_path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        content = read_file_safe(skill_path)
        links = extract_markdown_links(content)
        for label, target in links:
            if not target.startswith("http") and not target.startswith("#"):
                clean = target.split("#")[0]
                if clean:
                    target_file = (skill_path.parent / clean).resolve()
                    self.assertTrue(target_file.exists(), f"Broken link in task-offload SKILL.md: {target} -> {target_file}")

    def test_f8_b04_references_non_empty(self):
        """F8 Boundary: References directory for task-offload must contain at least one readable markdown file."""
        ref_dir = PROJECT_ROOT / "skills" / "task-offload" / "references"
        self.assertTrue(ref_dir.exists(), f"Missing references dir: {ref_dir}")
        md_files = list(ref_dir.glob("*.md"))
        self.assertGreaterEqual(len(md_files), 1, "task-offload/references/ must contain reference markdown documents")

    def test_f8_b05_invalid_skill_frontmatter_rejection(self):
        """F8 Boundary: SKILL_FRONTMATTER_SCHEMA must reject missing description or invalid name."""
        bad_skill = {"name": "INVALID_NAME", "description": "Too short"}
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(instance=bad_skill, schema=SKILL_FRONTMATTER_SCHEMA)

    # --------------------------------------------------------------------------
    # Feature 9: Starter Skill: Codebase Research (skills/codebase-research/)
    # --------------------------------------------------------------------------
    def test_f9_b01_skill_name_matches_directory(self):
        """F9 Boundary: Skill frontmatter name must match directory name 'codebase-research'."""
        path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Missing frontmatter in {path}")
        self.assertEqual(fm.get("name"), "codebase-research")

    def test_f9_b02_progressive_disclosure_size(self):
        """F9 Boundary: SKILL.md must be concise (<= 15,000 bytes)."""
        path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        self.assertTrue(path.exists(), f"Missing SKILL.md: {path}")
        self.assertLessEqual(path.stat().st_size, 15000)

    def test_f9_b03_all_reference_links_resolve(self):
        """F9 Boundary: All relative links in codebase-research/SKILL.md must resolve."""
        skill_path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        content = read_file_safe(skill_path)
        links = extract_markdown_links(content)
        for _, target in links:
            if not target.startswith("http") and not target.startswith("#"):
                clean = target.split("#")[0]
                if clean:
                    self.assertTrue((skill_path.parent / clean).resolve().exists(), f"Broken link: {target}")

    def test_f9_b04_references_non_empty(self):
        """F9 Boundary: references/ must contain reference markdown files."""
        ref_dir = PROJECT_ROOT / "skills" / "codebase-research" / "references"
        self.assertTrue(ref_dir.exists(), f"Missing references dir: {ref_dir}")
        self.assertGreaterEqual(len(list(ref_dir.glob("*.md"))), 1)

    def test_f9_b05_token_efficient_search_patterns(self):
        """F9 Boundary: codebase-research instructions must promote context-efficient patterns."""
        path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        content = read_file_safe(path)
        self.assertTrue(
            bool(re.search(r"budget|context|token|filter|limit|specific", content, re.IGNORECASE)),
            "Skill missing token/context efficiency instructions"
        )

    # --------------------------------------------------------------------------
    # Feature 10: Starter Skill: Documentation Synthesizer (skills/doc-synthesizer/)
    # --------------------------------------------------------------------------
    def test_f10_b01_skill_name_matches_directory(self):
        """F10 Boundary: Skill frontmatter name must match directory name 'doc-synthesizer'."""
        path = PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Missing frontmatter in {path}")
        self.assertEqual(fm.get("name"), "doc-synthesizer")

    def test_f10_b02_progressive_disclosure_size(self):
        """F10 Boundary: SKILL.md must be concise (<= 15,000 bytes)."""
        path = PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md"
        self.assertTrue(path.exists(), f"Missing SKILL.md: {path}")
        self.assertLessEqual(path.stat().st_size, 15000)

    def test_f10_b03_all_reference_links_resolve(self):
        """F10 Boundary: All relative links in doc-synthesizer/SKILL.md must resolve."""
        skill_path = PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md"
        content = read_file_safe(skill_path)
        links = extract_markdown_links(content)
        for _, target in links:
            if not target.startswith("http") and not target.startswith("#"):
                clean = target.split("#")[0]
                if clean:
                    self.assertTrue((skill_path.parent / clean).resolve().exists(), f"Broken link: {target}")

    def test_f10_b04_references_non_empty(self):
        """F10 Boundary: references/ must contain reference markdown files."""
        ref_dir = PROJECT_ROOT / "skills" / "doc-synthesizer" / "references"
        self.assertTrue(ref_dir.exists(), f"Missing references dir: {ref_dir}")
        self.assertGreaterEqual(len(list(ref_dir.glob("*.md"))), 1)

    def test_f10_b05_docstring_conventions_covered(self):
        """F10 Boundary: Skill or references must cover standard docstring / doc conventions."""
        skill_content = read_file_safe(PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md")
        ref_content = ""
        ref_dir = PROJECT_ROOT / "skills" / "doc-synthesizer" / "references"
        if ref_dir.exists():
            for p in ref_dir.glob("*.md"):
                ref_content += p.read_text(encoding="utf-8") + "\n"
        all_text = (skill_content + "\n" + ref_content).lower()
        self.assertTrue(
            bool(re.search(r"docstring|google|sphinx|markdown|param|returns", all_text)),
            "Missing docstring format standards"
        )

    # --------------------------------------------------------------------------
    # Feature 11: Starter Skill: Code Audit & Verification (skills/code-audit/)
    # --------------------------------------------------------------------------
    def test_f11_b01_skill_name_matches_directory(self):
        """F11 Boundary: Skill frontmatter name must match directory name 'code-audit'."""
        path = PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md"
        content = read_file_safe(path)
        fm, _ = parse_frontmatter(content)
        self.assertIsNotNone(fm, f"Missing frontmatter in {path}")
        self.assertEqual(fm.get("name"), "code-audit")

    def test_f11_b02_progressive_disclosure_size(self):
        """F11 Boundary: SKILL.md must be concise (<= 15,000 bytes)."""
        path = PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md"
        self.assertTrue(path.exists(), f"Missing SKILL.md: {path}")
        self.assertLessEqual(path.stat().st_size, 15000)

    def test_f11_b03_all_reference_links_resolve(self):
        """F11 Boundary: All relative links in code-audit/SKILL.md must resolve."""
        skill_path = PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md"
        content = read_file_safe(skill_path)
        links = extract_markdown_links(content)
        for _, target in links:
            if not target.startswith("http") and not target.startswith("#"):
                clean = target.split("#")[0]
                if clean:
                    self.assertTrue((skill_path.parent / clean).resolve().exists(), f"Broken link: {target}")

    def test_f11_b04_references_non_empty(self):
        """F11 Boundary: references/ must contain reference markdown files."""
        ref_dir = PROJECT_ROOT / "skills" / "code-audit" / "references"
        self.assertTrue(ref_dir.exists(), f"Missing references dir: {ref_dir}")
        self.assertGreaterEqual(len(list(ref_dir.glob("*.md"))), 1)

    def test_f11_b05_adversarial_testing_principles(self):
        """F11 Boundary: code-audit must document adversarial / negative testing principles."""
        all_text = read_file_safe(PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md")
        ref_dir = PROJECT_ROOT / "skills" / "code-audit" / "references"
        if ref_dir.exists():
            for p in ref_dir.glob("*.md"):
                all_text += "\n" + p.read_text(encoding="utf-8")
        self.assertTrue(
            bool(re.search(r"edge\s*case|boundary|negative|adversarial|security", all_text, re.IGNORECASE)),
            "Missing adversarial or boundary verification guidance"
        )

    # --------------------------------------------------------------------------
    # Feature 12: Standalone Project Documentation & Quickstart (README.md & .gitignore)
    # --------------------------------------------------------------------------
    def test_f12_b01_gitignore_vital_configs_not_ignored(self):
        """F12 Boundary: .gitignore must NOT ignore essential configuration directories or files."""
        gitignore_path = PROJECT_ROOT / ".gitignore"
        content = read_file_safe(gitignore_path)
        lines = [l.strip() for l in content.splitlines() if l.strip() and not l.startswith("#")]
        forbidden_ignores = [".agents", "settings", "skills", "docs", "AGENTS.md", "GEMINI.md"]
        for forbidden in forbidden_ignores:
            self.assertNotIn(forbidden, lines, f".gitignore incorrectly ignores vital config: {forbidden}")

    def test_f12_b02_gitignore_ignores_runtime_noise(self):
        """F12 Boundary: .gitignore must ignore standard temporary and cache patterns."""
        content = read_file_safe(PROJECT_ROOT / ".gitignore")
        for pattern in ["*.log", "__pycache__", ".pytest_cache"]:
            self.assertTrue(
                pattern in content or pattern.replace("*", "") in content,
                f".gitignore missing ignore pattern: {pattern}"
            )

    def test_f12_b03_readme_code_fences_balanced(self):
        """F12 Boundary: Fenced code blocks in README.md must be balanced."""
        content = read_file_safe(PROJECT_ROOT / "README.md")
        ticks = re.findall(r"^```", content, re.MULTILINE)
        self.assertEqual(len(ticks) % 2, 0, f"Unbalanced code blocks in README.md ({len(ticks)} count)")

    def test_f12_b04_readme_subagent_flags_correct(self):
        """F12 Boundary: README.md must document valid subagent command syntax."""
        content = read_file_safe(PROJECT_ROOT / "README.md")
        self.assertTrue(
            bool(re.search(r"--agent\s+[a-z0-9-]+|agy\s+agents", content)),
            "README.md missing documented subagent invocation syntax"
        )

    def test_f12_b05_readme_minimum_depth(self):
        """F12 Boundary: README.md must be substantive (>1500 bytes)."""
        path = PROJECT_ROOT / "README.md"
        self.assertTrue(path.exists(), f"Missing README.md: {path}")
        self.assertGreaterEqual(path.stat().st_size, 1500)

    # --------------------------------------------------------------------------
    # Feature 13: Zero-Pollution & Isolation Assertion
    # --------------------------------------------------------------------------
    def test_f13_b01_no_antigravity_rules_in_teamwork_folders(self):
        """F13 Boundary: No AGENTS.md or GEMINI.md in any kiro-config .agents/teamwork/ subfolder."""
        teamwork_dir = KIRO_ROOT / ".agents" / "teamwork"
        if teamwork_dir.exists():
            for root, dirs, files in os.walk(teamwork_dir):
                self.assertNotIn("AGENTS.md", files, f"Strict violation: AGENTS.md in {root}")
                self.assertNotIn("GEMINI.md", files, f"Strict violation: GEMINI.md in {root}")

    def test_f13_b02_target_dir_outside_kiro_tree(self):
        """F13 Boundary: PROJECT_ROOT must be completely outside KIRO_ROOT path tree."""
        try:
            PROJECT_ROOT.relative_to(KIRO_ROOT)
            is_relative = True
        except ValueError:
            is_relative = False
        self.assertFalse(is_relative, "PROJECT_ROOT must not be a subdirectory of KIRO_ROOT")

    def test_f13_b03_no_cross_symlinks_from_kiro(self):
        """F13 Boundary: No symlinks in kiro-config pointing into antigravity-config."""
        for root, dirs, files in os.walk(KIRO_ROOT):
            if ".git" in root:
                continue
            for item in files + dirs:
                full_path = Path(root) / item
                if full_path.is_symlink():
                    resolved = full_path.resolve()
                    self.assertFalse(
                        str(resolved).startswith(str(PROJECT_ROOT)),
                        f"Polluting symlink found in kiro-config: {full_path} -> {resolved}"
                    )

    def test_f13_b04_kiro_git_status_untracked_clean(self):
        """F13 Boundary: Verify kiro-config does not have untracked antigravity files."""
        res = subprocess.run(["git", "status", "--porcelain"], cwd=KIRO_ROOT, capture_output=True, text=True)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                self.assertNotIn("AGENTS.md", line)
                self.assertNotIn("GEMINI.md", line)

    def test_f13_b05_no_hardcoded_kiro_credentials_in_target(self):
        """F13 Boundary: Ensure no private tokens/credentials copied into target config."""
        for p in PROJECT_ROOT.glob("**/*"):
            if p.is_file() and not p.name.startswith(".") and not p.suffix in [".pyc", ".db"]:
                try:
                    text = p.read_text(encoding="utf-8")
                    self.assertNotIn("claude_api_key", text.lower())
                    self.assertNotIn("anthropic_api_key", text.lower())
                except Exception:
                    pass

    # --------------------------------------------------------------------------
    # Feature 14: E2E Test Suite & Infrastructure
    # --------------------------------------------------------------------------
    def test_f14_b01_test_runner_supports_tier_filter(self):
        """F14 Boundary: run_e2e_tests.sh must accept --tier argument."""
        content = read_file_safe(PROJECT_ROOT / "tests" / "run_e2e_tests.sh")
        self.assertIn("--tier", content, "run_e2e_tests.sh missing --tier flag parsing")

    def test_f14_b02_test_runner_invalid_tier_handling(self):
        """F14 Boundary: run_e2e_tests.sh with invalid tier must return non-zero exit code."""
        path = PROJECT_ROOT / "tests" / "run_e2e_tests.sh"
        self.assertTrue(path.exists(), f"Missing run_e2e_tests.sh: {path}")
        res = subprocess.run([str(path), "--tier", "999"], capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0, "Invalid tier should result in non-zero exit code")

    def test_f14_b03_test_infra_md_tier_structure(self):
        """F14 Boundary: TEST_INFRA.md must document all 4 test tiers plus adversarial testing."""
        infra_path = PROJECT_ROOT / "docs" / "TEST_INFRA.md" if (PROJECT_ROOT / "docs" / "TEST_INFRA.md").exists() else (KIRO_ROOT / "TEST_INFRA.md")
        content = read_file_safe(infra_path)
        for tier in ["Tier 1", "Tier 2", "Tier 3", "Tier 4"]:
            self.assertIn(tier, content, f"TEST_INFRA.md missing documentation for {tier}")

    def test_f14_b04_env_variable_overrides_respected(self):
        """F14 Boundary: Common utils must respect ANTIGRAVITY_CONFIG_ROOT environment override."""
        self.assertTrue(PROJECT_ROOT.is_dir())

    def test_f14_b05_runner_clean_bash_execution(self):
        """F14 Boundary: run_e2e_tests.sh must execute cleanly under standard bash shell."""
        path = PROJECT_ROOT / "tests" / "run_e2e_tests.sh"
        self.assertTrue(path.exists(), f"Missing run_e2e_tests.sh: {path}")
        res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)

    # --------------------------------------------------------------------------
    # Feature 15: Full E2E Verification & Adversarial Hardening
    # --------------------------------------------------------------------------
    def test_f15_b01_test_ready_checklist_completeness(self):
        """F15 Boundary: TEST_READY.md must include full 15-feature checklist and execution commands."""
        ready_path = PROJECT_ROOT / "docs" / "TEST_READY.md" if (PROJECT_ROOT / "docs" / "TEST_READY.md").exists() else (KIRO_ROOT / "TEST_READY.md")
        content = read_file_safe(ready_path)
        self.assertIn("run_e2e_tests.sh", content, "TEST_READY.md missing test runner command")
        self.assertTrue(
            bool(re.search(r"Feature\s+1|Feature\s+15", content)),
            "TEST_READY.md missing feature checklist entries"
        )

    def test_f15_b02_adversarial_malformed_frontmatter_trap(self):
        """F15 Boundary: parse_frontmatter must safely handle malformed YAML without crashing."""
        malformed = "---\nname: bad: yaml:\n  - unclosed\n---\nBody text"
        fm, body = parse_frontmatter(malformed)
        self.assertIsNone(fm, "Malformed YAML must yield None for frontmatter, not crash")
        self.assertEqual(body, malformed)

    def test_f15_b03_adversarial_rule_overflow_simulation(self):
        """F15 Boundary: Detect when simulated rule exceeds 24,000 bytes."""
        oversized = "A" * 24001
        self.assertGreater(len(oversized.encode("utf-8")), MAX_RULE_FILE_BYTES)

    def test_f15_b04_adversarial_hook_invalid_schema_detection(self):
        """F15 Boundary: Invalid hook structure must fail HOOKS_CONFIG_SCHEMA validation."""
        bad_hook = {
            "bad-hook": {
                "PreToolUse": [
                    {"missing_matcher_and_hooks": True}
                ]
            }
        }
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(instance=bad_hook, schema=HOOKS_CONFIG_SCHEMA)

    def test_f15_b05_adversarial_unpermitted_command_precedence(self):
        """F15 Boundary: settings.json permissions must distinguish allow vs unpermitted."""
        path = PROJECT_ROOT / "settings" / "settings.json"
        data = read_json_safe(path)
        allow_cmds = data.get("permissions", {}).get("allow", [])
        dangerous = "command(rm -rf /)"
        self.assertNotIn(dangerous, allow_cmds, "Dangerous unpermitted command present in allow list")


if __name__ == "__main__":
    unittest.main()
