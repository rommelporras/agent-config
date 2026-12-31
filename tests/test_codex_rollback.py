"""Rollback safety and retired role/skill ownership tests for root setup.sh."""

import stat
import unittest
from typing import ClassVar

from installer_fixture import RETIRED_EXPLORER_TOML, InstallerFixture


class TestCodexRollbackAndRetirement(InstallerFixture):
    CODEX_ENV: ClassVar[dict[str, str]] = {"ACTIVE_HARNESSES": "antigravity,codex"}

    def test_legacy_rollback_preserves_config_and_reports_backup(self):
        self.config.parent.mkdir()
        old_backup = self.home / ".tethys-backup/setup-legacy"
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

        legacy_backup = self.home / ".tethys-backup/setup-prior"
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

    def test_rollback_validation_rejects_bad_action_bindings_escapes_and_external_codex_home(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        outside = self.home / "outside.txt"
        outside.write_text("keep\n")
        bad_backup = self.home / ".tethys-backup/setup-invalid"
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


if __name__ == "__main__":
    unittest.main()
