"""Tests for modernized claude/ configuration, statusline, catalog hooks, and privacy."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from claude_hook_fixture import CLAUDE_DIR, ClaudeHookTestCase, REPO_ROOT

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
FORBIDDEN_LOCAL_PATTERNS = (
    (re.compile(r"/home/[a-zA-Z0-9._-]+"), "/home/<user> path"),
    (re.compile(r"\bAurora\s+DX\b", re.IGNORECASE), "Aurora DX"),
    (re.compile(r"\bWSL2\b", re.IGNORECASE), "WSL2"),
    (re.compile(r"\bDistrobox\b", re.IGNORECASE), "Distrobox"),
    (re.compile(r"\b1Password\b", re.IGNORECASE), "1Password"),
    (re.compile(r"op://"), "op:// secret ref"),
    (re.compile(r"\bself-hosted\s+GitLab\b", re.IGNORECASE), "self-hosted GitLab"),
    (re.compile(r"\bglab\b"), "glab CLI"),
)


class TestClaudeConfig(ClaudeHookTestCase):
    def test_settings_json_schema_sandbox_and_deny_rules(self):
        settings_path = CLAUDE_DIR / "settings.json"
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)

        self.assertEqual(data.get("attribution"), {"commit": "", "pr": ""})
        self.assertNotIn("skipDangerousModePermissionPrompt", data)

        sandbox = data.get("sandbox")
        self.assertIsInstance(sandbox, dict)
        self.assertIs(sandbox.get("enabled"), True)

        deny = set(data.get("permissions", {}).get("deny", []))
        expected_denies = {
            "Read(.env)",
            "Read(.env.*)",
            "Read(~/.ssh/**)",
            "Read(~/.aws/**)",
            "Read(~/.gnupg/**)",
            "Read(~/.config/gh/**)",
            "Read(~/.git-credentials)",
            "Read(~/.docker/**)",
            "Read(~/.kube/**)",
            "Edit(~/.claude/settings.json)",
            "Write(~/.claude/settings.json)",
            "Edit(./.claude/settings.json)",
            "Write(./.claude/settings.json)",
            "Edit(./.claude/settings.local.json)",
            "Write(./.claude/settings.local.json)",
            "Edit(~/.claude/hooks/**)",
            "Write(~/.claude/hooks/**)",
            "Edit(./.claude/hooks/**)",
            "Write(./.claude/hooks/**)",
        }
        self.assertTrue(expected_denies.issubset(deny), f"Missing denies: {expected_denies - deny}")

        hooks = data.get("hooks", {})
        self.assertNotIn("Stop", hooks)
        serialized = json.dumps(hooks)
        self.assertNotIn("claude-haiku-4-5-20251001", serialized)

        for event_entries in hooks.values():
            for entry in event_entries:
                for hook in entry.get("hooks", []):
                    cmd = hook.get("command", "")
                    self.assertTrue(
                        cmd.startswith("$HOME/.claude/hooks/"),
                        f"Expected $HOME/.claude/hooks/ path, got: {cmd}",
                    )
                    script_rel = cmd.removeprefix("$HOME/.claude/")
                    self.assertTrue((CLAUDE_DIR / script_rel).is_file(), f"Missing hook: {script_rel}")

        statusline = data.get("statusLine", {})
        self.assertEqual(statusline.get("command"), "bash $HOME/.claude/statusline-command.sh")
        self.assertTrue((CLAUDE_DIR / "statusline-command.sh").is_file())

    def test_removed_redundant_and_legacy_files(self):
        removed = (
            CLAUDE_DIR / ".claude/commands/ship.md",
            CLAUDE_DIR / "LICENSE",
            CLAUDE_DIR / ".gitignore",
            CLAUDE_DIR / "CHANGELOG.md",
            CLAUDE_DIR / "agents/.gitkeep",
            CLAUDE_DIR / "skills/.gitkeep",
        )
        for path in removed:
            self.assertFalse(path.exists(), f"Redundant/legacy file still present: {path}")

    def test_statusline_home_shortening(self):
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        script = CLAUDE_DIR / "statusline-command.sh"
        with tempfile.TemporaryDirectory() as tmp_home:
            home = Path(tmp_home) / "userhome"
            home.mkdir()
            cases = (
                (str(home), "~"),
                (str(home / "sub"), "~/sub"),
                (f"{home}-backup", f"{home}-backup"),
            )
            for cwd_val, expected in cases:
                with self.subTest(cwd=cwd_val):
                    proc = subprocess.run(
                        ["bash", str(script)],
                        input=json.dumps({"workspace": {"current_dir": cwd_val}}),
                        env={"HOME": str(home), "PATH": self.safe_path},
                        text=True,
                        capture_output=True,
                        timeout=10,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    plain = ANSI_RE.sub("", proc.stdout).strip()
                    self.assertEqual(plain, expected)

    def test_statusline_rejects_arithmetic_injection_and_non_numeric_fields(self):
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        script = CLAUDE_DIR / "statusline-command.sh"
        with tempfile.TemporaryDirectory() as tmp:
            canary = Path(tmp) / "pwned"
            payload = {
                "workspace": {"current_dir": "/tmp/ws"},
                "context_window": {"remaining_percentage": "not-a-num"},
                "cost": {
                    "total_cost_usd": "NaN!",
                    "total_lines_added": "1+1",
                    "total_lines_removed": "bad",
                    "total_duration_ms": f"a[$(touch {canary})]",
                },
                "rate_limits": {"five_hour": {"used_percentage": "oops"}},
            }
            proc = subprocess.run(
                ["bash", str(script)],
                input=json.dumps(payload),
                env={"HOME": tmp, "PATH": self.safe_path},
                text=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, "")
            self.assertFalse(canary.exists(), "statusline-command.sh executed injected expression")

            # Leading-zero duration_ms must be parsed as base-10, not octal.
            octal_proc = subprocess.run(
                ["bash", str(script)],
                input=json.dumps({"workspace": {"current_dir": "/tmp/ws"}, "cost": {"total_duration_ms": "08000"}}),
                env={"HOME": tmp, "PATH": self.safe_path},
                text=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(octal_proc.returncode, 0, octal_proc.stderr)
            self.assertEqual(octal_proc.stderr, "")
            self.assertIn("0m", ANSI_RE.sub("", octal_proc.stdout))

    def test_catalog_hooks_handle_unset_tmux_and_relative_paths(self):
        tmux_script = CLAUDE_DIR / "catalog/hooks/tmux-reminder.sh"
        env_no_tmux = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": self.safe_path}
        tmux_proc = subprocess.run(
            ["bash", str(tmux_script)],
            input=json.dumps({"tool_input": {"command": "pytest"}}),
            env=env_no_tmux,
            text=True,
            capture_output=True,
            timeout=5,
        )
        self.assertEqual(tmux_proc.returncode, 0, tmux_proc.stderr)
        self.assertIn("tmux", tmux_proc.stderr.lower())

        fmt_script = CLAUDE_DIR / "catalog/hooks/post-edit-format.sh"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "foo.ts"
            target.write_text("const value = 1;\n", encoding="utf-8")
            fmt_proc = subprocess.run(
                ["bash", str(fmt_script)],
                cwd=tmp,
                input=json.dumps({"tool_input": {"file_path": "foo.ts"}}),
                env=env_no_tmux,
                text=True,
                capture_output=True,
                timeout=5,
            )
            self.assertEqual(fmt_proc.returncode, 0, fmt_proc.stderr)

    def test_privacy_and_markdown_link_and_fence_hygiene(self):
        targets = sorted(path for path in CLAUDE_DIR.rglob("*") if path.is_file())
        targets.extend([REPO_ROOT / "README.md", REPO_ROOT / "harnesses.env.example"])

        for path in targets:
            text = path.read_text(encoding="utf-8", errors="replace")
            for pattern, label in FORBIDDEN_LOCAL_PATTERNS:
                with self.subTest(file=path, pattern=label):
                    self.assertIsNone(
                        pattern.search(text),
                        f"Found {label} in {path.relative_to(REPO_ROOT)}",
                    )

            if path.suffix == ".md":
                in_fence = False
                for lineno, line in enumerate(text.splitlines(), start=1):
                    stripped = line.lstrip()
                    if stripped.startswith("```"):
                        in_fence = not in_fence
                        continue
                    if in_fence:
                        continue
                    for match in LINK_RE.finditer(line):
                        target = match.group(1).strip()
                        if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                            continue
                        target_path = target.split("#", 1)[0]
                        if not target_path:
                            continue
                        resolved = (path.parent / target_path).resolve()
                        self.assertTrue(
                            resolved.exists(),
                            f"Broken relative link in {path.relative_to(REPO_ROOT)}:{lineno}: {target}",
                        )
                self.assertFalse(
                    in_fence,
                    f"Unclosed code fence in {path.relative_to(REPO_ROOT)}",
                )


if __name__ == "__main__":
    unittest.main()
