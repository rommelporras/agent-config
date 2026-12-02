"""Exercise Codex configuration ownership through the root installer's CLI."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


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
        for name in ("codex", "shared"):
            shutil.copytree(REPO_ROOT / name, self.checkout / name, symlinks=True)

        antigravity = self.checkout / "antigravity"
        for directory in (".agents/agents", ".agents/rules", ".local"):
            (antigravity / directory).mkdir(parents=True)
        (antigravity / ".agents/rules/antigravity-workflow.md").touch()
        for filename in ("global-hooks.json", "mcp_config.json"):
            (antigravity / ".local" / filename).write_text("{}\n")
        for name in ("commit", "design-spec", "milestone-signoff", "react-vite-ts",
                     "retro", "in-your-own-words"):
            (antigravity / "skills" / name).mkdir(parents=True)

    def run_setup(self, *arguments):
        return subprocess.run(
            [self.checkout / "setup.sh", *arguments],
            cwd=self.checkout,
            env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
            text=True, capture_output=True, timeout=15,
        )

    def assert_success(self, *arguments):
        result = self.run_setup(*arguments)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def get_backup(self):
        backups = list((self.home / ".agent-config-backup").glob("setup-*"))
        self.assertEqual(len(backups), 1)
        return backups[0]


class TestCodexConfigOwnership(InstallerFixture):
    def test_fresh_home_needs_no_config(self):
        self.assert_success("--dry-run")
        self.assertEqual(list(self.home.iterdir()), [])
        self.assert_success()
        self.assertFalse(self.config.exists())
        self.assertTrue((self.config.parent / "AGENTS.md").samefile(
            self.checkout / "shared/AGENTS.md"
        ))
        self.assertIn("Already converged", self.assert_success())

    def test_preserves_explicit_trust_during_install_and_later_edit_on_rollback(self):
        self.config.parent.mkdir()
        original = f"[projects.'{self.checkout}']\n  trust_level = 'untrusted'\n"
        self.config.write_text(original)
        self.assert_success("--dry-run")
        self.assert_success()
        self.assertEqual(self.config.read_text(), original)

        newer = original + '\n[plugins."example@local"]\nenabled = true\n'
        self.config.write_text(newer)
        self.assert_success("--rollback", self.get_backup())
        self.assertEqual(self.config.read_text(), newer)
        self.assertFalse((self.config.parent / "AGENTS.md").is_symlink())

    def test_legacy_rollback_preserves_config_and_reports_backup(self):
        self.config.parent.mkdir()
        old_backup = self.home / "legacy-backup"
        old_backup.mkdir()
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


if __name__ == "__main__":
    unittest.main()
