"""Exercise Codex configuration ownership through the root installer's CLI."""

import fcntl
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib
import unittest

try:
    import yaml
except ImportError:  # pragma: no cover - optional dependency on minimal hosts
    yaml = None


REPO_ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT_SKILL_TEMPLATES = {
    "checkpointed-code-audit": "checkpoint-spec.md",
    "checkpointed-slice-executor": "checkpoint-plan.md",
}

RETIRED_EXPLORER_TOML = b"""name = "explorer"
description = "Fast read-only codebase search, symbol tracing, caller lookups, and dependency mapping."
model = "gpt-6.2-sol"
model_reasoning_effort = "low"
sandbox_mode = "read-only"
developer_instructions = \"\"\"
Operate strictly read-only: never modify files or run mutating commands.

- Follow `$investigate-first` when tracing ambiguous failures: separate observed symptoms from inferred causes, locate exact `file:line` callers and entry points, and stop once evidence answers the question.
- Return concise, factual findings with exact file paths, symbol names, and line numbers.
\"\"\"
"""


class InstallerFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=REPO_ROOT)
        self.addCleanup(temporary.cleanup)
        self.checkout = Path(temporary.name) / "checkout"
        self.home = Path(temporary.name) / "home"
        self.home.mkdir()
        self.config = self.home / ".codex/config.toml"
        self.checkout.mkdir()
        shutil.copy2(REPO_ROOT / "setup.sh", self.checkout / "setup.sh")
        shutil.copy2(REPO_ROOT / "harnesses.env.example", self.checkout / "harnesses.env.example")
        for name in ("codex", "shared", "claude"):
            shutil.copytree(REPO_ROOT / name, self.checkout / name, symlinks=True)

        antigravity = self.checkout / "antigravity"
        for directory in (".agents/agents", ".agents/rules", ".local"):
            (antigravity / directory).mkdir(parents=True)
        (antigravity / ".agents/rules/antigravity-workflow.md").touch()
        for filename in ("global-hooks.json", "mcp_config.json"):
            (antigravity / ".local" / filename).write_text("{}\n")
        for name in ("commit", "milestone-signoff", "react-vite-ts", "retro", "in-your-own-words"):
            skill_dir = antigravity / "skills" / name
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(f"---\nname: {name}\ndescription: fixture\n---\n")
        shutil.copytree(
            REPO_ROOT / "antigravity/skills/design-spec",
            antigravity / "skills/design-spec",
            symlinks=True,
        )

    def run_setup(self, *arguments, env_overrides=None):
        env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}
        if env_overrides:
            env.update(env_overrides)
        return subprocess.run(
            [self.checkout / "setup.sh", *arguments],
            cwd=self.checkout,
            env=env,
            text=True, capture_output=True, timeout=15,
        )

    def assert_success(self, *arguments, env_overrides=None):
        result = self.run_setup(*arguments, env_overrides=env_overrides)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def get_backup(self):
        backups = list((self.home / ".agent-config-backup").glob("setup-*"))
        self.assertEqual(len(backups), 1)
        return backups[0]


class TestCodexConfigOwnership(InstallerFixture):
    CODEX_ENV = {"ACTIVE_HARNESSES": "antigravity,codex"}

    def test_installed_checkpoint_skills_resolve_templates_in_both_harnesses(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        for parent in (".gemini/config/skills", ".agents/skills"):
            for name, template in CHECKPOINT_SKILL_TEMPLATES.items():
                with self.subTest(parent=parent, skill=name):
                    installed = self.home / parent / name
                    source = self.checkout / "shared/skills" / name
                    reference_path = Path("references") / template
                    self.assertTrue(installed.is_symlink())
                    self.assertEqual(installed.resolve(strict=True), source)
                    self.assertTrue((installed / reference_path).is_file())
                    self.assertEqual(
                        (installed / reference_path).resolve(strict=True),
                        source / reference_path,
                    )

    def test_installed_review_skills_share_gate_reference(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        expected = self.checkout / "shared/references/spec-plan-gate.md"
        for skill_path in (
            ".agents/skills/spec-plan-critic",
            ".gemini/config/skills/design-spec",
        ):
            with self.subTest(skill_path=skill_path):
                reference = self.home / skill_path / "references/spec-plan-gate.md"
                self.assertTrue(reference.is_file(), f"Missing installed reference: {reference}")
                self.assertEqual(reference.resolve(strict=True), expected)

    def test_fresh_home_needs_no_config(self):
        self.assert_success("--dry-run", env_overrides=self.CODEX_ENV)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assert_success(env_overrides=self.CODEX_ENV)
        self.assertFalse(self.config.exists())
        self.assertTrue((self.config.parent / "AGENTS.md").samefile(
            self.checkout / "shared/AGENTS.md"
        ))
        self.assertIn("Already converged", self.assert_success(env_overrides=self.CODEX_ENV))

    def test_preserves_explicit_trust_during_install_and_later_edit_on_rollback(self):
        self.config.parent.mkdir()
        original = f"[projects.'{self.checkout}']\n  trust_level = 'untrusted'\n"
        self.config.write_text(original)
        self.assert_success("--dry-run", env_overrides=self.CODEX_ENV)
        self.assert_success(env_overrides=self.CODEX_ENV)
        self.assertEqual(self.config.read_text(), original)

        newer = original + '\n[plugins."example@local"]\nenabled = true\n'
        self.config.write_text(newer)
        self.assert_success("--rollback", self.get_backup())
        self.assertEqual(self.config.read_text(), newer)
        self.assertFalse((self.config.parent / "AGENTS.md").is_symlink())

    def test_legacy_rollback_preserves_config_and_reports_backup(self):
        self.config.parent.mkdir()
        old_backup = self.home / ".agent-config-backup/setup-legacy"
        old_backup.mkdir(parents=True)
        original = old_backup / "codex-config.toml.orig"
        original.write_text('service_tier = "default"\n')
        (old_backup / "manifest.tsv").write_text(
            "ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n"
            f"TOML_MODIFIED\t{self.config}\t{original}\ttrusted-project\n"
        )
        newer = 'service_tier = "default"\n[projects."/other"]\ntrust_level = "untrusted"\n'
        self.config.write_text(newer)
        output = self.assert_success("--rollback", old_backup)
        self.assertEqual(self.config.read_text(), newer)
        self.assertIn(str(original), output)

    def test_codex_agents_toml_skills_and_wiring(self):
        agents_dir = REPO_ROOT / "codex/agents"
        toml_files = sorted(agents_dir.glob("*.toml"))
        self.assertEqual([p.name for p in toml_files], ["reviewer.toml"])
        reviewer = tomllib.loads((agents_dir / "reviewer.toml").read_text(encoding="utf-8"))
        self.assertEqual(reviewer.get("name"), "reviewer")
        self.assertEqual(reviewer.get("model"), "gpt-6.2-astra")
        self.assertEqual(reviewer.get("model_reasoning_effort"), "medium")
        self.assertNotIn("sandbox_mode", reviewer)
        self.assertTrue(reviewer.get("description", "").strip())
        self.assertTrue(reviewer.get("developer_instructions", "").strip())

        codex_skills_root = REPO_ROOT / "codex/skills"
        if codex_skills_root.exists():
            self.assertEqual([p for p in codex_skills_root.iterdir() if p.is_dir()], [])

        skills_root = REPO_ROOT / "shared/skills"
        expected_skills = {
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
        }
        actual_skills = {p.name for p in skills_root.iterdir() if p.is_dir()}
        self.assertEqual(actual_skills, expected_skills)

        skill_dirs = [skills_root / name for name in sorted(expected_skills)]
        for skill_dir in skill_dirs:
            skill_md = skill_dir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing {skill_md}")
            match = re.match(r"^---\s*\n(.*?)\n---\s*\n", skill_md.read_text(encoding="utf-8"), re.DOTALL)
            self.assertIsNotNone(match, f"Missing frontmatter in {skill_md}")

        for ref_skill in ("spec-plan-critic", "diff-review"):
            refs = skills_root / ref_skill / "references"
            self.assertTrue(refs.is_symlink(), f"Expected symlinked references in {ref_skill}")
            resolved = refs.resolve(strict=True)
            self.assertEqual(resolved, (REPO_ROOT / "shared/references").resolve(strict=True))
            self.assertTrue(resolved.is_dir())

        target_agents = self.home / ".codex/agents"
        target_agents.mkdir(parents=True)
        (target_agents / "reviewer.toml").symlink_to(self.checkout / "codex/agents/reviewer.toml")
        custom = target_agents / "custom-local.toml"
        custom.write_text('name = "custom-local"\ndescription = "keep"\ndeveloper_instructions = "keep"\n')

        self.assert_success(env_overrides=self.CODEX_ENV)
        installed = target_agents / "reviewer.toml"
        self.assertTrue(installed.is_file())
        self.assertFalse(installed.is_symlink())
        self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o644)
        self.assertEqual(
            installed.read_bytes(),
            (self.checkout / "codex/agents/reviewer.toml").read_bytes(),
        )
        self.assertTrue(custom.is_file())
        self.assertIn("Already converged", self.assert_success(env_overrides=self.CODEX_ENV))

        self.assert_success("--rollback", self.get_backup())
        self.assertTrue((target_agents / "reviewer.toml").is_symlink())
        self.assertTrue(custom.is_file())

    def test_skill_and_ui_yaml_schemas(self):
        if yaml is None:
            self.skipTest("PyYAML not installed")
        skills = sorted(p for p in (REPO_ROOT / "shared/skills").iterdir() if p.is_dir())
        expected_ui_skills = {
            "investigate-first", "migration", "surgical-patch",
            *CHECKPOINT_SKILL_TEMPLATES,
        }
        actual_ui_skills = set()

        for skill_dir in skills:
            skill_md = skill_dir / "SKILL.md"
            match = re.match(r"^---\s*\n(.*?)\n---\s*\n", skill_md.read_text(encoding="utf-8"), re.DOTALL)
            self.assertIsNotNone(match)
            frontmatter = yaml.safe_load(match.group(1))
            self.assertIsInstance(frontmatter, dict)
            self.assertEqual(frontmatter.get("name"), skill_dir.name)
            description = frontmatter.get("description")
            self.assertIsInstance(description, str)
            self.assertTrue(description.strip())

            openai_yaml = skill_dir / "agents/openai.yaml"
            if openai_yaml.exists():
                actual_ui_skills.add(skill_dir.name)
                ui_data = yaml.safe_load(openai_yaml.read_text(encoding="utf-8"))
                self.assertIsInstance(ui_data, dict)
                self.assertIn("interface", ui_data)
                if skill_dir.name in CHECKPOINT_SKILL_TEMPLATES:
                    self.assertIs(ui_data["policy"]["allow_implicit_invocation"], False)

        self.assertEqual(actual_ui_skills, expected_ui_skills)

    def test_conflicting_flags_are_rejected_without_mutation(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        backup = self.get_backup()
        installed_role = self.home / ".codex/agents/reviewer.toml"
        before_bytes = installed_role.read_bytes()

        for args in (
            ("--dry-run", "--rollback", backup),
            ("--rollback", backup, "--dry-run"),
            ("--check", "--rollback", backup),
            ("--harnesses", "antigravity", "--rollback", backup),
            ("--dry-run", "--check"),
        ):
            with self.subTest(args=args):
                result = self.run_setup(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(installed_role.read_bytes(), before_bytes)
                self.assertFalse((backup / ".rolled-back").exists())

    def test_edited_role_is_preserved_on_rollback(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        installed_role = self.home / ".codex/agents/reviewer.toml"
        edited = b'# user local override\nname = "reviewer"\n'
        installed_role.write_bytes(edited)

        output = self.assert_success("--rollback", self.get_backup())
        self.assertIn("Preserving modified file", output)
        self.assertEqual(installed_role.read_bytes(), edited)

    def test_rollback_replay_preserves_restored_original(self):
        agents_dir = self.home / ".codex/agents"
        agents_dir.mkdir(parents=True)
        original = b'# pre-existing local role\nname = "reviewer"\n'
        role_path = agents_dir / "reviewer.toml"
        role_path.write_bytes(original)

        self.assert_success(env_overrides=self.CODEX_ENV)
        backup = self.get_backup()
        self.assert_success("--rollback", backup)
        self.assertEqual(role_path.read_bytes(), original)

        replay_output = self.assert_success("--rollback", backup)
        self.assertIn("Already rolled back", replay_output)
        self.assertEqual(role_path.read_bytes(), original)

    def test_interrupted_mode_repair_rollback_retry_preserves_restored_original(self):
        agents_dir = self.home / ".codex/agents"
        agents_dir.mkdir(parents=True)
        role_bytes = (self.checkout / "codex/agents/reviewer.toml").read_bytes()
        role_path = agents_dir / "reviewer.toml"
        role_path.write_bytes(role_bytes)
        role_path.chmod(0o600)

        self.assert_success(env_overrides=self.CODEX_ENV)
        self.assertEqual(stat.S_IMODE(role_path.stat().st_mode), 0o644)
        backup = self.get_backup()

        # Make a second target's parent read-only so rollback fails after restoring reviewer.toml.
        skills_dir = self.home / ".agents/skills"
        skills_dir.chmod(0o555)
        try:
            failed = self.run_setup("--rollback", backup)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse((backup / ".rolled-back").exists())
            self.assertEqual(stat.S_IMODE(role_path.stat().st_mode), 0o600)
        finally:
            skills_dir.chmod(0o755)

        # Retry must not re-delete the restored 0600 original.
        self.assert_success("--rollback", backup)
        self.assertTrue((backup / ".rolled-back").exists())
        self.assertEqual(role_path.read_bytes(), role_bytes)
        self.assertEqual(stat.S_IMODE(role_path.stat().st_mode), 0o600)

    def test_historical_manifest_rollback_and_legacy_file_preservation(self):
        agents_dir = self.home / ".codex/agents"
        skills_dir = self.home / ".agents/skills"
        agents_dir.mkdir(parents=True)
        skills_dir.mkdir(parents=True)

        # Simulate prior installer outputs: retired links/files + an unhashed GENERATED_FILE.
        (skills_dir / "lean-build").symlink_to(self.checkout / "codex/skills/lean-build")
        (skills_dir / "verify-and-stop").symlink_to(self.checkout / "codex/skills/verify-and-stop")
        (agents_dir / "explorer.toml").write_bytes(b"legacy-explorer\n")
        (agents_dir / "quick-worker.toml").write_bytes(b"legacy-quick-worker\n")
        (agents_dir / "reviewer.toml").write_bytes(
            (self.checkout / "codex/agents/reviewer.toml").read_bytes()
        )

        legacy_backup = self.home / ".agent-config-backup/setup-prior"
        legacy_backup.mkdir(parents=True)
        (legacy_backup / "manifest.tsv").write_text(
            "ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n"
            f"CREATED_SYMLINK\t{skills_dir / 'lean-build'}\t{self.checkout / 'codex/skills/lean-build'}\tlinked\n"
            f"CREATED_SYMLINK\t{skills_dir / 'verify-and-stop'}\t{self.checkout / 'codex/skills/verify-and-stop'}\tlinked\n"
            f"GENERATED_FILE\t{agents_dir / 'explorer.toml'}\t{self.checkout / 'codex/agents/explorer.toml'}\tcopied\n"
            f"GENERATED_FILE\t{agents_dir / 'quick-worker.toml'}\t{self.checkout / 'codex/agents/quick-worker.toml'}\tcopied\n"
            f"GENERATED_FILE\t{agents_dir / 'reviewer.toml'}\t{self.checkout / 'codex/agents/reviewer.toml'}\tcopied\n"
        )

        output = self.assert_success("--rollback", legacy_backup)
        self.assertFalse((skills_dir / "lean-build").is_symlink())
        self.assertFalse((skills_dir / "verify-and-stop").is_symlink())
        self.assertIn("Preserving legacy file without install-time checksum", output)
        self.assertTrue((agents_dir / "reviewer.toml").is_file())
        self.assertTrue((agents_dir / "explorer.toml").is_file())

    def test_ownership_checked_retirement_of_deleted_roles_and_skills(self):
        agents_dir = self.home / ".codex/agents"
        skills_dir = self.home / ".agents/skills"
        agents_dir.mkdir(parents=True)
        skills_dir.mkdir(parents=True)

        (agents_dir / "explorer.toml").write_bytes(RETIRED_EXPLORER_TOML)
        (agents_dir / "explorer.toml").chmod(0o644)
        custom_worker = b'name = "quick-worker"\n# customized\n'
        (agents_dir / "quick-worker.toml").write_bytes(custom_worker)
        (skills_dir / "lean-build").symlink_to(self.checkout / "codex/skills/lean-build")
        (skills_dir / "verify-and-stop").symlink_to(self.checkout / "codex/skills/verify-and-stop")

        check_drift = self.run_setup("--check", env_overrides=self.CODEX_ENV)
        self.assertEqual(check_drift.returncode, 2, check_drift.stdout + check_drift.stderr)
        self.assertIn("RETIRE_FILE", check_drift.stdout)
        self.assertIn("RETIRE_SYMLINK", check_drift.stdout)
        self.assertIn("PRESERVE_CUSTOM", check_drift.stdout)

        self.assert_success(env_overrides=self.CODEX_ENV)
        self.assertFalse((agents_dir / "explorer.toml").exists())
        self.assertFalse((skills_dir / "lean-build").is_symlink())
        self.assertFalse((skills_dir / "verify-and-stop").is_symlink())
        self.assertEqual((agents_dir / "quick-worker.toml").read_bytes(), custom_worker)
        self.assertEqual(self.run_setup("--check", env_overrides=self.CODEX_ENV).returncode, 0)

        self.assert_success("--rollback", self.get_backup())
        self.assertEqual((agents_dir / "explorer.toml").read_bytes(), RETIRED_EXPLORER_TOML)
        self.assertTrue((skills_dir / "lean-build").is_symlink())
        self.assertTrue((skills_dir / "verify-and-stop").is_symlink())

    def test_retires_safe_refactor_and_semantic_review_across_harnesses(self):
        agy_skills = self.home / ".gemini/config/skills"
        codex_skills = self.home / ".agents/skills"
        claude_skills = self.home / ".claude/skills"
        for d in (agy_skills, codex_skills, claude_skills):
            d.mkdir(parents=True)

        custom_target = self.home / "custom-safe-refactor"
        custom_target.mkdir()

        retired_links = [
            (agy_skills / "safe-refactor", self.checkout / "shared/skills/safe-refactor"),
            (agy_skills / "semantic-review-refactor", self.checkout / "shared/skills/semantic-review-refactor"),
            (codex_skills / "safe-refactor", self.checkout / "shared/skills/safe-refactor"),
            (codex_skills / "semantic-review-refactor", self.checkout / "shared/skills/semantic-review-refactor"),
            (claude_skills / "safe-refactor", self.checkout / "shared/skills/safe-refactor"),
            (claude_skills / "semantic-review-refactor", self.checkout / "shared/skills/semantic-review-refactor"),
        ]
        for link, target in retired_links:
            link.symlink_to(target)

        custom_link = codex_skills / "custom-keep"
        custom_link.symlink_to(custom_target)
        check_res = self.run_setup("--check", "--harnesses", "antigravity,codex,claude")
        self.assertEqual(check_res.returncode, 2, check_res.stdout + check_res.stderr)
        self.assertEqual(check_res.stdout.count("RETIRE_SYMLINK"), 6)

        self.assert_success("--harnesses", "antigravity,codex,claude")
        for link, _ in retired_links:
            self.assertFalse(link.is_symlink(), f"Expected retired symlink removed: {link}")
        self.assertTrue(custom_link.is_symlink())
        self.assertEqual(self.run_setup("--check", "--harnesses", "antigravity,codex,claude").returncode, 0)

        self.assert_success("--rollback", self.get_backup())
        for link, target in retired_links:
            self.assertTrue(link.is_symlink(), f"Expected retired symlink restored: {link}")
            self.assertEqual(link.readlink(), target)

        # Pointing safe-refactor at a custom external directory must not be retired.
        (agy_skills / "safe-refactor").unlink()
        (agy_skills / "safe-refactor").symlink_to(custom_target)
        self.assert_success("--harnesses", "antigravity,codex,claude")
        self.assertTrue((agy_skills / "safe-refactor").is_symlink())
        self.assertEqual((agy_skills / "safe-refactor").readlink(), custom_target)

    def test_retirement_preserves_role_with_custom_permissions(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        role_path = self.home / ".codex/agents/explorer.toml"
        role_path.write_bytes(RETIRED_EXPLORER_TOML)
        role_path.chmod(0o600)
        self.assert_success("--check", env_overrides=self.CODEX_ENV)
        self.assert_success(env_overrides=self.CODEX_ENV)
        self.assertEqual(role_path.read_bytes(), RETIRED_EXPLORER_TOML)
        self.assertEqual(stat.S_IMODE(role_path.stat().st_mode), 0o600)

    def test_rollback_validation_rejects_bad_action_bindings_escapes_and_external_codex_home(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        outside = self.home / "outside.txt"
        outside.write_text("keep\n")
        bad_backup = self.home / ".agent-config-backup/setup-invalid"
        (bad_backup / "items").mkdir(parents=True)

        # Case 1: unmanaged destination
        (bad_backup / "manifest.tsv").write_text(
            "ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n"
            f"GENERATED_FILE\t{outside}\t{self.checkout / 'codex/agents/reviewer.toml'}\tdeterministic\n"
        )
        res1 = self.run_setup("--rollback", bad_backup)
        self.assertNotEqual(res1.returncode, 0)
        self.assertIn("Disallowed rollback destination", res1.stderr)
        self.assertEqual(outside.read_text(), "keep\n")

        # Case 2: CREATED_SYMLINK targeting a managed parent directory
        (bad_backup / "manifest.tsv").write_text(
            "ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n"
            f"CREATED_SYMLINK\t{self.home / '.codex/agents'}\t{self.checkout / 'codex/agents'}\tlinked\n"
        )
        res2 = self.run_setup("--rollback", bad_backup)
        self.assertNotEqual(res2.returncode, 0)
        self.assertIn("Disallowed rollback destination for CREATED_SYMLINK", res2.stderr)

        # Case 3: BACKUP_MOVE source outside items/
        (bad_backup / "stray").write_text("stray\n")
        (bad_backup / "manifest.tsv").write_text(
            "ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n"
            f"BACKUP_MOVE\t{self.home / '.codex/agents/reviewer.toml'}\t{bad_backup / 'stray'}\trelocated\n"
        )
        res3 = self.run_setup("--rollback", bad_backup)
        self.assertNotEqual(res3.returncode, 0)
        self.assertIn("must reside directly inside", res3.stderr)

        # Case 4: external backup directory with codex_home override must be rejected
        unrelated = self.home / "unrelated-dir"
        unrelated.mkdir()
        (unrelated / "AGENTS.md").write_text("keep\n")
        external_backup = self.home / "unmanaged-backup"
        bad_backup.rename(external_backup)
        bad_backup = external_backup
        (bad_backup / "codex_home").write_text(f"{unrelated}\n")
        (bad_backup / "manifest.tsv").write_text(
            "ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n"
            f"CREATED_SYMLINK\t{unrelated / 'AGENTS.md'}\t{self.checkout / 'codex/AGENTS.md'}\tlinked\n"
        )
        res4 = self.run_setup("--rollback", bad_backup)
        self.assertNotEqual(res4.returncode, 0)
        self.assertIn("outside the managed backup directory", res4.stderr)
        self.assertTrue((unrelated / "AGENTS.md").is_file())

    def test_failed_rollback_does_not_mark_rolled_back(self):
        agents_dir = self.home / ".codex/agents"
        agents_dir.mkdir(parents=True)
        original = b'# original\nname = "reviewer"\n'
        role_path = agents_dir / "reviewer.toml"
        role_path.write_bytes(original)

        self.assert_success(env_overrides=self.CODEX_ENV)
        backup = self.get_backup()
        agents_dir.chmod(0o555)
        try:
            failed = self.run_setup("--rollback", backup)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse((backup / ".rolled-back").exists())
        finally:
            agents_dir.chmod(0o755)

        self.assert_success("--rollback", backup)
        self.assertTrue((backup / ".rolled-back").exists())
        self.assertEqual(role_path.read_bytes(), original)

    def test_sequential_installs_create_distinct_backup_dirs(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        (self.home / ".codex/agents/reviewer.toml").write_bytes(b"drift\n")
        self.assert_success(env_overrides=self.CODEX_ENV)
        backups = list((self.home / ".agent-config-backup").glob("setup-*"))
        self.assertEqual(len(backups), 2)
        for backup in backups:
            self.assertTrue((backup / "manifest.tsv").is_file())

    def test_concurrent_install_waits_on_backup_root_lock_and_rejects_fifo(self):
        backup_root = self.home / ".agent-config-backup"
        os.mkfifo(backup_root)
        fifo_res = self.run_setup(env_overrides=self.CODEX_ENV)
        self.assertNotEqual(fifo_res.returncode, 0)
        self.assertIn("not a directory", fifo_res.stderr)
        backup_root.unlink()

        backup_root.mkdir()
        agents_dir = self.home / ".codex/agents"
        agents_dir.parent.mkdir()
        original_dir = self.home / "original-agents"
        original_dir.mkdir()
        agents_dir.symlink_to(original_dir, target_is_directory=True)
        tools_dir = self.checkout / "bin"
        tools_dir.mkdir()
        lock_probe = tools_dir / "flock"
        lock_probe.write_text(
            '#!/bin/sh\nprintf "entering flock\\n" >&2\nexec "$REAL_FLOCK" "$@"\n'
        )
        lock_probe.chmod(0o755)

        dir_fd = os.open(backup_root, os.O_RDONLY)
        try:
            fcntl.flock(dir_fd, fcntl.LOCK_EX)
            process = subprocess.Popen(
                [self.checkout / "setup.sh"],
                cwd=self.checkout,
                env={"HOME": str(self.home), "PATH": f"{tools_dir}:{os.environ['PATH']}",
                     "REAL_FLOCK": shutil.which("flock"), **self.CODEX_ENV},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                self.assertEqual(process.stderr.readline().strip(), "entering flock")
                # A cooperating installer finishes replacing the symlink before releasing its lock.
                agents_dir.unlink()
                agents_dir.mkdir()
                custom_role = agents_dir / "custom.toml"
                custom_role.write_text('name = "custom"\n')
            finally:
                fcntl.flock(dir_fd, fcntl.LOCK_UN)
                stdout, stderr = process.communicate(timeout=15)
        finally:
            os.close(dir_fd)

        self.assertEqual(process.returncode, 0, stdout + stderr)
        self.assertTrue((agents_dir / "reviewer.toml").is_file())
        self.assertEqual(custom_role.read_text(), 'name = "custom"\n')

    def test_check_detects_content_and_mode_drift(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        converged = self.run_setup("--check", env_overrides=self.CODEX_ENV)
        self.assertEqual(converged.returncode, 0, converged.stdout + converged.stderr)

        role_path = self.home / ".codex/agents/reviewer.toml"
        role_path.chmod(0o600)
        mode_drift = self.run_setup("--check", env_overrides=self.CODEX_ENV)
        self.assertEqual(mode_drift.returncode, 2, mode_drift.stdout + mode_drift.stderr)
        self.assertIn("OUTDATED_MODE", mode_drift.stdout)

        self.assert_success(env_overrides=self.CODEX_ENV)
        self.assertEqual(stat.S_IMODE(role_path.stat().st_mode), 0o644)

        role_path.write_bytes(b"drifted\n")
        content_drift = self.run_setup("--check", env_overrides=self.CODEX_ENV)
        self.assertEqual(content_drift.returncode, 2, content_drift.stdout + content_drift.stderr)
        self.assertIn("OUTDATED_FILE", content_drift.stdout)

    def test_codex_home_override_persists_to_rollback_and_blocks_forbidden_prospective_path(self):
        forbidden_codex_home = self.home / ".kiro/codex"
        blocked = self.run_setup(
            env_overrides={**self.CODEX_ENV, "CODEX_HOME": str(forbidden_codex_home)}
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("forbidden path", blocked.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

        custom_codex_home = self.home / "codex$home'dir"
        self.assert_success(
            env_overrides={**self.CODEX_ENV, "CODEX_HOME": str(custom_codex_home)}
        )
        self.assertTrue((custom_codex_home / "AGENTS.md").samefile(
            self.checkout / "shared/AGENTS.md"
        ))
        self.assertTrue((custom_codex_home / "agents/reviewer.toml").is_file())
        self.assertFalse((self.home / ".codex").exists())
        self.assertTrue((self.home / ".agents/skills/surgical-patch/SKILL.md").is_file())

        # Rollback with CODEX_HOME unset must still target custom_codex_home.
        first_backup = self.get_backup()
        self.assert_success("--rollback", first_backup)
        self.assertFalse((custom_codex_home / "AGENTS.md").exists())
        self.assertFalse((custom_codex_home / "agents/reviewer.toml").exists())

        # Re-install and select the newly created backup directory by set difference.
        before_backups = set((self.home / ".agent-config-backup").glob("setup-*"))
        self.assert_success(
            env_overrides={**self.CODEX_ENV, "CODEX_HOME": str(custom_codex_home)}
        )
        after_backups = set((self.home / ".agent-config-backup").glob("setup-*"))
        new_backups = after_backups - before_backups
        self.assertEqual(len(new_backups), 1)
        second_backup = next(iter(new_backups))

        helper = subprocess.run(
            [second_backup / "rollback.sh"],
            cwd=self.checkout,
            env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
            text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(helper.returncode, 0, helper.stdout + helper.stderr)
        self.assertFalse((custom_codex_home / "AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main()
