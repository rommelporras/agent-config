"""Installer validation, isolated install/idempotency, plugins, and Kiro zero-pollution tests."""

import json
import os
import shlex
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

from schemas import PROJECT_ROOT


class TestSetupAndZeroPollution(unittest.TestCase):
    """Verify setup.sh validation, isolated installation, idempotency, and zero pollution."""

    def test_setup_sh_syntax_help_dry_run_validate(self) -> None:
        for script_rel in (
            "setup.sh",
            "statusline/statusline.sh",
            "hooks/scripts/session_start.sh",
            "tests/run_tests.sh",
        ):
            res_syn = subprocess.run(["bash", "-n", str(PROJECT_ROOT / script_rel)], capture_output=True, text=True)
            self.assertEqual(res_syn.returncode, 0, f"bash -n failed for {script_rel}:\n{res_syn.stderr}")

        for py_rel in (
            "hooks/scripts/repo_map.py",
            "skills/retro/scripts/analyze_usage.py",
        ):
            py_path = PROJECT_ROOT / py_rel
            self.assertTrue(py_path.is_file(), f"Missing python helper: {py_rel}")
            self.assertTrue(bool(py_path.stat().st_mode & stat.S_IXUSR), f"Not executable: {py_rel}")

        setup = str(PROJECT_ROOT / "setup.sh")
        for flag in ("--help", "--validate"):
            res = subprocess.run([setup, flag], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"setup.sh {flag} failed:\n{res.stdout}\n{res.stderr}")
        mat_dry = subprocess.run([setup, "--dry-run", "--materialize-only"], capture_output=True, text=True)
        self.assertEqual(mat_dry.returncode, 0, f"setup.sh --dry-run --materialize-only failed:\n{mat_dry.stdout}\n{mat_dry.stderr}")
        bare_dry = subprocess.run([setup, "--dry-run"], capture_output=True, text=True)
        self.assertNotEqual(bare_dry.returncode, 0)
        self.assertIn("run ../setup.sh", bare_dry.stderr)
        empty_wd = subprocess.run([setup, "--work-dir="], capture_output=True, text=True)
        self.assertNotEqual(empty_wd.returncode, 0)

    def test_setup_sh_isolated_install_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            repo = tmp / "repo"
            home = tmp / "home"
            home.mkdir()

            ws_primary = tmp / "work primary"
            ws_space = tmp / "extra workspace"
            ws_missing = tmp / "does-not-exist"
            ws_primary.mkdir()
            ws_space.mkdir()

            # Copy only tracked template files/dirs (never .env.local or .local/)
            for subdir in ("settings", "mcp", "hooks", "statusline", "skills", "scripts"):
                shutil.copytree(PROJECT_ROOT / subdir, repo / subdir)
            shutil.copytree(PROJECT_ROOT / ".agents" / "rules", repo / ".agents" / "rules")
            shutil.copytree(PROJECT_ROOT / ".agents" / "agents", repo / ".agents" / "agents")
            for root_file in ("setup.sh", ".env.example"):
                shutil.copy2(PROJECT_ROOT / root_file, repo / root_file)

            (repo / ".env.local").write_text(
                f'AGY_PRIMARY_WORKSPACE="/tmp/stale-env-ws"\n'
                f'AGY_EXTRA_TRUSTED_WORKSPACES="{ws_space}:{ws_missing}"\n',
                encoding="utf-8",
            )

            env = {"HOME": str(home), "PATH": os.environ["PATH"]}
            setup_bin = str(repo / "setup.sh")

            # 1. --dry-run --work-dir must keep the CLI flag workspace over .env.local and leave disk untouched
            dry = subprocess.run(
                [setup_bin, "--dry-run", "--work-dir", str(ws_primary)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(dry.returncode, 0, f"{dry.stdout}\n{dry.stderr}")
            self.assertIn(str(ws_primary.resolve()), dry.stdout)
            self.assertFalse((repo / ".local").exists())
            self.assertFalse((home / ".gemini").exists())

            # 2. Seed stale workspace hook artifact and pre-existing .bak conflicts
            (repo / ".local").mkdir()
            (repo / ".local" / "hooks.json").write_text("{}\n", encoding="utf-8")
            (repo / ".agents" / "hooks.json").symlink_to(repo / ".local" / "hooks.json")

            (home / ".gemini" / "antigravity-cli").mkdir(parents=True)
            (home / ".gemini" / "antigravity-cli" / "settings.json").write_text('{"old": 1}', encoding="utf-8")
            (home / ".gemini" / "antigravity-cli" / "settings.json.bak").write_text('{"older": 0}', encoding="utf-8")
            (home / ".gemini" / "config" / "skills").mkdir(parents=True)
            (home / ".gemini" / "config" / "skills" / "keep.txt").write_text("hi", encoding="utf-8")
            (home / ".gemini" / "config" / "skills.bak").mkdir(parents=True)

            # 3. Real install
            inst = subprocess.run(
                [setup_bin, "--work-dir", str(ws_primary)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(inst.returncode, 0, f"{inst.stdout}\n{inst.stderr}")

            self.assertFalse((repo / ".agents" / "hooks.json").exists())
            self.assertFalse((repo / ".agents" / "hooks.json").is_symlink())
            self.assertFalse((repo / ".local" / "hooks.json").exists())

            expected_links = {
                home / ".gemini" / "antigravity-cli" / "settings.json": repo / ".local" / "settings.json",
                home / ".gemini" / "config" / "mcp_config.json": repo / ".local" / "mcp_config.json",
                home / ".gemini" / "config" / "hooks.json": repo / ".local" / "global-hooks.json",
                home / ".gemini" / "config" / "skills": repo / "skills",
                home / ".gemini" / "config" / "rules": repo / ".agents" / "rules",
                home / ".gemini" / "config" / "agents": repo / ".agents" / "agents",
                repo / ".agents" / "mcp_config.json": repo / ".local" / "mcp_config.json",
            }
            for target, source in expected_links.items():
                self.assertTrue(target.is_symlink(), f"Expected symlink: {target}")
                self.assertEqual(os.readlink(target), str(source))

            # Verify existing .bak files/dirs were preserved without clobbering or directory nesting
            self.assertEqual((home / ".gemini" / "antigravity-cli" / "settings.json.bak").read_text(encoding="utf-8"), '{"older": 0}')
            stamped_settings_baks = list((home / ".gemini" / "antigravity-cli").glob("settings.json.bak.*"))
            self.assertEqual(len(stamped_settings_baks), 1)
            self.assertEqual(stamped_settings_baks[0].read_text(encoding="utf-8"), '{"old": 1}')

            self.assertFalse((home / ".gemini" / "config" / "skills.bak" / "skills").exists())
            stamped_skill_baks = list((home / ".gemini" / "config").glob("skills.bak.*"))
            self.assertEqual(len(stamped_skill_baks), 1)
            self.assertTrue((stamped_skill_baks[0] / "keep.txt").is_file())

            # Verify materialized JSON contents
            mat_settings = json.loads((repo / ".local" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(
                mat_settings["statusLine"]["command"],
                str((repo / "statusline" / "statusline.sh").resolve()),
            )
            for ws in (repo, ws_primary, ws_space, ws_missing):
                self.assertIn(str(ws.resolve()), mat_settings["trustedWorkspaces"])

            mat_mcp = json.loads((repo / ".local" / "mcp_config.json").read_text(encoding="utf-8"))
            mcp_args = mat_mcp["mcpServers"]["filesystem"]["args"]
            self.assertIn(str(repo.resolve()), mcp_args)
            self.assertIn(str(ws_primary.resolve()), mcp_args)
            self.assertIn(str(ws_space.resolve()), mcp_args)
            self.assertNotIn(str(ws_missing.resolve()), mcp_args)

            mat_hooks = json.loads((repo / ".local" / "global-hooks.json").read_text(encoding="utf-8"))
            self.assertEqual(
                mat_hooks["session-validator"]["SessionStart"][0]["command"],
                str((repo / "hooks" / "scripts" / "session_start.sh").resolve()),
            )

            # Verify .env.local recorded shell-quoted ws_primary and kept AGY_EXTRA_TRUSTED_WORKSPACES
            env_text = (repo / ".env.local").read_text(encoding="utf-8")
            self.assertIn(f"AGY_PRIMARY_WORKSPACE={shlex.quote(str(ws_primary.resolve()))}", env_text)
            self.assertIn("AGY_EXTRA_TRUSTED_WORKSPACES=", env_text)

            # 4. Second run without --work-dir must source .env.local cleanly and remain idempotent
            again = subprocess.run([setup_bin], env=env, capture_output=True, text=True)
            self.assertEqual(again.returncode, 0, f"{again.stdout}\n{again.stderr}")
            self.assertIn("[OK] Already linked:", again.stdout)
            mat_settings_2 = json.loads((repo / ".local" / "settings.json").read_text(encoding="utf-8"))
            self.assertIn(str(ws_primary.resolve()), mat_settings_2["trustedWorkspaces"])
            self.assertIn(str(ws_space.resolve()), mat_settings_2["trustedWorkspaces"])

    def test_setup_sh_plugins_install_and_idempotent_update(self) -> None:
        if not shutil.which("git"):
            self.skipTest("git binary not on PATH")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            repo = tmp / "repo"
            home = tmp / "home"
            home.mkdir()

            for subdir in ("settings", "mcp", "hooks", "statusline", "skills", "scripts"):
                shutil.copytree(PROJECT_ROOT / subdir, repo / subdir)
            shutil.copytree(PROJECT_ROOT / ".agents" / "rules", repo / ".agents" / "rules")
            shutil.copytree(PROJECT_ROOT / ".agents" / "agents", repo / ".agents" / "agents")
            for root_file in ("setup.sh", ".env.example"):
                shutil.copy2(PROJECT_ROOT / root_file, repo / root_file)

            git_cfg = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com"]

            # 1. Native AGY plugin repo (has root plugin.json + skills/)
            native_src = tmp / "native_plugin"
            (native_src / "skills" / "hello").mkdir(parents=True)
            (native_src / "plugin.json").write_text('{"name": "native-plug"}\n', encoding="utf-8")
            (native_src / "skills" / "hello" / "SKILL.md").write_text(
                "---\nname: hello\ndescription: Hello test skill.\n---\n\n# Hello\n", encoding="utf-8"
            )
            subprocess.run(["git", "init", "-q"], cwd=native_src, check=True)
            subprocess.run(["git", "add", "-A"], cwd=native_src, check=True)
            subprocess.run([*git_cfg, "commit", "-q", "-m", "init native"], cwd=native_src, check=True)

            # 2. Claude-layout plugin repo (.claude/skills/ without root plugin.json)
            claude_src = tmp / "claude_plugin"
            (claude_src / ".claude" / "skills" / "ui-ux-pro-max").mkdir(parents=True)
            (claude_src / ".claude" / "skills" / "ui-ux-pro-max" / "SKILL.md").write_text(
                "---\nname: ui-ux-pro-max\ndescription: UI/UX test skill.\n---\n\n# UI/UX\n", encoding="utf-8"
            )
            subprocess.run(["git", "init", "-q"], cwd=claude_src, check=True)
            subprocess.run(["git", "add", "-A"], cwd=claude_src, check=True)
            subprocess.run([*git_cfg, "commit", "-q", "-m", "init claude"], cwd=claude_src, check=True)

            plugins_env = (
                f"native-plug|{native_src}|Native test plugin\n"
                f"ui-ux-pro-max|{claude_src}|Claude-layout test plugin"
            )
            env = {"HOME": str(home), "PATH": os.environ["PATH"], "AGY_PLUGINS": plugins_env}
            setup_bin = str(repo / "setup.sh")

            # Dry-run must not create plugins dir
            dry = subprocess.run([setup_bin, "--dry-run", "--plugins"], env=env, capture_output=True, text=True)
            self.assertEqual(dry.returncode, 0, f"{dry.stdout}\n{dry.stderr}")
            self.assertIn("[DRY-RUN] Sync plugin:", dry.stdout)
            self.assertFalse((home / ".gemini" / "config" / "plugins").exists())

            # Real install
            inst = subprocess.run([setup_bin, "--plugins"], env=env, capture_output=True, text=True)
            self.assertEqual(inst.returncode, 0, f"{inst.stdout}\n{inst.stderr}")

            plugins_dir = home / ".gemini" / "config" / "plugins"
            native_dst = plugins_dir / "native-plug"
            claude_dst = plugins_dir / "ui-ux-pro-max"
            self.assertEqual(json.loads((native_dst / "plugin.json").read_text(encoding="utf-8"))["name"], "native-plug")

            self.assertTrue((claude_dst / "plugin.json").is_file())
            claude_meta = json.loads((claude_dst / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(claude_meta["name"], "ui-ux-pro-max")
            self.assertEqual(claude_meta["description"], "Claude-layout test plugin")
            self.assertTrue((claude_dst / "skills").is_symlink())
            self.assertEqual(os.readlink(claude_dst / "skills"), ".claude/skills")
            self.assertTrue((claude_dst / "skills" / "ui-ux-pro-max" / "SKILL.md").is_file())

            exclude_text = (claude_dst / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertIn("/skills\n", exclude_text)
            self.assertIn("/plugin.json\n", exclude_text)

            # Upstream commit + idempotent update via git pull --ff-only
            (claude_src / "README.md").write_text("# Updated\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=claude_src, check=True)
            subprocess.run([*git_cfg, "commit", "-q", "-m", "update"], cwd=claude_src, check=True)

            upd = subprocess.run([setup_bin, "--plugins"], env=env, capture_output=True, text=True)
            self.assertEqual(upd.returncode, 0, f"{upd.stdout}\n{upd.stderr}")
            self.assertTrue((claude_dst / "README.md").is_file())

    def test_zero_pollution_in_kiro_config(self) -> None:
        def snapshot_tree(root: Path) -> dict[str, tuple[str, Any]]:
            snap: dict[str, tuple[str, Any]] = {}
            for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
                dirnames.sort()
                filenames.sort()
                cur = Path(dirpath)
                rel_dir = cur.relative_to(root).as_posix()
                snap[rel_dir] = ("dir", None)
                for name in dirnames:
                    entry = cur / name
                    if entry.is_symlink():
                        snap[entry.relative_to(root).as_posix()] = ("symlink", os.readlink(entry))
                for name in filenames:
                    entry = cur / name
                    rel = entry.relative_to(root).as_posix()
                    if entry.is_symlink():
                        snap[rel] = ("symlink", os.readlink(entry))
                    else:
                        snap[rel] = ("file", entry.read_bytes())
            return snap

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            repo = tmp / "repo"
            home = tmp / "home"
            ws = tmp / "workspace"
            kiro_root = home / ".config" / "kiro"
            ws.mkdir()
            (kiro_root / "steering").mkdir(parents=True)
            (kiro_root / "settings").mkdir(parents=True)
            (kiro_root / "links").mkdir(parents=True)

            # Seed user-owned convention, steering, settings, and symlink entries inside temp Kiro root
            (kiro_root / "AGENTS.md").write_text("# User Kiro conventions\n", encoding="utf-8")
            (kiro_root / "steering" / "custom.md").write_text("# Custom steering\n", encoding="utf-8")
            (kiro_root / "settings" / "cli.json").write_text('{"theme":"dark"}\n', encoding="utf-8")
            (kiro_root / "settings" / "mcp_config.json").write_text("{}\n", encoding="utf-8")
            (kiro_root / "links" / "custom-steering.md").symlink_to(kiro_root / "steering" / "custom.md")

            for subdir in ("settings", "mcp", "hooks", "statusline", "skills", "scripts"):
                shutil.copytree(PROJECT_ROOT / subdir, repo / subdir)
            shutil.copytree(PROJECT_ROOT / ".agents" / "rules", repo / ".agents" / "rules")
            shutil.copytree(PROJECT_ROOT / ".agents" / "agents", repo / ".agents" / "agents")
            for root_file in ("setup.sh", ".env.example"):
                shutil.copy2(PROJECT_ROOT / root_file, repo / root_file)

            before = snapshot_tree(kiro_root)
            env = {
                **os.environ,
                "HOME": str(home),
                "KIRO_CONFIG_ROOT": str(kiro_root),
                "AGY_EXTRA_TRUSTED_WORKSPACES": "",
            }
            inst = subprocess.run(
                [str(repo / "setup.sh"), "--work-dir", str(ws)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(inst.returncode, 0, f"{inst.stdout}\n{inst.stderr}")
            self.assertTrue((home / ".gemini" / "antigravity-cli" / "settings.json").is_symlink())

            after = snapshot_tree(kiro_root)
            self.assertEqual(after, before, "setup.sh mutated or polluted the Kiro config root")


if __name__ == "__main__":
    unittest.main()
