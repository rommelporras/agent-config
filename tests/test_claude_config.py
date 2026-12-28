"""Tests for modernized claude/ configuration, hooks, statusline, and privacy."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
CLAUDE_DIR = REPO_ROOT / "claude"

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


def safe_path_without(*excluded_bins):
    dirs = []
    for entry in os.environ.get("PATH", "").split(":"):
        if not entry:
            continue
        if any(os.path.exists(os.path.join(entry, b)) for b in ("agy", *excluded_bins)):
            continue
        dirs.append(entry)
    return ":".join(dirs)


def build_filtered_bin_dir(target_dir: Path, exclude=("jq", "agy")) -> str:
    seen = set()
    for entry in os.environ.get("PATH", "").split(":"):
        if not entry or not os.path.isdir(entry):
            continue
        for item in os.scandir(entry):
            if item.name in exclude or item.name in seen:
                continue
            try:
                if item.is_file() and os.access(item.path, os.X_OK):
                    (target_dir / item.name).symlink_to(item.path)
                    seen.add(item.name)
            except OSError:
                continue
    return str(target_dir)


class TestClaudeConfig(unittest.TestCase):
    def setUp(self):
        self.safe_path = safe_path_without()

    def run_hook(self, script_name: str, payload: dict, path_override=None):
        script = CLAUDE_DIR / "hooks" / script_name
        env = {
            "HOME": os.environ.get("HOME", "/tmp"),
            "PATH": path_override if path_override is not None else self.safe_path,
        }
        return subprocess.run(
            ["bash", str(script)],
            input=json.dumps(payload),
            env=env,
            text=True,
            capture_output=True,
            timeout=10,
        )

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

    def test_protect_sensitive_hook(self):
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        allowed = (
            ".env.example",
            ".env.template",
            "harnesses.env.example",
            "src/foo.env.ts",
            "README.md",
        )
        for path in allowed:
            with self.subTest(allowed=path):
                res = self.run_hook("protect-sensitive.sh", {"tool_input": {"file_path": path}})
                self.assertEqual(res.returncode, 0, res.stderr)

        blocked = (
            ".env",
            ".env.local",
            "dir/.env.production",
            "certs/server.pem",
            "/tmp/id_rsa",
            "/tmp/id_ed25519",
            "config/credentials.json",
        )
        for path in blocked:
            with self.subTest(blocked=path):
                res = self.run_hook("protect-sensitive.sh", {"tool_input": {"file_path": path}})
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            no_jq_path = build_filtered_bin_dir(Path(tmp))
            res = self.run_hook(
                "protect-sensitive.sh",
                {"tool_input": {"file_path": "README.md"}},
                path_override=no_jq_path,
            )
            self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

    def test_scan_secrets_hook(self):
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        clean = self.run_hook(
            "scan-secrets.sh",
            {"tool_input": {"file_path": "app.py", "content": "TOKEN_NAME = os.environ['MY_TOKEN']\n"}},
        )
        self.assertEqual(clean.returncode, 0, clean.stderr)

        secrets = (
            "-----BEGIN RSA PRIVATE KEY-----\nMIIE...\n",
            "aws_key = 'AKIA1234567890ABCDEF'",
            "sts_key = 'ASIA1234567890ABCDEF'",
            "gh_tok = 'ghp_" + ("a" * 36) + "'",
            "gl_tok = 'glpat-" + ("b" * 20) + "'",
            "ant_tok = 'sk-ant-api03-" + ("c" * 80) + "'",
            "oai_tok = 'sk-proj-" + ("d" * 40) + "'",
        )
        for sample in secrets:
            with self.subTest(sample=sample[:24]):
                res = self.run_hook(
                    "scan-secrets.sh",
                    {"tool_input": {"file_path": "constants.py", "content": sample}},
                )
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            no_jq_path = build_filtered_bin_dir(Path(tmp))
            res = self.run_hook(
                "scan-secrets.sh",
                {"tool_input": {"file_path": "app.py", "content": "ok\n"}},
                path_override=no_jq_path,
            )
            self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

    def test_bash_write_protect_hook(self):
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        for cmd in ("rm -rf /tmp/build", "rm -rf /tmp/safe", "git status", "echo hi > .env.example"):
            with self.subTest(allowed=cmd):
                res = self.run_hook("bash-write-protect.sh", {"tool_input": {"command": cmd}})
                self.assertEqual(res.returncode, 0, res.stderr)

        blocked = (
            "rm -rf /",
            "rm -rf /*",
            "/bin/rm -rf /",
            "sudo rm -rf /",
            "env rm -rf /",
            "command rm -rf /",
            "nice -n10 rm -rf /",
            "nice -10 rm -rf /",
            "nice --adjustment=10 rm -rf /",
            "nice --adjustment 10 rm -rf /",
            "rm -rf /tmp/..",
            "rm -rf /tmp/../",
            "rm -rf /var/tmp/../..",
            "rm -rf $HOME/sub/..",
            "rm -rf ~/sub/..",
            "chmod -R 777 /tmp/..",
            "rm -rf ${HOME}",
            "rm -rf ${HOME}/*",
            "echo a > ${HOME}/.env",
            "tee ${HOME}/.env",
            "echo x | tee ok .env",
            "git push",
            "git -C repo push",
        )
        for cmd in blocked:
            with self.subTest(blocked=cmd):
                res = self.run_hook("bash-write-protect.sh", {"tool_input": {"command": cmd}})
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            no_jq_path = build_filtered_bin_dir(Path(tmp))
            res = self.run_hook(
                "bash-write-protect.sh",
                {"tool_input": {"command": "git status"}},
                path_override=no_jq_path,
            )
            self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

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
                    res = subprocess.run(
                        ["bash", str(script)],
                        input=json.dumps({"workspace": {"current_dir": cwd_val}}),
                        env={"HOME": str(home), "PATH": self.safe_path},
                        text=True,
                        capture_output=True,
                        timeout=10,
                    )
                    self.assertEqual(res.returncode, 0, res.stderr)
                    plain = ANSI_RE.sub("", res.stdout).strip()
                    self.assertEqual(plain, expected)

    def test_privacy_and_markdown_link_and_fence_hygiene(self):
        targets = sorted(p for p in CLAUDE_DIR.rglob("*") if p.is_file())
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
                        if (
                            not target
                            or target.startswith(("http://", "https://", "mailto:", "#"))
                        ):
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
