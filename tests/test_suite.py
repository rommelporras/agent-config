"""Behavioral test suite for the lean Orchestrator-first Antigravity CLI configuration."""

import getpass
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import jsonschema
import yaml

PROJECT_ROOT = Path(os.environ.get("ANTIGRAVITY_CONFIG_ROOT", str(Path(__file__).resolve().parents[1]))).resolve()
KIRO_ROOT = Path(os.environ.get("KIRO_CONFIG_ROOT", str(Path.home() / ".config" / "kiro"))).resolve()

MAX_RULE_FILE_BYTES = 24000
MAX_COMBINED_RULE_TOKENS = 4000

SETTINGS_SCHEMA = {
    "type": "object",
    "required": ["model", "agentMode", "enableTerminalSandbox", "permissions", "statusLine", "trustedWorkspaces"],
    "properties": {
        "model": {"type": "string"},
        "agentMode": {"type": "string", "enum": ["", "auto", "accept-edits", "plan"]},
        "enableTerminalSandbox": {"type": "boolean"},
        "permissions": {
            "type": "object",
            "required": ["allow", "ask", "deny"],
            "properties": {
                "allow": {"type": "array", "items": {"type": "string", "pattern": r"^command\(.+\)$"}},
                "ask": {"type": "array", "items": {"type": "string", "pattern": r"^command\(.+\)$"}},
                "deny": {"type": "array", "items": {"type": "string", "pattern": r"^command\(.+\)$"}},
            },
        },
        "statusLine": {
            "type": "object",
            "required": ["type", "command", "enabled"],
            "properties": {
                "type": {"type": "string", "enum": ["command"]},
                "command": {"type": "string"},
                "enabled": {"type": "boolean"},
            },
        },
        "trustedWorkspaces": {"type": "array", "items": {"type": "string", "minLength": 1}},
    },
    "additionalProperties": True,
}

MCP_CONFIG_SCHEMA = {
    "type": "object",
    "required": ["mcpServers"],
    "properties": {
        "mcpServers": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "oneOf": [
                    {
                        "type": "object",
                        "required": ["command"],
                        "properties": {
                            "command": {"type": "string"},
                            "args": {"type": "array", "items": {"type": "string"}},
                            "env": {"type": "object", "additionalProperties": {"type": "string"}},
                        },
                    },
                    {
                        "type": "object",
                        "required": ["url"],
                        "properties": {"url": {"type": "string"}},
                    },
                ],
            },
        }
    },
}

HOOK_HANDLER_SCHEMA = {
    "type": "object",
    "required": ["command"],
    "properties": {
        "type": {"type": "string", "enum": ["command"]},
        "command": {"type": "string"},
        "timeout": {"type": "integer", "minimum": 1},
    },
    "additionalProperties": False,
}

HOOK_GROUP_SCHEMA = {
    "type": "object",
    "required": ["matcher", "hooks"],
    "properties": {
        "matcher": {"type": "string"},
        "hooks": {"type": "array", "items": HOOK_HANDLER_SCHEMA, "minItems": 1},
    },
    "additionalProperties": False,
}

HOOKS_CONFIG_SCHEMA = {
    "type": "object",
    "additionalProperties": {
        "type": "object",
        "properties": {
            "enabled": {"type": "boolean"},
            "SessionStart": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
            "PreToolUse": {"type": "array", "items": HOOK_GROUP_SCHEMA},
            "PostToolUse": {"type": "array", "items": HOOK_GROUP_SCHEMA},
            "PreInvocation": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
            "PostInvocation": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
            "Stop": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
        },
        "additionalProperties": False,
    },
}

SUBAGENT_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["name", "description", "subagent", "mainAgent", "tools", "model", "commandExecutionPolicy"],
    "properties": {
        "name": {"type": "string", "pattern": r"^[a-z0-9-]+$"},
        "description": {"type": "string", "minLength": 10},
        "subagent": {"type": "boolean", "const": True},
        "mainAgent": {"type": "boolean", "const": True},
        "tools": {"type": "array", "items": {"type": "string", "minLength": 1}, "minItems": 1},
        "model": {"type": "string", "enum": ["inherit", "flash_lite", "flash", "pro"]},
        "commandExecutionPolicy": {"type": "string", "enum": ["off", "auto", "sandbox", "eager"]},
    },
    "additionalProperties": True,
}

SKILL_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["name", "description"],
    "properties": {
        "name": {"type": "string", "pattern": r"^[a-z0-9-]+$"},
        "description": {"type": "string", "minLength": 10},
    },
    "additionalProperties": True,
}

RULE_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["trigger"],
    "properties": {
        "trigger": {"type": "string", "enum": ["always_on", "glob", "model_decision", "manual"]},
    },
    "additionalProperties": True,
}


def parse_frontmatter(content: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """Parse YAML frontmatter delimited by `---` at the start of a Markdown file."""
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", content, re.DOTALL)
    if not match:
        return None, content
    data = yaml.safe_load(match.group(1))
    return (data, match.group(2)) if isinstance(data, dict) else (None, content)


def estimate_tokens(text: str) -> int:
    """Conservatively estimate token count (~4 chars/token or ~1.33 words/token)."""
    return max(len(text) // 4, int(len(text.split()) * 1.33))


def extract_markdown_links(markdown_text: str) -> List[Tuple[str, str]]:
    """Extract `[label](target)` links outside fenced and inline code spans."""
    cleaned = re.sub(r"```[a-zA-Z0-9_-]*\n.*?```", "", markdown_text, flags=re.DOTALL)
    cleaned = re.sub(r"`[^`\n]+`", "", cleaned)
    return re.findall(r"\[([^\]]+)\]\(([^)]+)\)", cleaned)


def expand_command_path(command: str) -> Path:
    """Resolve hook/statusline commands onto PROJECT_ROOT so tests work at any clone path."""
    prefix = "$HOME/personal/antigravity-config/"
    if command.startswith(prefix):
        return (PROJECT_ROOT / command[len(prefix) :]).resolve()
    if command.startswith("./"):
        return (PROJECT_ROOT / command[2:]).resolve()
    return Path(command.replace("$HOME", str(Path.home()))).resolve()


class TestConfigsAndSchemas(unittest.TestCase):
    """Verify settings, MCP, and hooks JSON configs conform to AGY v1.5.12+ contracts."""

    def test_settings_orchestrator_defaults_and_hardened_permissions(self) -> None:
        settings = json.loads((PROJECT_ROOT / "settings" / "settings.json").read_text(encoding="utf-8"))
        jsonschema.validate(instance=settings, schema=SETTINGS_SCHEMA)
        self.assertEqual(settings["model"], "Orchestrator (Neon)")
        self.assertEqual(settings["agentMode"], "auto")
        self.assertIs(settings["enableTerminalSandbox"], True)
        self.assertEqual(settings["trustedWorkspaces"], [])
        self.assertEqual(settings["statusLine"]["command"], "./statusline/statusline.sh")

        allowlist = settings["permissions"]["allow"]
        for forbidden_allow in (
            "command(uv run *)",
            "command(cat *)",
            "command(find *)",
            "command(git branch *)",
            "command(.venv/bin/ruff *)",
            "command(uv run ruff *)",
        ):
            self.assertNotIn(forbidden_allow, allowlist)
        for required_allow in (
            "command(git branch --show-current)",
            "command(git diff)",
            "command(git log)",
            "command(git status *)",
            "command(uv run pytest *)",
            "command(uv run ruff check *)",
            "command(uv run ruff format --check *)",
            "command(.venv/bin/ruff check *)",
            "command(uv run mypy *)",
            "command(uv run bandit *)",
        ):
            self.assertIn(required_allow, allowlist)

        asklist = settings["permissions"]["ask"]
        for required_ask in (
            "command(git commit *)",
            "command(git push *)",
            "command(git switch *)",
            "command(git branch -D *)",
            "command(pip3 install *)",
            "command(uv add *)",
        ):
            self.assertIn(required_ask, asklist)

        denylist = settings["permissions"]["deny"]
        for stale_wildcard in (
            "command(git push * main*)",
            "command(git push * master*)",
            "command(git -* push * main*)",
            "command(git -* push * master*)",
        ):
            self.assertNotIn(stale_wildcard, denylist)

        for expected_deny in (
            "command(sudo *)",
            "command(rm -rf /)",
            "command(*rm *--no-preserve-root*)",
            "command(git push --force *)",
            "command(git push --force-with-lease*)",
            "command(git push --force-if-includes*)",
            "command(git push * main)",
            "command(git push * *:main)",
            "command(git push * *refs/heads/main)",
            "command(git push * +*)",
            "command(git -* push * +*)",
            "command(git clean -*f*)",
            "command(git clean --force*)",
            "command(git reset --hard*)",
            "command(*terraform apply*)",
            "command(*terraform destroy*)",
            "command(*terraform untaint*)",
            "command(*terraform force-unlock*)",
            "command(*terraform state push*)",
            "command(*kubectl apply*)",
            "command(*kubectl delete*)",
            "command(*kubectl drain*)",
            "command(*kubectl expose*)",
            "command(*kubectl debug*)",
            "command(*helm install*)",
            "command(*helm uninstall*)",
            "command(*aws * terminate-*)",
            "command(*aws * stop-*)",
            "command(*aws * invoke *)",
            "command(*aws * invoke)",
            "command(*aws *s3 rm *)",
            "command(*aws *cloudformation deploy*)",
            "command(*aws *secretsmanager get-secret-value*)",
            "command(*aws *ssm get-parameter*)",
            "command(*aws *ecr get-login-password*)",
        ):
            self.assertIn(expected_deny, denylist)

    def test_mcp_config_valid_path_agnostic_and_no_legacy_sse(self) -> None:
        mcp = json.loads((PROJECT_ROOT / "mcp" / "mcp_config.json").read_text(encoding="utf-8"))
        jsonschema.validate(instance=mcp, schema=MCP_CONFIG_SCHEMA)
        fs_args = mcp["mcpServers"]["filesystem"].get("args", [])
        self.assertNotIn("$HOME/personal", fs_args)
        for name, spec in mcp["mcpServers"].items():
            url = spec.get("url", "")
            self.assertFalse(url.rstrip("/").endswith("/sse"), f"Unsupported /sse URL in {name}")

    def test_global_hooks_valid_and_retired_files_absent(self) -> None:
        global_hooks = json.loads((PROJECT_ROOT / "hooks" / "global-hooks.json").read_text(encoding="utf-8"))
        jsonschema.validate(instance=global_hooks, schema=HOOKS_CONFIG_SCHEMA)
        self.assertGreater(len(global_hooks), 0)
        for spec in global_hooks.values():
            self.assertIn("SessionStart", spec)
            for forbidden in ("PreToolUse", "PostToolUse", "PreInvocation", "PostInvocation", "Stop"):
                self.assertNotIn(forbidden, spec)
            for handler in spec["SessionStart"]:
                script = expand_command_path(handler["command"])
                self.assertTrue(script.is_file(), f"Missing hook script: {script}")
                self.assertTrue(bool(script.stat().st_mode & stat.S_IXUSR), f"Not executable: {script}")

        for retired in (
            "hooks/hooks.json",
            "hooks/scripts/pre_tool_safety.sh",
            "hooks/scripts/post_tool_audit.sh",
            "GEMINI.md",
            "tests/run_e2e_tests.sh",
        ):
            self.assertFalse((PROJECT_ROOT / retired).exists(), f"Retired file still present: {retired}")


class TestLiveAgyValidation(unittest.TestCase):
    """Run live `agy` CLI validators against actual repo agents, skills, rules, and hooks."""

    def test_agy_plugin_validate_strict_passes(self) -> None:
        if not shutil.which("agy"):
            self.skipTest("agy binary not on PATH")

        with tempfile.TemporaryDirectory() as tmpdir:
            bundle = Path(tmpdir)
            (bundle / "plugin.json").write_text(
                json.dumps({"name": "agy-config-check", "description": "Validation bundle", "version": "1.0.0"}),
                encoding="utf-8",
            )
            shutil.copytree(PROJECT_ROOT / ".agents" / "agents", bundle / "agents")
            shutil.copytree(PROJECT_ROOT / ".agents" / "rules", bundle / "rules")
            shutil.copytree(PROJECT_ROOT / "skills", bundle / "skills")
            shutil.copytree(PROJECT_ROOT / "hooks" / "scripts", bundle / "scripts")

            hooks_data = json.loads((PROJECT_ROOT / "hooks" / "global-hooks.json").read_text(encoding="utf-8"))
            for spec in hooks_data.values():
                for handler in spec.get("SessionStart", []):
                    handler["command"] = f"./scripts/{Path(handler['command']).name}"
            (bundle / "hooks.json").write_text(json.dumps(hooks_data, indent=2), encoding="utf-8")

            res = subprocess.run(["agy", "plugin", "validate", str(bundle), "--strict"], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"agy plugin validate failed:\n{res.stdout}\n{res.stderr}")

    def test_agy_agents_discovers_code_auditor(self) -> None:
        if not shutil.which("agy"):
            self.skipTest("agy binary not on PATH")

        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            (home / ".gemini" / "antigravity-cli").mkdir(parents=True)
            (home / ".gemini" / "config").mkdir(parents=True)
            (home / ".gemini" / "config" / "agents").symlink_to(PROJECT_ROOT / ".agents" / "agents")

            env = {**os.environ, "HOME": str(home)}
            res = subprocess.run(["agy", "agents"], cwd=home, env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("code-auditor", res.stdout)


class TestLiveHooksAndStatusline(unittest.TestCase):
    """Execute SessionStart hook and statusline scripts directly with real and malformed payloads."""

    def test_session_start_payloads_and_steering_discovery(self) -> None:
        script = str(PROJECT_ROOT / "hooks" / "scripts" / "session_start.sh")
        for stdin_val in (
            json.dumps({"workspacePaths": ["/tmp/ws"], "modelName": "Orchestrator (Neon)"}),
            json.dumps({"workspacePaths": "bad", "modelName": "Orchestrator (Neon)"}),
            "",
            "{malformed json",
        ):
            res = subprocess.run([script], input=stdin_val, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            msg = data["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertNotIn("\n", msg)
            self.assertNotIn("  ", msg)
            self.assertEqual(msg.count("Orchestrator (Neon)"), 1)

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "docs" / "context").mkdir(parents=True)
            (ws / "docs" / "context" / "Conventions.md").write_text("# Conventions\n", encoding="utf-8")
            (ws / ".kiro" / "steering").mkdir(parents=True)
            (ws / ".kiro" / "steering" / "tech.md").write_text("# Tech\n", encoding="utf-8")
            (ws / ".kiro" / "steering" / "docs-structure.md").write_text("# Docs\n", encoding="utf-8")

            res = subprocess.run(
                [script],
                input=json.dumps({"workspacePaths": [str(ws)], "modelName": "Orchestrator (Neon)"}),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            msg = json.loads(res.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertNotIn("\n", msg)
            self.assertEqual(msg.count("Orchestrator (Neon)"), 1)
            for rel_conv in (
                "docs/context/Conventions.md",
                ".kiro/steering/docs-structure.md",
                ".kiro/steering/tech.md",
            ):
                self.assertIn(rel_conv, msg)

    def test_statusline_rendering_git_omission_home_boundary_and_fallbacks(self) -> None:
        script = str(PROJECT_ROOT / "statusline" / "statusline.sh")
        fake_home = "/home/testuser"
        env = {**os.environ, "HOME": fake_home}

        # With active git branch and subagents
        payload = json.dumps(
            {
                "model": "Orchestrator (Neon)",
                "cwd": "/tmp",
                "vcs": {"branch": "feat/x"},
                "context_window": {"used_percentage": 12.5},
                "subagents": [{"name": "research"}, {"name": "code-auditor"}],
            }
        )
        res = subprocess.run([script], input=payload, env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Orchestrator (Neon)", res.stdout)
        self.assertIn("git:", res.stdout)
        self.assertIn("feat/x", res.stdout)
        self.assertIn("12.5%", res.stdout)
        self.assertIn("agents:2", res.stdout)

        # Outside git repos (absent, empty, or null branch): omit git segment completely
        for vcs_val in (None, {}, {"branch": ""}, {"branch": None}):
            data: Dict[str, Any] = {"model": "Orchestrator (Neon)", "cwd": "/tmp"}
            if vcs_val is not None:
                data["vcs"] = vcs_val
            out = subprocess.run([script], input=json.dumps(data), env=env, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotIn("git:", out.stdout)

        # Exact $HOME boundary checks (must not corrupt sibling $HOME-backup prefix)
        ansi_re = re.compile(r"\x1b\[[0-9;]*m")
        home_exact = subprocess.run([script], input=json.dumps({"cwd": fake_home}), env=env, capture_output=True, text=True)
        self.assertEqual(home_exact.returncode, 0, home_exact.stderr)
        self.assertIn(" | ~ | ", ansi_re.sub("", home_exact.stdout))

        home_sub = subprocess.run([script], input=json.dumps({"cwd": f"{fake_home}/sub"}), env=env, capture_output=True, text=True)
        self.assertEqual(home_sub.returncode, 0, home_sub.stderr)
        self.assertIn("~/sub", ansi_re.sub("", home_sub.stdout))

        home_sibling = subprocess.run(
            [script], input=json.dumps({"cwd": f"{fake_home}-backup"}), env=env, capture_output=True, text=True
        )
        self.assertEqual(home_sibling.returncode, 0, home_sibling.stderr)
        clean_sibling = ansi_re.sub("", home_sibling.stdout)
        self.assertIn(f"{fake_home}-backup", clean_sibling)
        self.assertNotIn("~-backup", clean_sibling)

        # Unexpected field types & non-numeric percentage must not corrupt output or double 0.0
        bad_types = subprocess.run(
            [script],
            input=json.dumps(
                {
                    "model": "MyModel",
                    "cwd": "/tmp",
                    "vcs": "bad",
                    "context_window": {"used_percentage": "abc"},
                    "subagents": "bad",
                }
            ),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(bad_types.returncode, 0, bad_types.stderr)
        clean_bad = ansi_re.sub("", bad_types.stdout)
        self.assertIn("MyModel", clean_bad)
        self.assertNotIn("git:", clean_bad)
        self.assertIn("ctx:0.0%", clean_bad)
        self.assertNotIn("0.00.0%", clean_bad)

        # Fallbacks for empty, {}, and malformed payloads
        for bad_input in ("", "{}", "{not json"):
            fb = subprocess.run([script], input=bad_input, env=env, capture_output=True, text=True)
            self.assertEqual(fb.returncode, 0, fb.stderr)
            clean_fb = ansi_re.sub("", fb.stdout)
            self.assertIn("Orchestrator (Neon)", clean_fb)
            self.assertNotIn("git:", clean_fb)
            self.assertIn("ctx:0.0%", clean_fb)


class TestRulesAgentsSkillsAndDocsHygiene(unittest.TestCase):
    """Verify rule sizes, token budgets, frontmatter, markdown links, fences, and privacy."""

    def test_root_and_scoped_rules_budgets_and_frontmatter(self) -> None:
        agents_path = PROJECT_ROOT / "AGENTS.md"
        agents_text = agents_path.read_text(encoding="utf-8")
        self.assertFalse(agents_text.lstrip().startswith("---"), "AGENTS.md must not have YAML frontmatter")
        self.assertLessEqual(agents_path.stat().st_size, MAX_RULE_FILE_BYTES)
        combined_text = agents_text + "\n"

        rules_dir = PROJECT_ROOT / ".agents" / "rules"
        rule_files = sorted(rules_dir.glob("*.md"))
        self.assertEqual([p.name for p in rule_files], ["engineering-standards.md", "security-sandbox.md"])
        for rule_file in rule_files:
            text = rule_file.read_text(encoding="utf-8")
            fm, body = parse_frontmatter(text)
            self.assertIsNotNone(fm, f"Missing frontmatter in {rule_file.name}")
            jsonschema.validate(instance=fm, schema=RULE_FRONTMATTER_SCHEMA)
            self.assertGreater(len(body.strip()), 100)
            self.assertLessEqual(rule_file.stat().st_size, MAX_RULE_FILE_BYTES)
            combined_text += text + "\n"

        self.assertLess(estimate_tokens(combined_text), MAX_COMBINED_RULE_TOKENS)

    def test_custom_agent_and_skill_frontmatter_and_contracts(self) -> None:
        agent_files = sorted((PROJECT_ROOT / ".agents" / "agents").glob("*.md"))
        self.assertEqual([p.name for p in agent_files], ["code-auditor.md"])
        agent_text = agent_files[0].read_text(encoding="utf-8")
        fm, body = parse_frontmatter(agent_text)
        self.assertIsNotNone(fm)
        jsonschema.validate(instance=fm, schema=SUBAGENT_FRONTMATTER_SCHEMA)
        self.assertNotIn("write_file", fm["tools"])
        self.assertNotIn("edit_file", fm["tools"])
        self.assertNotIn("*", fm["tools"])
        self.assertIn("Spec Review", body)
        self.assertGreater(len(body.strip()), 100)

        skill_dirs = sorted(p.name for p in (PROJECT_ROOT / "skills").iterdir() if p.is_dir())
        self.assertEqual(skill_dirs, ["commit", "design-spec", "retro"])
        for skill_name in skill_dirs:
            skill_path = PROJECT_ROOT / "skills" / skill_name / "SKILL.md"
            self.assertLessEqual(skill_path.stat().st_size, 15000)
            sfm, sbody = parse_frontmatter(skill_path.read_text(encoding="utf-8"))
            self.assertIsNotNone(sfm, f"Missing frontmatter in {skill_path}")
            jsonschema.validate(instance=sfm, schema=SKILL_FRONTMATTER_SCHEMA)
            self.assertEqual(sfm["name"], skill_name)
            self.assertGreater(len(sbody.strip()), 100)

        commit_text = (PROJECT_ROOT / "skills" / "commit" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(">= 3", commit_text)
        self.assertIn("Repo-Convention-First", commit_text)

    def test_markdown_links_fences_and_public_privacy(self) -> None:
        md_files = (
            [PROJECT_ROOT / "README.md", PROJECT_ROOT / "AGENTS.md"]
            + sorted((PROJECT_ROOT / "docs").glob("*.md"))
            + sorted((PROJECT_ROOT / ".agents" / "rules").glob("*.md"))
            + sorted((PROJECT_ROOT / ".agents" / "agents").glob("*.md"))
            + sorted((PROJECT_ROOT / "skills").glob("*/SKILL.md"))
        )
        for md_path in md_files:
            text = md_path.read_text(encoding="utf-8")
            ticks = re.findall(r"^```", text, re.MULTILINE)
            self.assertEqual(len(ticks) % 2, 0, f"Unbalanced code blocks in {md_path}")
            for _, target in extract_markdown_links(text):
                if target.startswith(("http://", "https://", "#")):
                    continue
                clean = target.split("#")[0]
                if not clean:
                    continue
                resolved = (md_path.parent / clean).resolve()
                resolved.relative_to(PROJECT_ROOT)
                self.assertTrue(resolved.exists(), f"Broken link in {md_path}: {target} -> {resolved}")

        # Scan all tracked files for secret patterns or leaked local user/host identifiers
        user = getpass.getuser()
        host = socket.gethostname()
        secret_res = [
            re.compile(r"-----BEGIN (?:[A-Z0-9_-]+ )?PRIVATE KEY-----"),
            re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
            re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b"),
            re.compile(r"\bglpat-[0-9a-zA-Z\-_]{20,}\b"),
        ]
        tracked = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        tracked_paths = set(tracked.stdout.splitlines())
        self.assertNotIn(".agents/hooks.json", tracked_paths)
        self.assertNotIn(".agents/mcp_config.json", tracked_paths)

        for rel in sorted(tracked_paths):
            p = PROJECT_ROOT / rel
            if p.is_symlink():
                content = os.readlink(p)
            elif p.is_file():
                content = p.read_text(encoding="utf-8")
            else:
                continue
            for pat in secret_res:
                self.assertIsNone(pat.search(content), f"Secret pattern leaked in {rel}")
            if user and user not in ("root", "nobody"):
                self.assertNotIn(f"/home/{user}", content, f"Hardcoded user home path in {rel}")
            if host and host not in ("localhost", "localhost.localdomain", "sandbox"):
                self.assertNotIn(host, content, f"Hardcoded local hostname in {rel}")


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

        setup = str(PROJECT_ROOT / "setup.sh")
        for flag in ("--help", "--dry-run", "--validate"):
            res = subprocess.run([setup, flag], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"setup.sh {flag} failed:\n{res.stdout}\n{res.stderr}")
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
            for subdir in ("settings", "mcp", "hooks", "statusline", "skills"):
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

    def test_zero_pollution_in_kiro_config(self) -> None:
        for forbidden in ("AGENTS.md", "GEMINI.md", ".gemini"):
            self.assertFalse((KIRO_ROOT / forbidden).exists(), f"Pollution in {KIRO_ROOT}: {forbidden}")
        if (KIRO_ROOT / "settings").exists():
            for cfg in ("hooks.json", "mcp_config.json"):
                self.assertFalse((KIRO_ROOT / "settings" / cfg).exists())
        for root, _, files in os.walk(KIRO_ROOT):
            if ".git" in root:
                continue
            for name in files:
                fp = Path(root) / name
                if fp.is_symlink():
                    self.assertFalse(str(fp.resolve()).startswith(str(PROJECT_ROOT)), f"Cross symlink: {fp}")


if __name__ == "__main__":
    unittest.main()
