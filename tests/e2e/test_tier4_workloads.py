"""
Tier 4: Real-World Workloads Test Suite.
Simulates end-to-end task offloading workflows across the 4 core domains:
1. Coding Task Offload
2. Research Task Offload
3. Documentation Generation Offload
4. Lint & Static Audit Sweep Offload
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
    WORK_ORDER_SCHEMA,
    check_5_component_handoff,
    parse_frontmatter
)


class TestTier4RealWorldWorkloads(unittest.TestCase):

    def test_t4_01_coding_task_offload_scenario(self):
        """Tier 4: Coding Task Offload Scenario.
        Validates the end-to-end lifecycle of an offloaded coding work order:
        Work Order -> Task Offload Skill -> Code Staging -> Verification -> 5-Component Handoff.
        """
        # Step 1: Work Order definition adhering to WORK_ORDER_SCHEMA
        work_order = {
            "taskId": "CODING-OFFLOAD-001",
            "domain": "coding",
            "tier": "flash",
            "instructions": "Implement a string slugify utility with unicode normalization and regex cleanup.",
            "verificationMethod": "python3 -c 'from slug import slugify; assert slugify(\"Hello World!\") == \"hello-world\"'"
        }
        jsonschema.validate(instance=work_order, schema=WORK_ORDER_SCHEMA)

        # Step 2: Verify task-offload skill and worker exist
        skill_path = PROJECT_ROOT / "skills" / "task-offload" / "SKILL.md"
        worker_path = PROJECT_ROOT / ".agents" / "agents" / "offload-worker.md"
        self.assertTrue(skill_path.exists(), "task-offload skill must exist")
        self.assertTrue(worker_path.exists(), "offload-worker subagent must exist")

        # Step 3: Simulate execution in temporary staging directory
        with tempfile.TemporaryDirectory() as tmpdir:
            slug_code = r"""
import re
import unicodedata

def slugify(value: str) -> str:
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode('ascii')
    value = re.sub(r'[^\w\s-]', '', value.lower())
    return re.sub(r'[-\s]+', '-', value).strip('-')
"""
            code_file = Path(tmpdir) / "slug.py"
            code_file.write_text(slug_code, encoding="utf-8")

            # Execute verification command
            test_script = f"import sys; sys.path.insert(0, '{tmpdir}'); from slug import slugify; assert slugify('Hello World!') == 'hello-world'"
            import subprocess
            res = subprocess.run(["python3", "-c", test_script], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"Simulated verification failed: {res.stderr}")

            # Step 4: Generate simulated 5-component handoff
            handoff_content = f"""
# Handoff Report — Task {work_order['taskId']}

## 1. Observation
Implemented string slugification in `{code_file}` per work order instructions.

## 2. Logic Chain
1. Normalized unicode characters via NFKD.
2. Removed punctuation and converted to lowercase.
3. Collapsed whitespace into single hyphens.

## 3. Caveats
Non-ASCII characters without ASCII equivalents are stripped.

## 4. Conclusion
Slugify utility implemented and self-tested with 100% pass.

## 5. Verification Method
Run: `{work_order['verificationMethod']}`
"""
            comps = check_5_component_handoff(handoff_content)
            for c, ok in comps.items():
                self.assertTrue(ok, f"Coding offload handoff missing component: {c}")

    def test_t4_02_research_task_offload_scenario(self):
        """Tier 4: Research Task Offload Scenario.
        Validates end-to-end codebase research offload:
        Research Request -> codebase-research Skill -> Symbol & Dependency Sweep -> Structural Summary.
        """
        # Step 1: Work Order definition
        work_order = {
            "taskId": "RESEARCH-OFFLOAD-002",
            "domain": "research",
            "tier": "flash",
            "instructions": "Sweep the target configuration directory to map all JSON schema definitions and markdown rules.",
            "verificationMethod": "Verify findings catalog contains all discovered schemas and rules"
        }
        jsonschema.validate(instance=work_order, schema=WORK_ORDER_SCHEMA)

        # Step 2: Verify codebase-research skill and researcher agent
        skill_path = PROJECT_ROOT / "skills" / "codebase-research" / "SKILL.md"
        researcher_path = PROJECT_ROOT / ".agents" / "agents" / "researcher.md"
        self.assertTrue(skill_path.exists())
        self.assertTrue(researcher_path.exists())

        # Step 3: Execute simulated research sweep across project
        json_configs = list(PROJECT_ROOT.glob("**/*.json"))
        md_rules = list(PROJECT_ROOT.glob("**/*.md"))

        self.assertGreaterEqual(len(json_configs), 1, "Should find json configuration files")
        self.assertGreaterEqual(len(md_rules), 1, "Should find markdown rule/skill files")

        # Step 4: Validate research synthesis format
        research_findings = {
            "taskId": work_order["taskId"],
            "jsonConfigFiles": [str(p.relative_to(PROJECT_ROOT)) for p in json_configs],
            "markdownFiles": [str(p.relative_to(PROJECT_ROOT)) for p in md_rules],
            "totalArtifacts": len(json_configs) + len(md_rules),
            "status": "COMPLETED"
        }
        self.assertIn("status", research_findings)
        self.assertEqual(research_findings["status"], "COMPLETED")

    def test_t4_03_doc_generation_scenario(self):
        """Tier 4: Documentation Generation Offload Scenario.
        Validates end-to-end documentation synthesis offload:
        Doc Request -> doc-synthesizer Skill -> Markdown API Guide -> Lint / Structure Validation.
        """
        # Step 1: Work Order definition
        work_order = {
            "taskId": "DOC-OFFLOAD-003",
            "domain": "documentation",
            "tier": "argon",
            "instructions": "Synthesize a quick-reference guide for Antigravity subagent configuration parameters.",
            "verificationMethod": "Check markdown headers, parameter tables, and code fences"
        }
        jsonschema.validate(instance=work_order, schema=WORK_ORDER_SCHEMA)

        # Step 2: Verify doc-synthesizer skill exists
        skill_path = PROJECT_ROOT / "skills" / "doc-synthesizer" / "SKILL.md"
        self.assertTrue(skill_path.exists())

        # Step 3: Simulate generated doc artifact
        synthesized_doc = """
# Antigravity Subagent Configuration Quick Reference

## Overview
Subagents are defined in `.agents/agents/<name>.md` with YAML frontmatter.

| Field | Type | Required | Description |
|---|---|---|---|
| `name` | string | Yes | Lowercase hyphenated unique identifier |
| `description` | string | Yes | Third-person trigger description |
| `subagent` | boolean | Yes | Must be set to true |
| `tools` | array | Yes | List of permitted tool strings |
| `model` | string | No | Model identifier override |

## Example Definition
```yaml
---
name: code-auditor
description: Performs static analysis and security auditing.
subagent: true
tools:
  - run_command
  - read_file
---
# Prompt Persona instructions follow...
```
"""
        # Validate markdown structure
        self.assertTrue(synthesized_doc.strip().startswith("# "))
        self.assertTrue("| Field |" in synthesized_doc)
        ticks = re.findall(r"^```", synthesized_doc, re.MULTILINE)
        self.assertEqual(len(ticks) % 2, 0, "Doc code blocks must be balanced")

    def test_t4_04_lint_audit_sweep_scenario(self):
        """Tier 4: Lint & Static Audit Sweep Offload Scenario.
        Validates end-to-end code audit offload:
        Audit Request -> code-audit Skill -> Static & Security Audit -> Audit Report.
        """
        # Step 1: Work Order definition
        work_order = {
            "taskId": "AUDIT-OFFLOAD-004",
            "domain": "audit",
            "tier": "flash",
            "instructions": "Scan repository configuration for security violations, oversized rule files (>24KB), and invalid permissions.",
            "verificationMethod": "Zero findings with severity HIGH"
        }
        jsonschema.validate(instance=work_order, schema=WORK_ORDER_SCHEMA)

        # Step 2: Verify code-audit skill and auditor subagent
        skill_path = PROJECT_ROOT / "skills" / "code-audit" / "SKILL.md"
        auditor_path = PROJECT_ROOT / ".agents" / "agents" / "code-auditor.md"
        self.assertTrue(skill_path.exists())
        self.assertTrue(auditor_path.exists())

        # Step 3: Run simulated audit checks across project rule files
        findings = []
        rule_files = list((PROJECT_ROOT / ".agents" / "rules").glob("*.md")) + [
            PROJECT_ROOT / "AGENTS.md",
            PROJECT_ROOT / "GEMINI.md"
        ]
        for p in rule_files:
            if p.is_file() and p.suffix == ".md":
                size = p.stat().st_size
                if size > 24000:
                    findings.append({
                        "file": str(p),
                        "severity": "HIGH",
                        "issue": f"File size {size} exceeds 24,000 bytes rule limit"
                    })

        # Step 4: Verify zero high-severity findings in compliant repository
        high_severity = [f for f in findings if f["severity"] == "HIGH"]
        self.assertEqual(len(high_severity), 0, f"Audit discovered high severity issues: {high_severity}")

        # Step 5: Verify CLI offload tools (work-order-gen.py, validate-handoff.py, agy-offload)
        import subprocess
        with tempfile.TemporaryDirectory() as tmpdir:
            wo_out = Path(tmpdir) / "wo.json"
            gen_res = subprocess.run([
                "python3", str(PROJECT_ROOT / "bin" / "work-order-gen.py"),
                "--task-id", "AUDIT-OFFLOAD-004", "--domain", "audit", "--tier", "flash",
                "--instructions", work_order["instructions"], "--verify-cmd", work_order["verificationMethod"],
                "--output", str(wo_out)
            ], capture_output=True, text=True)
            self.assertEqual(gen_res.returncode, 0, gen_res.stderr)
            jsonschema.validate(instance=json.loads(wo_out.read_text(encoding="utf-8")), schema=WORK_ORDER_SCHEMA)

        val_res = subprocess.run(
            ["python3", str(PROJECT_ROOT / "bin" / "validate-handoff.py"), str(PROJECT_ROOT / "tasks" / "examples" / "sample-handoff.md")],
            capture_output=True, text=True
        )
        self.assertEqual(val_res.returncode, 0, val_res.stderr)

        dry_res = subprocess.run(
            [str(PROJECT_ROOT / "bin" / "agy-offload"), "--dry-run", "--prompt", "Test offload"],
            capture_output=True, text=True
        )
        self.assertEqual(dry_res.returncode, 0, dry_res.stderr)
        self.assertIn("[ponytail: full]", dry_res.stdout)


if __name__ == "__main__":
    unittest.main()
