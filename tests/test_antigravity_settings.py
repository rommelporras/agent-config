"""Regression coverage for Antigravity settings.json key-level sync in root setup.sh."""

import json
import os
import stat
from test_codex_setup import InstallerFixture


SAMPLE_TEMPLATE = {
    "model": "Orchestrator (Neon)",
    "agentMode": "auto",
    "enableTerminalSandbox": True,
    "permissions": {
        "allow": ["command(ls)", "command(go test *)"],
    },
    "statusLine": {
        "type": "command",
        "command": "./statusline/statusline.sh",
        "enabled": True,
    },
    "trustedWorkspaces": [],
}


class AntigravitySettingsTests(InstallerFixture):
    def setUp(self):
        super().setUp()
        settings_dir = self.checkout / "antigravity/settings"
        settings_dir.mkdir(parents=True, exist_ok=True)
        (settings_dir / "settings.json").write_text(
            json.dumps(SAMPLE_TEMPLATE, indent=2) + "\n", encoding="utf-8"
        )
        statusline_dir = self.checkout / "antigravity/statusline"
        statusline_dir.mkdir(parents=True, exist_ok=True)
        (statusline_dir / "statusline.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
        self.live_settings = self.home / ".gemini/antigravity-cli/settings.json"
        self.expected_statusline = str(statusline_dir / "statusline.sh")

    def test_fresh_home_seeds_settings_with_resolved_statusline_and_converges(self):
        dry = self.assert_success("--dry-run")
        self.assertIn("NEEDS_SETTINGS_SYNC", dry)
        self.assertFalse(self.live_settings.exists())

        self.assert_success()
        self.assertTrue(self.live_settings.is_file())
        self.assertFalse(self.live_settings.is_symlink())
        self.assertEqual(stat.S_IMODE(self.live_settings.stat().st_mode), 0o600)

        data = json.loads(self.live_settings.read_text(encoding="utf-8"))
        self.assertEqual(data["statusLine"]["command"], self.expected_statusline)
        self.assertEqual(data["permissions"], SAMPLE_TEMPLATE["permissions"])
        self.assertTrue(data["enableTerminalSandbox"])

        self.assertEqual(self.run_setup("--check").returncode, 0)
        self.assertIn("Already converged", self.assert_success())

    def test_preserves_runtime_keys_updates_repo_keys_and_rolls_back(self):
        self.live_settings.parent.mkdir(parents=True, exist_ok=True)
        original_data = {
            "enableTerminalSandbox": False,
            "model": "Gemini 4 Hydrogen (Medium)",
            "orchestrator": {"planner": "Gemini 4 Neon (Medium)"},
            "permissions": {"allow": ["command(ls)"]},
            "statusLine": {
                "type": "command",
                "command": "/opt/old/antigravity-config/statusline/statusline.sh",
                "enabled": True,
            },
            "trustedWorkspaces": ["/tmp/work"],
            "customRuntimeFlag": "keep-me",
        }
        original_text = json.dumps(original_data, indent=2) + "\n"
        self.live_settings.write_text(original_text, encoding="utf-8")

        check = self.run_setup("--check")
        self.assertEqual(check.returncode, 2, check.stdout + check.stderr)

        self.assert_success("--dry-run")
        self.assertEqual(self.live_settings.read_text(encoding="utf-8"), original_text)

        self.assert_success()
        updated = json.loads(self.live_settings.read_text(encoding="utf-8"))
        self.assertEqual(updated["model"], "Gemini 4 Hydrogen (Medium)")
        self.assertEqual(updated["orchestrator"], {"planner": "Gemini 4 Neon (Medium)"})
        self.assertEqual(updated["trustedWorkspaces"], ["/tmp/work"])
        self.assertEqual(updated["customRuntimeFlag"], "keep-me")
        self.assertTrue(updated["enableTerminalSandbox"])
        self.assertEqual(updated["permissions"], SAMPLE_TEMPLATE["permissions"])
        self.assertEqual(updated["statusLine"]["command"], self.expected_statusline)

        backup = self.get_backup()
        self.assert_success("--rollback", str(backup))
        self.assertEqual(self.live_settings.read_text(encoding="utf-8"), original_text)

    def test_invalid_live_settings_json_fails_preflight_without_mutation(self):
        self.live_settings.parent.mkdir(parents=True, exist_ok=True)
        self.live_settings.write_text("{not valid json", encoding="utf-8")

        for args in [("--dry-run",), ("--check",), ()]:
            result = self.run_setup(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Invalid JSON", result.stderr)
            self.assertEqual(self.live_settings.read_text(encoding="utf-8"), "{not valid json")

    def test_symlink_at_live_settings_is_replaced_with_regular_file(self):
        self.live_settings.parent.mkdir(parents=True, exist_ok=True)
        target = self.home / "stale-settings.json"
        target.write_text(json.dumps({"model": "Custom Model"}) + "\n", encoding="utf-8")
        self.live_settings.symlink_to(target)

        self.assert_success()
        self.assertFalse(self.live_settings.is_symlink())
        self.assertTrue(self.live_settings.is_file())
        data = json.loads(self.live_settings.read_text(encoding="utf-8"))
        self.assertEqual(data["model"], "Custom Model")
        self.assertEqual(data["statusLine"]["command"], self.expected_statusline)

    def test_relative_symlink_at_live_settings_preserves_runtime_keys(self):
        self.live_settings.parent.mkdir(parents=True, exist_ok=True)
        target = self.live_settings.parent / "custom.json"
        target.write_text(
            json.dumps({"model": "Custom Model", "customKey": "keep"}) + "\n",
            encoding="utf-8",
        )
        self.live_settings.symlink_to("custom.json")

        self.assert_success()
        self.assertFalse(self.live_settings.is_symlink())
        data = json.loads(self.live_settings.read_text(encoding="utf-8"))
        self.assertEqual(data["model"], "Custom Model")
        self.assertEqual(data["customKey"], "keep")
        self.assertEqual(data["statusLine"]["command"], self.expected_statusline)

    def test_mode_only_drift_is_repaired_and_restored_on_rollback(self):
        self.assert_success()
        self.live_settings.chmod(0o644)

        check = self.run_setup("--check")
        self.assertEqual(check.returncode, 2, check.stdout + check.stderr)
        before_backups = set((self.home / ".agent-config-backup").glob("setup-*"))
        self.assert_success()
        self.assertEqual(stat.S_IMODE(self.live_settings.stat().st_mode), 0o600)

        after_backups = set((self.home / ".agent-config-backup").glob("setup-*"))
        new_backups = after_backups - before_backups
        self.assertEqual(len(new_backups), 1)
        self.assert_success("--rollback", str(next(iter(new_backups))))
        self.assertEqual(stat.S_IMODE(self.live_settings.stat().st_mode), 0o644)

    def test_non_dict_json_and_fifo_and_file_parent_fail_preflight(self):
        self.live_settings.parent.mkdir(parents=True, exist_ok=True)
        self.live_settings.write_text("[]\n", encoding="utf-8")
        res_arr = self.run_setup("--dry-run")
        self.assertNotEqual(res_arr.returncode, 0)
        self.assertIn("Invalid JSON object", res_arr.stderr)

        self.live_settings.unlink()
        os.mkfifo(self.live_settings)
        res_fifo = self.run_setup("--dry-run")
        self.assertNotEqual(res_fifo.returncode, 0)
        self.assertIn("CONFLICT", res_fifo.stderr)

        self.live_settings.unlink()
        self.live_settings.parent.rmdir()
        self.live_settings.parent.write_text("not a dir\n", encoding="utf-8")
        res_parent = self.run_setup("--dry-run")
        self.assertNotEqual(res_parent.returncode, 0)
        self.assertIn("CONFLICT", res_parent.stderr)
