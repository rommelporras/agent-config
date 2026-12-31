"""Live `agy` validation suite and policy/permission guardrails."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent

DENIED_AGY_FLAGS = (
    "-p",
    "--print",
    "--prompt",
    "--mode",
    "--output-format",
    "--json-schema",
    "--agent",
    "-c",
    "--continue",
    "--resume",
    "--sandbox",
    "--model",
    "--settings",
)


def _extract_deny_rule_regex(desktop_permissions_text: str, rule_number: int) -> str:
    """Extract the `regex:...` pattern for numbered Deny rule `rule_number`."""
    pattern = rf"(?m)^{rule_number}\.\s.*?\n\s*```text\n\s*regex:([^\n]+)\n\s*```"
    match = re.search(pattern, desktop_permissions_text)
    if match is None:
        raise AssertionError(f"Could not find Deny rule #{rule_number} regex block in desktop-permissions.md")
    return match.group(1).strip()


def _extract_ask_rule_regex(desktop_permissions_text: str, rule_number: int) -> str:
    """Extract the `regex:...` pattern for numbered Ask rule `rule_number`."""
    section_match = re.search(r"(?m)^###\s+\d+\s+`Ask`\s+Rules\s*$", desktop_permissions_text)
    if section_match is None:
        raise AssertionError("Could not find Ask Rules section in desktop-permissions.md")
    section_text = desktop_permissions_text[section_match.end() :]
    pattern = rf"(?m)^{rule_number}\.\s.*?\n\s*```text\n\s*regex:([^\n]+)\n\s*```"
    match = re.search(pattern, section_text)
    if match is None:
        raise AssertionError(f"Could not find Ask rule #{rule_number} regex block in desktop-permissions.md")
    return match.group(1).strip()


def _copy_global_skills(dest_skills: Path) -> None:
    """Copy `antigravity/skills/` and `shared/skills/` into `dest_skills`, failing on collisions."""
    dest_skills.mkdir(parents=True, exist_ok=True)
    seen_names: set[str] = set()
    for source_root in (PROJECT_ROOT / "skills", REPO_ROOT / "shared" / "skills"):
        for entry in sorted(source_root.iterdir()):
            if not entry.is_dir():
                continue
            if entry.name in seen_names:
                raise AssertionError(f"Duplicate global skill name: {entry.name}")
            seen_names.add(entry.name)
            shutil.copytree(entry, dest_skills / entry.name)


class TestLiveAgyValidation(unittest.TestCase):
    """Run opt-in `agy` CLI validators against repo agents, skills, rules, and hooks."""

    def test_agy_plugin_validate_strict_passes(self) -> None:
        if os.environ.get("RUN_LIVE_AGY_TESTS") != "1":
            self.skipTest("live agy tests require RUN_LIVE_AGY_TESTS=1")
        if not shutil.which("agy"):
            self.skipTest("agy binary not on PATH")

        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir)
            global_bundle = temp_root / "global-bundle"
            global_bundle.mkdir()
            (global_bundle / "plugin.json").write_text(
                json.dumps({"name": "agy-global-config-check", "description": "Global bundle", "version": "1.0.0"}),
                encoding="utf-8",
            )
            shutil.copytree(PROJECT_ROOT / ".agents" / "agents", global_bundle / "agents")
            shutil.copytree(PROJECT_ROOT / ".agents" / "rules", global_bundle / "rules")
            _copy_global_skills(global_bundle / "skills")
            shutil.copytree(PROJECT_ROOT / "hooks" / "scripts", global_bundle / "scripts")

            hooks_data = json.loads((PROJECT_ROOT / "hooks" / "global-hooks.json").read_text(encoding="utf-8"))
            for spec in hooks_data.values():
                for handler in spec.get("SessionStart", []):
                    handler["command"] = f"./scripts/{Path(handler['command']).name}"
            (global_bundle / "hooks.json").write_text(json.dumps(hooks_data, indent=2), encoding="utf-8")

            local_bundle = temp_root / "local-bundle"
            local_bundle.mkdir()
            (local_bundle / "plugin.json").write_text(
                json.dumps({"name": "agy-local-skills-check", "description": "Local skills", "version": "1.0.0"}),
                encoding="utf-8",
            )
            shutil.copytree(REPO_ROOT / ".agents" / "skills", local_bundle / "skills")

            for bundle_name, bundle_path in (("global", global_bundle), ("repo-local", local_bundle)):
                completed = subprocess.run(
                    ["agy", "plugin", "validate", str(bundle_path), "--strict"],
                    env={**os.environ, "HOME": tmpdir},
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                self.assertEqual(
                    completed.returncode,
                    0,
                    f"agy plugin validate ({bundle_name}) failed:\n{completed.stdout}\n{completed.stderr}",
                )

    def test_agy_agents_discovers_code_auditor(self) -> None:
        if os.environ.get("RUN_LIVE_AGY_TESTS") != "1":
            self.skipTest("live agy tests require RUN_LIVE_AGY_TESTS=1")
        if not shutil.which("agy"):
            self.skipTest("agy binary not on PATH")

        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            (home / ".gemini" / "antigravity-cli").mkdir(parents=True)
            (home / ".gemini" / "config").mkdir(parents=True)
            (home / ".gemini" / "config" / "agents").symlink_to(PROJECT_ROOT / ".agents" / "agents")

            env = {**os.environ, "HOME": str(home)}
            completed = subprocess.run(
                ["agy", "agents"],
                cwd=home,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("code-auditor", completed.stdout)
            for subagent_only in (
                "upgrade-provenance-reviewer",
                "state-transition-reviewer",
                "delivery-boundary-reviewer",
            ):
                self.assertNotIn(subagent_only, completed.stdout)

    def test_setup_validate_and_live_agy_tests_never_invoke_agy_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir)
            bin_dir = temp_root / "bin"
            bin_dir.mkdir()
            canary = temp_root / "agy_executed.txt"
            fake_agy = bin_dir / "agy"
            fake_agy.write_text(
                f"#!/usr/bin/env bash\necho executed > {shlex.quote(str(canary))}\nexit 99\n",
                encoding="utf-8",
            )
            fake_agy.chmod(0o755)

            env = dict(os.environ)
            env.pop("RUN_LIVE_AGY_TESTS", None)
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

            completed = subprocess.run(
                [str(PROJECT_ROOT / "setup.sh"), "--validate"],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(
                completed.returncode,
                0,
                f"setup.sh --validate failed:\n{completed.stdout}\n{completed.stderr}",
            )
            self.assertIn(f"[OK] agy detected: {fake_agy}", completed.stdout)
            self.assertFalse(canary.exists(), "setup.sh --validate must not execute agy")

            live_test_names = sorted(
                name
                for name in dir(TestLiveAgyValidation)
                if name.startswith("test_")
                and name != "test_setup_validate_and_live_agy_tests_never_invoke_agy_by_default"
            )
            self.assertGreaterEqual(len(live_test_names), 2)
            result = unittest.TestResult()
            with mock.patch.dict(os.environ, env, clear=True):
                for test_name in live_test_names:
                    TestLiveAgyValidation(test_name).run(result)
            self.assertEqual(result.failures, [])
            self.assertEqual(result.errors, [])
            self.assertEqual(len(result.skipped), len(live_test_names))
            for _, reason in result.skipped:
                self.assertIn("RUN_LIVE_AGY_TESTS=1", reason)
            self.assertFalse(canary.exists(), "TestLiveAgyValidation must not execute agy without opt-in")


class TestAgyValidationPolicyAndPermissions(unittest.TestCase):
    """Verify CLI/Desktop/shared-rule alignment and bypass resistance for `agy` rules."""

    def test_settings_allows_agy_validation_and_denies_prompt_sessions(self) -> None:
        settings = json.loads((PROJECT_ROOT / "settings" / "settings.json").read_text(encoding="utf-8"))
        allowlist = settings["permissions"]["allow"]
        denylist = settings["permissions"]["deny"]

        for required_allow in (
            "command(agy plugin validate *)",
            "command(agy agents)",
            "command(agy --version)",
            "command(uvx ruff check *)",
            "command(uvx mypy *)",
        ):
            self.assertIn(required_allow, allowlist)
        self.assertNotIn("command(agy agents *)", allowlist)

        deny_inner_patterns = [rule[len("command(") : -1] for rule in denylist if rule.startswith("command(")]
        for flag in DENIED_AGY_FLAGS:
            sample = f"agy plugin validate /tmp/x {flag} val"
            self.assertTrue(
                any(fnmatch.fnmatchcase(sample, pattern) for pattern in deny_inner_patterns),
                f"settings.json deny rules failed to cover flag {flag!r} ({sample!r})",
            )

        blocked_single_commands = (
            "agy",
            'agy "summarize repo"',
            'agy -p "hi"',
            "agy -p=hi",
            'agy -p"hi"',
            'agy --print "hi"',
            "agy --print=hi",
            'agy --prompt "hi"',
            "agy --sandbox -p",
            'agy --sandbox -p"hi"',
            "agy --agent code-auditor",
            "agy --agent=code-auditor",
            "agy --mode auto",
            "agy --output-format json",
            "agy --json-schema s.json",
            "agy -c",
            "agy --continue",
            "agy --resume abc",
            "agy --model gemini-4-hydrogen",
            'agy --settings "{}" -c',
            "env agy -p hi",
            "env -u FOO agy -p hi",
            "nice -n 10 agy -p hi",
            "/home/u/.local/bin/agy",
            "/home/u/.local/bin/agy -p hi",
        )
        for blocked_cmd in blocked_single_commands:
            self.assertTrue(
                any(fnmatch.fnmatchcase(blocked_cmd, pattern) for pattern in deny_inner_patterns),
                f"settings.json deny rules failed to block: {blocked_cmd!r}",
            )

        for allowed_cmd in (
            "agy plugin validate /tmp/bundle --strict",
            "agy plugin validate /path/with-p/bundle --strict",
            "agy plugin validate /tmp/foo-agent --strict",
            "agy agents",
            "agy --version",
        ):
            for deny_pattern in deny_inner_patterns:
                self.assertFalse(
                    fnmatch.fnmatchcase(allowed_cmd, deny_pattern),
                    f"Deny rule {deny_pattern!r} erroneously matches allowed command {allowed_cmd!r}",
                )

    def test_desktop_permissions_deny_7_regex_blocks_prompts_and_allows_validation(self) -> None:
        perms_text = (PROJECT_ROOT / "docs" / "desktop-permissions.md").read_text(encoding="utf-8")
        raw_regex = _extract_deny_rule_regex(perms_text, 7)
        for lookaround in ("(?!", "(?=", "(?<"):
            self.assertNotIn(lookaround, raw_regex, f"Unsupported lookaround {lookaround!r} in Deny #7 regex")
        compiled = re.compile(raw_regex)

        for flag in DENIED_AGY_FLAGS:
            self.assertIn(flag, raw_regex, f"Desktop Deny #7 regex missing CLI parity flag {flag!r}")

        blocked_commands = (
            "agy",
            "agy ",
            "echo hi && agy",
            "agy; echo hi",
            "(agy)",
            "(agy -p hi)",
            "echo hi && (agy -p foo)",
            "agy plugin validate /tmp/bundle\nagy -p hi",
            'agy -p "hi"',
            "agy -p=hi",
            'agy -p"hi"',
            "agy -phi",
            'agy --print "hi"',
            "agy --print=hi",
            'agy --prompt "hi"',
            'agy --sandbox -p "hi"',
            'agy --sandbox -p"hi"',
            "agy --sandbox -p",
            "agy --agent code-auditor",
            "agy --agent=code-auditor",
            "agy --mode auto",
            "agy --output-format json",
            "agy --json-schema s.json",
            "agy -c",
            "agy --continue",
            "agy --resume abc",
            "agy --sandbox",
            "agy --model gemini-4-hydrogen",
            'agy --settings "{}" -c',
            'agy "summarize repo"',
            'agy --sandbox "summarize repo"',
            "env agy",
            "env agy -p hi",
            "env -u FOO agy -p hi",
            "nice -n 10 agy -p hi",
            "RUN_LIVE_AGY_TESTS=1 agy -p hi",
            "FOO=bar agy",
            "/home/u/.local/bin/agy",
            "/home/u/.local/bin/agy -p hi",
            "agy plugin validate /tmp/x --mode auto",
            "agy plugin validate /tmp/x --agent=code-auditor",
            'agy plugin validate /tmp/x -p"hi"',
        )
        for cmd in blocked_commands:
            self.assertIsNotNone(compiled.search(cmd), f"Deny #7 regex failed to block: {cmd!r}")

        allowed_commands = (
            "agy plugin validate /tmp/bundle --strict",
            "agy plugin validate /path/with-p/bundle --strict",
            "agy plugin validate /tmp/foo-agent --strict",
            "agy agents",
            "agy --version",
            "RUN_LIVE_AGY_TESTS=1 ./antigravity/tests/run_tests.sh",
            "myagy",
            "myagy -p hi",
            "echo agy",
            "grep agy README.md",
            'echo "agy -p foo"',
        )
        for cmd in allowed_commands:
            self.assertIsNone(compiled.search(cmd), f"Deny #7 regex erroneously blocked: {cmd!r}")

    def test_desktop_permissions_ask_4_regex_gates_gh_mutations_only(self) -> None:
        perms_text = (PROJECT_ROOT / "docs" / "desktop-permissions.md").read_text(encoding="utf-8")
        raw_regex = _extract_ask_rule_regex(perms_text, 4)
        for lookaround in ("(?!", "(?=", "(?<"):
            self.assertNotIn(lookaround, raw_regex, f"Unsupported lookaround {lookaround!r} in Ask #4 regex")
        compiled = re.compile(raw_regex)

        for prompted_cmd in (
            "gh pr create --title x",
            "gh pr -R owner/repo create --title x",
            "gh pr merge 12 --merge",
            "gh pr --repo=owner/repo merge 12",
            "gh release create v0.5.0",
            "gh release -R owner/repo create v0.5.0",
            "echo hi && gh pr merge 12",
        ):
            self.assertIsNotNone(compiled.search(prompted_cmd), f"Ask #4 regex failed to match: {prompted_cmd!r}")

        for unprompted_cmd in (
            "gh pr view 12",
            "gh pr list",
            "gh pr checks 12",
            "gh repo view",
            "gh issue list",
        ):
            self.assertIsNone(compiled.search(unprompted_cmd), f"Ask #4 regex erroneously matched: {unprompted_cmd!r}")

    def test_shared_policy_and_skill_layout_support_strict_validation(self) -> None:
        shared_rules = (REPO_ROOT / "shared" / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("agy plugin validate", shared_rules)
        self.assertIn("agy agents", shared_rules)
        self.assertIn("RUN_LIVE_AGY_TESTS=1", shared_rules)
        self.assertIn("agy -p", shared_rules)

        global_names: set[str] = set()
        for skills_dir in (PROJECT_ROOT / "skills", REPO_ROOT / "shared" / "skills", REPO_ROOT / ".agents" / "skills"):
            entries = [entry for entry in sorted(skills_dir.iterdir()) if entry.is_dir()]
            self.assertGreater(len(entries), 0, f"Expected at least one skill in {skills_dir}")
            for entry in entries:
                self.assertTrue((entry / "SKILL.md").is_file(), f"Missing SKILL.md in {entry}")
                if skills_dir != REPO_ROOT / ".agents" / "skills":
                    self.assertNotIn(entry.name, global_names, f"Global skill collision: {entry.name}")
                    global_names.add(entry.name)


if __name__ == "__main__":
    unittest.main()
