"""Check installer and recovery path boundaries with temporary homes."""

import os
from typing import ClassVar

from test_codex_setup import InstallerFixture


class SetupPathTests(InstallerFixture):
    CODEX_ENV: ClassVar[dict[str, str]] = {"ACTIVE_HARNESSES": "antigravity,codex"}

    def test_external_codex_home_is_rejected_before_install(self):
        external = self.checkout.parent / "external"
        for args in [("--dry-run",), ("--check",), ()]:
            with self.subTest(args=args):
                result = self.run_setup(
                    *args,
                    env_overrides={**self.CODEX_ENV, "CODEX_HOME": str(external)},
                )
                self.assertEqual(result.returncode, 1)
                self.assertFalse(external.exists())
                self.assertEqual(list(self.home.iterdir()), [])

    def test_redirected_grandparent_rejected_before_rollback(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        backup = self.get_backup()
        actual = self.home / ".agents"
        relocated = self.checkout.parent / "relocated"
        actual.rename(relocated)
        actual.symlink_to(relocated, target_is_directory=True)
        result = self.run_setup("--rollback", backup)
        self.assertEqual(result.returncode, 1)
        self.assertTrue((relocated / "skills/surgical-patch").is_symlink())
        self.assertTrue((self.home / ".codex/agents/reviewer.toml").is_file())
        self.assertFalse((backup / ".rolled-back").exists())

    def test_ancestors_checked_before_install(self):
        redirected = self.checkout.parent / "external"
        redirected.mkdir()
        (self.home / ".agents").symlink_to(redirected, target_is_directory=True)
        for args in [("--dry-run",), ("--check",), ()]:
            with self.subTest(args=args):
                self.assertEqual(
                    self.run_setup(*args, env_overrides=self.CODEX_ENV).returncode, 1
                )
                self.assertEqual(list(redirected.iterdir()), [])

    def test_redirected_rollback_controls_are_rejected_without_mutation(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        backup = self.get_backup()
        role = self.home / ".codex/agents/reviewer.toml"
        for name in ("manifest.tsv", "active_harnesses", "codex_home", ".rollback-done", ".rolled-back"):
            control = backup / name
            original = control.read_bytes() if control.exists() else b""
            for link_kind in ("symlink", "hardlink"):
                with self.subTest(control=name, link_kind=link_kind):
                    target = self.checkout.parent / "other-file"
                    target.write_bytes(original)
                    control.unlink(missing_ok=True)
                    if link_kind == "symlink":
                        control.symlink_to(target)
                    else:
                        os.link(target, control)
                    result = self.run_setup("--rollback", backup)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(target.read_bytes(), original)
                    self.assertTrue(role.is_file())
                    control.unlink()
                    target.unlink()
            if original:
                control.write_bytes(original)
