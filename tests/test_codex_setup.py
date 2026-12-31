"""Exercise Codex configuration ownership through the root installer's CLI."""

import fcntl
import os
import re
import shutil
import stat
import subprocess
import tomllib
import unittest
from pathlib import Path
from typing import ClassVar

from installer_fixture import (
    CHECKPOINT_SKILL_TEMPLATES,
    REPO_ROOT,
    RETIRED_EXPLORER_TOML,
    InstallerFixture,
)

try:
    import yaml
except ImportError:  # pragma: no cover - optional dependency on minimal hosts
    yaml = None

__all__ = ["REPO_ROOT", "InstallerFixture", "TestCodexConfigOwnership"]


class TestCodexConfigOwnership(InstallerFixture):
    CODEX_ENV: ClassVar[dict[str, str]] = {"ACTIVE_HARNESSES": "antigravity,codex"}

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
        explicit_only_ui_skills = {
            "ship", "handoff", "no-comments", "correct",
            *CHECKPOINT_SKILL_TEMPLATES,
        }
        expected_ui_skills = {
            "investigate-first", "migration", "surgical-patch",
            *explicit_only_ui_skills,
        }
        actual_ui_skills = set()

        for skill_dir in skills:
            skill_md = skill_dir / "SKILL.md"
            match = re.match(r"^---\s*\n(.*?)\n---\s*\n", skill_md.read_text(encoding="utf-8"), re.DOTALL)
            self.assertIsNotNone(match)
            assert match is not None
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
                if skill_dir.name in explicit_only_ui_skills:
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

    def test_sequential_installs_create_distinct_backup_dirs(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        (self.home / ".codex/agents/reviewer.toml").write_bytes(b"drift\n")
        self.assert_success(env_overrides=self.CODEX_ENV)
        backups = list((self.home / ".tethys-backup").glob("setup-*"))
        self.assertEqual(len(backups), 2)
        for backup in backups:
            self.assertTrue((backup / "manifest.tsv").is_file())

    def test_concurrent_install_waits_on_backup_root_lock_and_rejects_fifo(self):
        backup_root = self.home / ".tethys-backup"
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

        real_flock = shutil.which("flock")
        self.assertIsNotNone(real_flock)
        assert real_flock is not None

        dir_fd = os.open(backup_root, os.O_RDONLY)
        try:
            fcntl.flock(dir_fd, fcntl.LOCK_EX)
            process = subprocess.Popen(
                [self.checkout / "setup.sh"],
                cwd=self.checkout,
                env={"HOME": str(self.home), "PATH": f"{tools_dir}:{os.environ['PATH']}",
                     "REAL_FLOCK": real_flock, **self.CODEX_ENV},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                assert process.stderr is not None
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
        before_backups = set((self.home / ".tethys-backup").glob("setup-*"))
        self.assert_success(
            env_overrides={**self.CODEX_ENV, "CODEX_HOME": str(custom_codex_home)}
        )
        after_backups = set((self.home / ".tethys-backup").glob("setup-*"))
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

    def test_retirement_preserves_role_with_custom_permissions(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        role_path = self.home / ".codex/agents/explorer.toml"
        role_path.write_bytes(RETIRED_EXPLORER_TOML)
        role_path.chmod(0o600)
        self.assert_success("--check", env_overrides=self.CODEX_ENV)
        self.assert_success(env_overrides=self.CODEX_ENV)
        self.assertEqual(role_path.read_bytes(), RETIRED_EXPLORER_TOML)
        self.assertEqual(stat.S_IMODE(role_path.stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
