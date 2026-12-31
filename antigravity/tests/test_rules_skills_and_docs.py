"""Hygiene tests for rules, agents, skills, Markdown links/fences, and public-repo privacy."""

import datetime
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import jsonschema
from hygiene_helpers import (
    collect_always_on_rule_texts,
    estimate_tokens,
    extract_rendered_shared_header,
    parse_frontmatter,
    validate_markdown_and_privacy_hygiene,
    validate_rule_budget_override,
    validate_skill_file,
)
from schemas import (
    MAX_COMBINED_RULE_TOKENS,
    MAX_GLOBAL_RULE_TOKENS,
    MAX_RULE_FILE_BYTES,
    MONOREPO_ROOT,
    PROJECT_ROOT,
    RULE_FRONTMATTER_SCHEMA,
    SUBAGENT_FRONTMATTER_SCHEMA,
)


class TestRulesAgentsSkillsAndDocsHygiene(unittest.TestCase):
    """Verify rule sizes, token budgets, frontmatter, markdown links, fences, and privacy."""

    def test_root_and_scoped_rules_budgets_and_frontmatter(self) -> None:
        agents_path = PROJECT_ROOT / "AGENTS.md"
        agents_text = agents_path.read_text(encoding="utf-8")
        self.assertFalse(agents_text.lstrip().startswith("---"), "AGENTS.md must not have YAML frontmatter")
        self.assertLessEqual(agents_path.stat().st_size, MAX_RULE_FILE_BYTES)

        rules_dir = PROJECT_ROOT / ".agents" / "rules"
        workflow_rule = rules_dir / "antigravity-workflow.md"
        self.assertTrue(workflow_rule.is_file(), "Missing antigravity-workflow.md")
        for rule_file in sorted(rules_dir.glob("*.md")):
            text = rule_file.read_text(encoding="utf-8")
            fm, body = parse_frontmatter(text)
            self.assertIsNotNone(fm, f"Missing frontmatter in {rule_file.name}")
            jsonschema.validate(instance=fm, schema=RULE_FRONTMATTER_SCHEMA)
            self.assertGreater(len(body.strip()), 100)
            self.assertLessEqual(rule_file.stat().st_size, MAX_RULE_FILE_BYTES)

        shared_agents_path = MONOREPO_ROOT / "shared" / "AGENTS.md"
        self.assertTrue(shared_agents_path.is_file(), "Missing shared/AGENTS.md")
        shared_text = shared_agents_path.read_text(encoding="utf-8")
        self.assertFalse(shared_text.lstrip().startswith("---"), "shared/AGENTS.md must not have YAML frontmatter")
        self.assertLessEqual(len(shared_text.splitlines()), 150)
        self.assertLessEqual(shared_agents_path.stat().st_size, MAX_RULE_FILE_BYTES)
        self.assertIn("Quality, Testing & Implementation Invariants", shared_text)

        architecture_text = (PROJECT_ROOT / "docs/architecture-and-safety.md").read_text(encoding="utf-8")
        validate_rule_budget_override(
            architecture_text,
            MAX_GLOBAL_RULE_TOKENS,
            MAX_COMBINED_RULE_TOKENS,
            datetime.datetime.now(datetime.UTC).date(),
        )

        global_deployed_text, combined_deployed_text = collect_always_on_rule_texts(MONOREPO_ROOT, PROJECT_ROOT)
        shared_header = extract_rendered_shared_header(MONOREPO_ROOT / "setup.sh")
        global_source_est = estimate_tokens(global_deployed_text.replace(shared_header, "", 1))
        combined_source_est = estimate_tokens(combined_deployed_text.replace(shared_header, "", 1))
        global_deployed_est = estimate_tokens(global_deployed_text)
        combined_deployed_est = estimate_tokens(combined_deployed_text)
        summary = (
            f"global: source ~{global_source_est:,}, deployed ~{global_deployed_est:,} (limit < {MAX_GLOBAL_RULE_TOKENS:,}); "
            f"combined: source ~{combined_source_est:,}, deployed ~{combined_deployed_est:,} (limit < {MAX_COMBINED_RULE_TOKENS:,})"
        )
        self.assertLess(
            global_deployed_est,
            MAX_GLOBAL_RULE_TOKENS,
            f"Global always-on rules heuristic estimate exceeds budget ({summary})",
        )
        self.assertLess(
            combined_deployed_est,
            MAX_COMBINED_RULE_TOKENS,
            f"Combined always-on rules heuristic estimate exceeds budget ({summary})",
        )

    def test_documented_budget_and_browser_environment(self) -> None:
        architecture = (PROJECT_ROOT / "docs/architecture-and-safety.md").read_text(encoding="utf-8")
        budget = next(line for line in architecture.splitlines() if "**Aggregate Rules Budget" in line)
        self.assertIn("heuristic estimate", budget)
        skill = (PROJECT_ROOT / "skills/react-vite-ts/SKILL.md").read_text(encoding="utf-8")
        commands = skill.replace(chr(92) + "\n", " ").splitlines()
        browser = next(line for line in commands if "make test-browser" in line)
        for setting in ("HOME=/nonexistent", "GOCACHE=/tmp/go-build", "XDG_CACHE_HOME=/tmp/xdg-cache"):
            self.assertIn(setting, browser.split())

    def test_custom_agent_and_skill_frontmatter_and_contracts(self) -> None:
        agent_files = sorted((PROJECT_ROOT / ".agents" / "agents").glob("*.md"))
        self.assertEqual(
            [p.name for p in agent_files],
            [
                "code-auditor.md",
                "delivery-boundary-reviewer.md",
                "state-transition-reviewer.md",
                "upgrade-provenance-reviewer.md",
            ],
        )
        for agent_file in agent_files:
            agent_text = agent_file.read_text(encoding="utf-8")
            fm, body = parse_frontmatter(agent_text)
            self.assertIsNotNone(fm, f"Missing frontmatter in {agent_file.name}")
            assert fm is not None
            jsonschema.validate(instance=fm, schema=SUBAGENT_FRONTMATTER_SCHEMA)
            self.assertEqual(fm["name"], agent_file.stem)
            self.assertNotIn("write_file", fm["tools"])
            self.assertNotIn("edit_file", fm["tools"])
            self.assertNotIn("*", fm["tools"])
            self.assertEqual(fm["commandExecutionPolicy"], "sandbox")
            self.assertGreater(len(body.strip()), 100)
            if agent_file.name == "code-auditor.md":
                self.assertIs(fm["mainAgent"], True)
                self.assertEqual(fm["model"], "pro")
                self.assertIn("Spec Review", body)
                self.assertIn("go test -race", body)
                self.assertIn("npm run typecheck", body)
            else:
                self.assertIs(fm["mainAgent"], False)
                self.assertEqual(fm["model"], "inherit")
                self.assertIn("code inspection", body.lower())

        skill_dirs = sorted(p.name for p in (PROJECT_ROOT / "skills").iterdir() if p.is_dir())
        self.assertEqual(
            skill_dirs,
            ["commit", "design-spec", "in-your-own-words", "milestone-signoff", "react-vite-ts", "retro"],
        )
        shared_skill_dirs = sorted(
            p.name for p in (MONOREPO_ROOT / "shared" / "skills").iterdir() if p.is_dir()
        )
        self.assertEqual(
            shared_skill_dirs,
            [
                "blast-radius",
                "checkpointed-code-audit",
                "checkpointed-slice-executor",
                "correct",
                "diff-review",
                "go-systems-security",
                "handoff",
                "humanizer",
                "investigate-first",
                "migration",
                "no-comments",
                "python-systems-sre",
                "ship",
                "spec-plan-critic",
                "surgical-patch",
            ],
        )
        self.assertFalse((MONOREPO_ROOT / "codex" / "skills").exists())
        for promoted_ref_skill in ("spec-plan-critic", "diff-review"):
            ref_link = MONOREPO_ROOT / "shared" / "skills" / promoted_ref_skill / "references"
            self.assertTrue(ref_link.is_symlink())
            self.assertEqual(os.readlink(ref_link), "../../references")
            self.assertTrue((ref_link / "stack-naming-and-layout.md").is_file())
        repo_local_skills_dir = MONOREPO_ROOT / ".agents" / "skills"
        repo_local_skill_paths = (
            [(p.parent.name, p) for p in sorted(repo_local_skills_dir.glob("*/SKILL.md"))]
            if repo_local_skills_dir.is_dir()
            else []
        )
        skill_paths = (
            [
                (skill_name, PROJECT_ROOT / "skills" / skill_name / "SKILL.md")
                for skill_name in skill_dirs
            ]
            + [
                (skill_name, MONOREPO_ROOT / "shared" / "skills" / skill_name / "SKILL.md")
                for skill_name in shared_skill_dirs
            ]
            + repo_local_skill_paths
        )
        for skill_name, skill_path in skill_paths:
            validate_skill_file(skill_name, skill_path, MONOREPO_ROOT)

        global_skill_metadata_lines: list[str] = []
        for _skill_name, skill_path in skill_paths:
            if skill_path.is_relative_to(MONOREPO_ROOT / ".agents" / "skills"):
                continue
            fm, _ = parse_frontmatter(skill_path.read_text(encoding="utf-8"))
            assert fm is not None
            global_skill_metadata_lines.append(f"{fm['name']}: {fm['description']}")
        global_skill_metadata_tokens = estimate_tokens("\n".join(global_skill_metadata_lines))
        self.assertLess(
            global_skill_metadata_tokens,
            2500,
            f"Global AGY skill metadata estimate exceeds budget (~{global_skill_metadata_tokens:,} >= 2,500 tokens)",
        )

        for ref_path in (
            MONOREPO_ROOT / "shared" / "skills" / "go-systems-security/references/linux-fs-toctou.md",
            MONOREPO_ROOT / "shared" / "skills" / "go-systems-security/references/subprocess-git.md",
            MONOREPO_ROOT / "shared" / "skills" / "go-systems-security/references/http-loopback-security.md",
            MONOREPO_ROOT / "shared" / "skills" / "python-systems-sre/references/aws-and-io-safety.md",
            MONOREPO_ROOT / "shared" / "skills" / "python-systems-sre/references/fastapi-loopback-ui.md",
            PROJECT_ROOT / "skills" / "react-vite-ts/references/untrusted-ui-and-api.md",
            PROJECT_ROOT / "skills" / "react-vite-ts/references/devtool-ux-and-a11y.md",
            PROJECT_ROOT / "skills" / "retro/references/prose-ablation.md",
            MONOREPO_ROOT / "shared" / "skills" / "humanizer/references/patterns.md",
        ):
            self.assertTrue(ref_path.is_file(), f"Missing skill reference: {ref_path}")
            self.assertGreater(len(ref_path.read_text(encoding="utf-8").strip()), 100)

        commit_text = (PROJECT_ROOT / "skills" / "commit" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(">= 3", commit_text)
        self.assertIn("Repo-Convention-First", commit_text)
        signoff_text = (PROJECT_ROOT / "skills" / "milestone-signoff" / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("Ready for independent review", "PASS", "BLOCKED", "code inspection", "invoke_subagent"):
            self.assertIn(marker, signoff_text)
        retro_text = (PROJECT_ROOT / "skills" / "retro" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("analyze_usage.py", retro_text)
        self.assertNotIn("commit directly to `main`", retro_text)
        self.assertIn("feature/*", retro_text)
        self.assertIn("prose-ablation.md", retro_text)
        workflow_text = (PROJECT_ROOT / ".agents" / "rules" / "antigravity-workflow.md").read_text(encoding="utf-8")
        self.assertIn("/boost", workflow_text)
        self.assertIn("Attack the premise", workflow_text)
        self.assertIn("invoke_subagent", workflow_text)
        self.assertIn("never emit a copy-ready reviewer prompt", workflow_text)
        no_comments_text = (MONOREPO_ROOT / "shared" / "skills" / "no-comments" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("REVIEW", no_comments_text)
        investigate_text = (MONOREPO_ROOT / "shared" / "skills" / "investigate-first" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Attack the premise", investigate_text)
        humanizer_text = (MONOREPO_ROOT / "shared" / "skills" / "humanizer" / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("references/patterns.md", "CHANGELOG.md", "no-comments", "retro"):
            self.assertIn(marker, humanizer_text)

    def test_markdown_links_fences_and_public_privacy(self) -> None:
        md_files = [
            PROJECT_ROOT / "README.md",
            PROJECT_ROOT / "AGENTS.md",
            *sorted((PROJECT_ROOT / "docs").rglob("*.md")),
            *sorted((PROJECT_ROOT / ".agents" / "rules").glob("*.md")),
            *sorted((PROJECT_ROOT / ".agents" / "agents").glob("*.md")),
            *sorted((PROJECT_ROOT / "skills").glob("*/SKILL.md")),
            *sorted((PROJECT_ROOT / "skills").glob("*/references/*.md")),
            *sorted((MONOREPO_ROOT / "shared" / "skills").glob("*/SKILL.md")),
            *sorted((MONOREPO_ROOT / "shared" / "skills").glob("*/references/*.md")),
            *sorted((MONOREPO_ROOT / ".agents" / "skills").glob("*/SKILL.md")),
            *sorted((MONOREPO_ROOT / ".agents" / "skills").glob("*/references/*.md")),
            *sorted((MONOREPO_ROOT / "docs").rglob("*.md")),
        ]
        tracked = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        tracked_paths = set(tracked.stdout.splitlines())
        self.assertNotIn(".agents/hooks.json", tracked_paths)
        self.assertNotIn(".agents/mcp_config.json", tracked_paths)

        root_extra_tracked = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", "shared", ".agents/skills", "docs"],
            cwd=MONOREPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )

        scan_targets = [
            (PROJECT_ROOT, rel) for rel in sorted(tracked_paths)
        ] + [
            (MONOREPO_ROOT, rel) for rel in sorted(root_extra_tracked.stdout.splitlines())
        ]
        validate_markdown_and_privacy_hygiene(MONOREPO_ROOT, md_files, scan_targets)

    def test_skill_and_doc_hygiene_helpers_reject_invalid_fixtures(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_disable = root / ".agents" / "skills" / "bad-disable" / "SKILL.md"
            bad_disable.parent.mkdir(parents=True)
            bad_disable.write_text(
                "---\nname: bad-disable\ndescription: Valid length description text.\ndisable-model-invocation: \"yes\"\n---\n\n"
                + ("Body text. " * 20),
                encoding="utf-8",
            )
            with self.assertRaises((AssertionError, jsonschema.ValidationError)):
                validate_skill_file("bad-disable", bad_disable, root)

            missing_desc = root / ".agents" / "skills" / "missing-desc" / "SKILL.md"
            missing_desc.parent.mkdir(parents=True)
            missing_desc.write_text(
                "---\nname: missing-desc\n---\n\n" + ("Body text. " * 20),
                encoding="utf-8",
            )
            with self.assertRaises((AssertionError, jsonschema.ValidationError)):
                validate_skill_file("missing-desc", missing_desc, root)

            oversized = root / ".agents" / "skills" / "oversized" / "SKILL.md"
            oversized.parent.mkdir(parents=True)
            oversized.write_text(
                "---\nname: oversized\ndescription: Oversized skill description.\n---\n\n" + ("x" * 15001),
                encoding="utf-8",
            )
            with self.assertRaises(AssertionError):
                validate_skill_file("oversized", oversized, root)

            docs_dir = root / "docs"
            docs_dir.mkdir(parents=True)

            unbalanced = docs_dir / "unbalanced.md"
            unbalanced.write_text("# Doc\n```bash\necho hi\n", encoding="utf-8")
            with self.assertRaises(AssertionError):
                validate_markdown_and_privacy_hygiene(root, [unbalanced], [])

            broken_link = docs_dir / "broken-link.md"
            broken_link.write_text("# Doc\nSee [missing](does-not-exist.md).\n", encoding="utf-8")
            with self.assertRaises(AssertionError):
                validate_markdown_and_privacy_hygiene(root, [broken_link], [])

            leaked_secret = docs_dir / "secret.md"
            fake_key = "AK" + "IA" + "0" * 16
            leaked_secret.write_text(f"# Doc\n{fake_key}\n", encoding="utf-8")
            with self.assertRaises(AssertionError):
                validate_markdown_and_privacy_hygiene(root, [], [(root, "docs/secret.md")])

            with tempfile.TemporaryDirectory() as outside_tmp:
                outside_dir = Path(outside_tmp)
                outside_skill = outside_dir / "outside-skill.md"
                outside_skill.write_text(
                    "---\nname: symlink-skill\ndescription: Valid outside skill description.\n---\n\n"
                    + ("Body text. " * 20),
                    encoding="utf-8",
                )
                linked_skill = root / ".agents" / "skills" / "symlink-skill" / "SKILL.md"
                linked_skill.parent.mkdir(parents=True)
                linked_skill.symlink_to(outside_skill)
                with self.assertRaises(AssertionError):
                    validate_skill_file("symlink-skill", linked_skill, root)

                outside_doc = outside_dir / "outside.md"
                outside_doc.write_text("# Outside doc\n", encoding="utf-8")
                linked_doc = docs_dir / "linked.md"
                linked_doc.symlink_to(outside_doc)
                with self.assertRaises(AssertionError):
                    validate_markdown_and_privacy_hygiene(root, [linked_doc], [])


if __name__ == "__main__":
    unittest.main()
