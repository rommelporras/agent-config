"""Prove failed recovery remains retryable without losing intervening edits."""

import os
import shutil
from typing import ClassVar

from test_codex_setup import InstallerFixture


class RollbackProgressTests(InstallerFixture):
    CODEX_ENV: ClassVar[dict[str, str]] = {"ACTIVE_HARNESSES": "antigravity,codex"}

    def install_shim(self, name, body):
        directory = self.checkout / "test-bin"
        directory.mkdir(exist_ok=True)
        script = directory / name
        script.write_text("#!/bin/sh\n" + body)
        script.chmod(0o755)
        return {"PATH": f"{directory}:{os.environ['PATH']}"}

    def test_deferred_original_is_restored_after_moving_edit_aside(self):
        role = self.home / ".codex/agents/reviewer.toml"
        role.parent.mkdir(parents=True)
        role.write_text("original\n")
        self.assert_success(env_overrides=self.CODEX_ENV)
        backup = self.get_backup()

        role.write_text("my edit\n")
        result = self.run_setup("--rollback", backup)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((backup / ".rolled-back").exists())
        self.assertEqual(role.read_text(), "my edit\n")

        retained_edit = self.home / "retained-edit.toml"
        role.rename(retained_edit)
        self.assert_success("--rollback", backup)
        self.assertEqual(role.read_text(), "original\n")
        self.assertEqual(retained_edit.read_text(), "my edit\n")
        self.assertTrue((backup / ".rolled-back").is_file())

    def test_term_after_success_returns_signal_status_after_recovery(self):
        env = self.install_shim("ln", f'{shutil.which("ln")} "$@" || exit $?\nkill -TERM "$PPID"\n')
        result = self.run_setup(env_overrides=env)
        self.assertEqual(result.returncode, 143, result.stderr)
        self.assertTrue((self.get_backup() / ".rolled-back").is_file())
        self.assertFalse((self.home / ".gemini/config/agents").is_symlink())

    def test_failed_auto_rollback_verification_remains_retryable(self):
        env = self.install_shim("ln", 'touch "$HOME/simulate-read-failure"\nexit 23\n')
        self.install_shim(
            "sha256sum",
            'if test -f "$HOME/simulate-read-failure"; then exit 1; fi\n'
            f'exec {shutil.which("sha256sum")} "$@"\n',
        )
        result = self.run_setup(env_overrides=env)
        self.assertEqual(result.returncode, 23, result.stderr)
        backup = self.get_backup()
        self.assertFalse((backup / ".rolled-back").exists())
        generated = self.checkout / "antigravity/.agents/rules/shared-standards.md"
        self.assertTrue(generated.is_file())
        self.assert_success("--rollback", backup)
        self.assertFalse(generated.exists())

    def test_progress_publish_failure_stops_without_marking_complete(self):
        self.assert_success(env_overrides=self.CODEX_ENV)
        backup = self.get_backup()
        env = self.install_shim(
            "mv",
            'for argument in "$@"; do\n'
            '    case "$argument" in */.rollback-done|*/.rolled-back) exit 28;; esac\n'
            'done\n'
            f'exec {shutil.which("mv")} "$@"\n',
        )
        failed = self.run_setup("--rollback", backup, env_overrides=env)
        self.assertNotEqual(failed.returncode, 0)
        self.assertFalse((backup / ".rolled-back").exists())
        self.assertTrue((self.home / ".codex/AGENTS.md").is_symlink())
        self.assert_success("--rollback", backup)
        self.assertTrue((backup / ".rolled-back").is_file())

    def test_missing_original_and_destination_keep_restore_pending(self):
        role = self.home / ".codex/agents/reviewer.toml"
        role.parent.mkdir(parents=True)
        role.write_text("original role\n")
        self.assert_success(env_overrides=self.CODEX_ENV)
        backup = self.get_backup()
        original = next((backup / "items").glob("*_reviewer.toml"))
        saved = self.home / "saved-original"
        original.rename(saved)
        failed = self.run_setup("--rollback", backup)
        self.assertNotEqual(failed.returncode, 0)
        self.assertFalse((backup / ".rolled-back").exists())
        saved.rename(original)
        self.assert_success("--rollback", backup)
        self.assertEqual(role.read_text(), "original role\n")
