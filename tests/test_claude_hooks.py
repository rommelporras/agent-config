"""Behavioral tests for Claude Code fail-closed PreToolUse security hooks."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from claude_hook_fixture import ClaudeHookTestCase, build_filtered_bin_dir


class TestClaudeHooks(ClaudeHookTestCase):
    """Verify protect-sensitive, scan-secrets, and bash-write-protect hooks."""

    def test_protect_sensitive_hook(self) -> None:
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
                hook_result = self.run_hook("protect-sensitive.sh", {"tool_input": {"file_path": path}})
                self.assertEqual(hook_result.returncode, 0, hook_result.stderr)

        blocked = (
            ".env",
            ".env.local",
            "dir/.env.production",
            "certs/server.pem",
            "private.key",
            "/tmp/id_rsa",
            "/tmp/id_ed25519",
            "config/credentials.json",
            "~/.aws/credentials",
            "~/.git-credentials",
            "~/.ssh/authorized_keys",
            "~/.claude/hooks/bash-write-protect.sh",
            "~/.claude/hooks/.env.example",
            "~/.ssh/.env.example",
            "./.claude/hooks/protect-sensitive.sh",
        )
        for path in blocked:
            with self.subTest(blocked=path):
                hook_result = self.run_hook("protect-sensitive.sh", {"tool_input": {"file_path": path}})
                self.assertEqual(hook_result.returncode, 2, hook_result.stdout + hook_result.stderr)

        with tempfile.TemporaryDirectory() as temp_dir:
            no_jq_path = build_filtered_bin_dir(Path(temp_dir))
            hook_result = self.run_hook(
                "protect-sensitive.sh",
                {"tool_input": {"file_path": "README.md"}},
                path_override=no_jq_path,
            )
            self.assertEqual(hook_result.returncode, 2, hook_result.stdout + hook_result.stderr)

    def test_scan_secrets_hook(self) -> None:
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
            "gh_fg = 'github_pat_" + ("A" * 22) + "_" + ("B" * 59) + "'",
            "gl_tok = 'glpat-" + ("b" * 20) + "'",
            "ant_tok = 'sk-ant-api03-" + ("c" * 80) + "'",
            "oai_tok = 'sk-proj-" + ("d" * 40) + "'",
        )
        for sample in secrets:
            with self.subTest(sample=sample[:24]):
                hook_result = self.run_hook(
                    "scan-secrets.sh",
                    {"tool_input": {"file_path": "constants.py", "content": sample}},
                )
                self.assertEqual(hook_result.returncode, 2, hook_result.stdout + hook_result.stderr)

        with tempfile.TemporaryDirectory() as temp_dir:
            no_jq_path = build_filtered_bin_dir(Path(temp_dir))
            hook_result = self.run_hook(
                "scan-secrets.sh",
                {"tool_input": {"file_path": "app.py", "content": "ok\n"}},
                path_override=no_jq_path,
            )
            self.assertEqual(hook_result.returncode, 2, hook_result.stdout + hook_result.stderr)

    def test_bash_write_protect_hook(self) -> None:
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        for cmd in (
            "rm -rf /tmp/build",
            "rm -rf /tmp/safe",
            "git status",
            "echo hi > .env.example",
            "echo '$(git push)'",
            'echo "\\`git push\\`"',
        ):
            with self.subTest(allowed=cmd):
                hook_result = self.run_hook("bash-write-protect.sh", {"tool_input": {"command": cmd}})
                self.assertEqual(hook_result.returncode, 0, hook_result.stderr)

        home_dir = os.environ.get("HOME", "/tmp").rstrip("/")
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
            f"rm -rf {home_dir}",
            f"rm -rf {home_dir}/*",
            "chmod -R 777 /tmp/..",
            "rm -rf ${HOME}",
            "rm -rf ${HOME}/*",
            "echo a > ${HOME}/.env",
            "echo a > ~/.claude/hooks/bash-write-protect.sh",
            "echo pwn > ~/.claude/hooks/.env.example",
            "echo pwn > ~/.ssh/.env.example",
            "tee ${HOME}/.env",
            "echo x | tee ok .env",
            "dd if=foo of=.env",
            "git push",
            "git -C repo push",
            'echo "$(git push)"',
            'echo "$(echo "$(git push)")"',
            'echo "$(rm -rf /)"',
            'echo "$(echo x > .env)"',
            'echo "$(case x in a) git push;; esac)"',
            'echo "$(case x in (a) git push;; esac)"',
            'echo "$(# foo )\ngit push)"',
            "`git push`",
            'echo "`git push`"',
            'echo "`rm -rf /`"',
            "echo `git\\ push`",
            "bash --rcfile /dev/null -c 'git push'",
            "bash -O extglob -c 'git push'",
            "bash +O extglob -c 'git push'",
            "bash -eo errexit -c 'git push'",
            "bash -oc errexit 'git push'",
            "bash -c -- 'git push'",
            "bash -c -o errexit 'git push'",
            "sh -o errexit -c 'rm -rf /'",
        )
        for cmd in blocked:
            with self.subTest(blocked=cmd):
                hook_result = self.run_hook("bash-write-protect.sh", {"tool_input": {"command": cmd}})
                self.assertEqual(hook_result.returncode, 2, hook_result.stdout + hook_result.stderr)

        with tempfile.TemporaryDirectory() as temp_dir:
            no_jq_path = build_filtered_bin_dir(Path(temp_dir))
            hook_result = self.run_hook(
                "bash-write-protect.sh",
                {"tool_input": {"command": "git status"}},
                path_override=no_jq_path,
            )
            self.assertEqual(hook_result.returncode, 2, hook_result.stdout + hook_result.stderr)


if __name__ == "__main__":
    unittest.main()
