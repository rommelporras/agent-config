"""Regression coverage for root installer source selection."""

import shutil
import subprocess
from typing import ClassVar

from test_codex_setup import REPO_ROOT, InstallerFixture


class SetupInputTests(InstallerFixture):
    CODEX_ENV: ClassVar[dict[str, str]] = {"ACTIVE_HARNESSES": "antigravity,codex"}

    def test_absent_generated_configs_preserve_existing_destinations(self):
        config_dir = self.home / ".gemini/config"
        config_dir.mkdir(parents=True, exist_ok=True)
        for source, destination in [
            ("global-hooks.json", "hooks.json"),
            ("mcp_config.json", "mcp_config.json"),
        ]:
            (self.checkout / "antigravity/.local" / source).unlink()
            (config_dir / destination).write_bytes(b"existing user settings\n")

        for args in [("--dry-run",), ()]:
            self.assert_success(*args, env_overrides=self.CODEX_ENV)
            for destination in ["hooks.json", "mcp_config.json"]:
                path = config_dir / destination
                self.assertFalse(path.is_symlink())
                self.assertEqual(path.read_bytes(), b"existing user settings\n")
        self.assertTrue((self.home / ".codex/AGENTS.md").is_file())

    def test_present_generated_config_is_linked_independently(self):
        local_dir = self.checkout / "antigravity/.local"
        (local_dir / "mcp_config.json").unlink()
        self.assert_success()
        destination = self.home / ".gemini/config/hooks.json"
        self.assertEqual(destination.readlink(), local_dir / "global-hooks.json")
        self.assertFalse((destination.parent / "mcp_config.json").is_symlink())

    def test_invalid_generated_source_fails_preflight(self):
        generated = self.checkout / "antigravity/.local/global-hooks.json"
        generated.unlink()
        for kind in ["dangling symlink", "directory"]:
            with self.subTest(kind=kind):
                if kind == "directory":
                    generated.mkdir()
                else:
                    generated.symlink_to("missing")
                for args in [("--dry-run",), ()]:
                    result = self.run_setup(*args)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(str(generated), result.stderr)
                    self.assertEqual(list(self.home.iterdir()), [])
                if generated.is_symlink():
                    generated.unlink()

    def test_forbidden_destination_uses_current_home(self):
        forbidden = self.home / ".kiro"
        forbidden.mkdir()
        (self.home / ".agents").symlink_to(forbidden, target_is_directory=True)
        for args in [("--dry-run",), ()]:
            result = self.run_setup(*args, env_overrides=self.CODEX_ENV)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("forbidden path", result.stdout + result.stderr)
            self.assertEqual(list(forbidden.iterdir()), [])

    def test_directory_at_copy_source_fails_preflight(self):
        role = self.checkout / "codex/agents/reviewer.toml"
        role.unlink()
        role.mkdir()
        for args in [("--dry-run",), ("--check",), ()]:
            result = self.run_setup(*args, env_overrides=self.CODEX_ENV)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(str(role), result.stderr)
            self.assertEqual(list(self.home.iterdir()), [])

    def test_antigravity_setup_monorepo_guard_and_materialize_only(self):
        shutil.copytree(REPO_ROOT / "antigravity", self.checkout / "antigravity", dirs_exist_ok=True)
        agy_setup = self.checkout / "antigravity/setup.sh"
        env = {"HOME": str(self.home), "PATH": "/usr/local/bin:/usr/bin:/bin"}

        blocked = subprocess.run(
            [agy_setup], cwd=agy_setup.parent, env=env, text=True, capture_output=True, timeout=15
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("run ../setup.sh", blocked.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

        mat = subprocess.run(
            [agy_setup, "--materialize-only"],
            cwd=agy_setup.parent, env=env, text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(mat.returncode, 0, mat.stdout + mat.stderr)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertTrue((self.checkout / "antigravity/.local/mcp_config.json").is_file())

    def test_antigravity_setup_dry_run_blocked_inside_monorepo(self):
        shutil.copytree(REPO_ROOT / "antigravity", self.checkout / "antigravity", dirs_exist_ok=True)
        agy_setup = self.checkout / "antigravity/setup.sh"
        env = {"HOME": str(self.home), "PATH": "/usr/local/bin:/usr/bin:/bin"}

        blocked_dry = subprocess.run(
            [agy_setup, "--dry-run"], cwd=agy_setup.parent, env=env, text=True, capture_output=True, timeout=15
        )
        self.assertNotEqual(blocked_dry.returncode, 0)
        self.assertIn("run ../setup.sh", blocked_dry.stderr)

        mat_dry = subprocess.run(
            [agy_setup, "--dry-run", "--materialize-only"],
            cwd=agy_setup.parent, env=env, text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(mat_dry.returncode, 0, mat_dry.stdout + mat_dry.stderr)

    def test_forbidden_paths_env_does_not_expand_globs(self):
        # Create a sibling dir whose name would match '*' if unquoted word-splitting globbed.
        gemini_dir = self.home / ".gemini"
        gemini_dir.mkdir()
        (self.checkout / "codex_like").mkdir(exist_ok=True)
        # Passing a glob pattern matching everything in checkout must NOT forbid ~/.gemini unless literally matching.
        res = self.run_setup(
            "--dry-run",
            env_overrides={"TETHYS_FORBIDDEN_PATHS": str(self.home / ".gem*")},
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
