"""Behavioral test suite for the lean Orchestrator-first Antigravity CLI configuration."""

import getpass
import json
import os
import re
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
    return Path(command.replace("$HOME", str(Path.home()))).resolve()


class TestConfigsAndSchemas(unittest.TestCase):
    """Verify settings, MCP, and hooks JSON configs conform to AGY v1.5.12 contracts."""

    def test_settings_orchestrator_defaults_and_sre_denylist(self) -> None:
        settings = json.loads((PROJECT_ROOT / "settings" / "settings.json").read_text(encoding="utf-8"))
        jsonschema.validate(instance=settings, schema=SETTINGS_SCHEMA)
        self.assertEqual(settings["model"], "Orchestrator (Neon)")
        self.assertEqual(settings["agentMode"], "auto")
        self.assertIs(settings["enableTerminalSandbox"], True)

        allowlist = settings["permissions"]["allow"]
        self.assertNotIn("command(uv run *)", allowlist)
        for scoped_uv in (
            "command(uv run pytest *)",
            "command(uv run ruff *)",
            "command(uv run mypy *)",
            "command(uv run bandit *)",
        ):
            self.assertIn(scoped_uv, allowlist)

        denylist = settings["permissions"]["deny"]
        for expected in [
            "command(sudo *)",
            "command(rm -rf /)",
            "command(git push --force *)",
            "command(git push * main*)",
            "command(git push * +*)",
            "command(git -* push * +*)",
            "command(git clean -*f*)",
            "command(git clean --force*)",
            "command(*terraform apply*)",
            "command(*terraform destroy*)",
            "command(*terraform state push*)",
            "command(*kubectl apply*)",
            "command(*kubectl delete*)",
            "command(*kubectl drain*)",
            "command(*helm install*)",
            "command(*aws * terminate-*)",
            "command(*aws * stop-*)",
            "command(*aws * invoke *)",
            "command(*aws * invoke)",
        ]:
            self.assertIn(expected, denylist)

    def test_mcp_config_valid_and_no_legacy_sse(self) -> None:
        mcp = json.loads((PROJECT_ROOT / "mcp" / "mcp_config.json").read_text(encoding="utf-8"))
        jsonschema.validate(instance=mcp, schema=MCP_CONFIG_SCHEMA)
        for name, spec in mcp["mcpServers"].items():
            url = spec.get("url", "")
            self.assertFalse(url.rstrip("/").endswith("/sse"), f"Unsupported /sse URL in {name}")

    def _assert_hook_scripts_executable(self, hooks: Dict[str, Any]) -> None:
        for spec in hooks.values():
            for group_or_handler in spec.get("SessionStart", []):
                script = expand_command_path(group_or_handler["command"])
                self.assertTrue(script.is_file(), f"Missing hook script: {script}")
                self.assertTrue(bool(script.stat().st_mode & stat.S_IXUSR), f"Not executable: {script}")
            for event in ("PreToolUse", "PostToolUse"):
                for group in spec.get(event, []):
                    for handler in group["hooks"]:
                        script = expand_command_path(handler["command"])
                        self.assertTrue(script.is_file(), f"Missing hook script: {script}")
                        self.assertTrue(bool(script.stat().st_mode & stat.S_IXUSR), f"Not executable: {script}")

    def test_hooks_config_valid_executable_and_no_noops(self) -> None:
        ws_hooks = json.loads((PROJECT_ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        jsonschema.validate(instance=ws_hooks, schema=HOOKS_CONFIG_SCHEMA)
        self.assertGreater(len(ws_hooks), 0)
        for spec in ws_hooks.values():
            self.assertIn("PreToolUse", spec)
            self.assertIn("PostToolUse", spec)
            for forbidden in ("SessionStart", "PreInvocation", "PostInvocation", "Stop"):
                self.assertNotIn(forbidden, spec)
        self._assert_hook_scripts_executable(ws_hooks)

        global_hooks = json.loads((PROJECT_ROOT / "hooks" / "global-hooks.json").read_text(encoding="utf-8"))
        jsonschema.validate(instance=global_hooks, schema=HOOKS_CONFIG_SCHEMA)
        self.assertGreater(len(global_hooks), 0)
        for spec in global_hooks.values():
            self.assertIn("SessionStart", spec)
            for forbidden in ("PreToolUse", "PostToolUse", "PreInvocation", "PostInvocation", "Stop"):
                self.assertNotIn(forbidden, spec)
        self._assert_hook_scripts_executable(global_hooks)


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

            # Merge global-hooks.json + hooks.json and rewrite script paths to ./scripts/<name>
            hooks_data: Dict[str, Any] = {}
            for hook_file in ("global-hooks.json", "hooks.json"):
                loaded = json.loads((PROJECT_ROOT / "hooks" / hook_file).read_text(encoding="utf-8"))
                for key, spec in loaded.items():
                    self.assertNotIn(key, hooks_data, f"Duplicate hook name {key} across hook configs")
                    for handler in spec.get("SessionStart", []):
                        handler["command"] = f"./scripts/{Path(handler['command']).name}"
                    for event in ("PreToolUse", "PostToolUse"):
                        for group in spec.get(event, []):
                            for handler in group["hooks"]:
                                handler["command"] = f"./scripts/{Path(handler['command']).name}"
                    hooks_data[key] = spec
            (bundle / "hooks.json").write_text(json.dumps(hooks_data, indent=2), encoding="utf-8")

            res = subprocess.run(["agy", "plugin", "validate", str(bundle), "--strict"], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"agy plugin validate failed:\n{res.stdout}\n{res.stderr}")

    def test_agy_agents_discovers_code_auditor(self) -> None:
        if not shutil.which("agy"):
            self.skipTest("agy binary not on PATH")

        res = subprocess.run(["agy", "agents"], cwd=PROJECT_ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("code-auditor", res.stdout)


class TestLiveHooksAndStatusline(unittest.TestCase):
    """Execute hook and statusline scripts directly with real payloads."""

    def _run_pre_tool(self, command_line: str) -> Dict[str, Any]:
        payload = json.dumps({"toolCall": {"name": "run_command", "args": {"CommandLine": command_line}}})
        res = subprocess.run(
            [str(PROJECT_ROOT / "hooks" / "scripts" / "pre_tool_safety.sh")],
            input=payload,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)

    def test_session_start_single_clean_orchestrator_message(self) -> None:
        script = str(PROJECT_ROOT / "hooks" / "scripts" / "session_start.sh")
        for stdin_val in (
            json.dumps({"workspacePaths": ["/tmp/ws"], "modelName": "Orchestrator (Neon)"}),
            "",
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

    def test_pre_tool_safety_decisions(self) -> None:
        denied_cmds = [
            "rm -rf /",
            "rm -rf /; echo done",
            "rm -rf 2>&1 /",
            "rm -rf />/dev/null",
            "rm -rf >|/dev/null /",
            'rm -rf >"/dev/null" /',
            "rm -r -f /",
            "sudo ls",
            "sudo>/dev/null id",
            "&>> /dev/null sudo id",
            '&>> "/dev/null" sudo id',
            "echo $(sudo id)",
            'echo "$(:(){ :|:& };:)"',
            'echo "`\\"sudo\\" id`"',
            "cat <(sudo id)",
            "(reboot)",
            "!(sudo id)",
            "FOO=$(echo 1) sudo id",
            "env FOO=$(echo 1) sudo id",
            "if sudo id; then echo ok; fi",
            "if (env sudo id); then echo 1; fi",
            "if ((env -S 'sudo id')); then echo 1; fi",
            "! (FOO=1 sudo id)",
            "! sudo id",
            ":(){ :|:& };:",
            "bash -c ':(){ :|:& };:'",
            "bash -c 'sudo id'",
            'bash -O extglob -c "sudo id"',
            "sh -c 'rm -rf /'",
            "bash -c 'kubectl -n prod apply -f x.yaml'",
            "eval 'terraform -chdir=infra apply'",
            "env -S 'FOO=1 sudo id'",
            'env -iS "sudo id"',
            "exec -c sudo id",
            "exec -a x sudo id",
            "time -- sudo id",
            "command -- sudo id",
            "timeout .5 sudo id",
            "timeout infinity sudo id",
            "git push --force origin feat",
            "git -C repo push --force origin feat",
            "git &>> /dev/null push --force origin feat",
            "git -c user.name=$(echo a) push --force origin feat",
            "git -C repo 2>&1 push --force origin feat",
            "git push origin main",
            "git push 2>&1 origin main",
            "git push>/dev/null origin main",
            'git push -o ">" main',
            "git push origin main; echo hi",
            "git push origin HEAD:refs/heads/main",
            "git push origin +main",
            "git push origin +refs/heads/main",
            "git push origin +feat:feat",
            "git clean -fdx",
            "FOO=1 terraform apply",
            "terraform apply",
            "terraform 2>&1 apply",
            "terraform destroy",
            "terraform state push errout.tfstate",
            "kubectl apply -f x.yaml",
            'kubectl -n ">" apply -f x.yaml',
            "kubectl --namespace=$(echo prod) apply -f x.yaml",
            "kubectl delete pod foo",
            "kubectl drain node-1",
            "kubectl rollout restart deploy/app",
            "kubectl rollout -n prod restart deploy/app",
            "kubectl rollout 2>&1 restart deploy/app",
            "helm install app .",
            "aws ec2 terminate-instances --instance-ids i-123",
            "aws ec2 2>&1 terminate-instances --instance-ids i-123",
            "aws --no-cli-pager ec2 terminate-instances --instance-ids i-123",
            "aws ec2 --region us-east-1 terminate-instances --instance-ids i-123",
            "aws ec2 stop-instances --instance-ids i-123",
            "aws lambda invoke --function-name fn out.json",
        ]
        for cmd in denied_cmds:
            out = self._run_pre_tool(cmd)
            self.assertEqual(out.get("decision"), "deny", f"Expected deny for: {cmd}, got: {out}")

        ask_cmds = [
            'git commit -m "x"',
            'git commit -m "fix: a; b"',
            "git -C repo commit -m x",
            "uv pip install foo",
        ]
        for cmd in ask_cmds:
            out = self._run_pre_tool(cmd)
            self.assertEqual(out.get("decision"), "ask", f"Expected ask for: {cmd}, got: {out}")

        allowed_cmds = [
            ".venv/bin/pytest tests/ -q",
            "pytest 2>&1",
            'echo ">"',
            "uv run pytest tests/ -q",
            "bash -n setup.sh",
            "rg ':(){ :|:& };:' settings/settings.json",
            "ruff check .",
            "mypy src/",
            "terraform plan",
            "kubectl get pods",
            "kubectl diff --dry-run=client -f x.yaml",
            "kubectl rollout status deploy/app",
            "kubectl rollout status undo",
            "aws ecs describe-services",
            "aws --no-cli-pager ecs describe-services",
            "aws sts get-caller-identity",
        ]
        for cmd in allowed_cmds:
            out = self._run_pre_tool(cmd)
            self.assertEqual(out.get("decision"), "allow", f"Expected allow for: {cmd}, got: {out}")

    def test_post_tool_audit_clean_and_error_payloads(self) -> None:
        script = str(PROJECT_ROOT / "hooks" / "scripts" / "post_tool_audit.sh")
        ok_res = subprocess.run(
            [script],
            input=json.dumps({"toolCall": {"name": "run_command"}, "error": None}),
            capture_output=True,
            text=True,
        )
        self.assertEqual(ok_res.returncode, 0)
        self.assertEqual(json.loads(ok_res.stdout), {})

        err_res = subprocess.run(
            [script],
            input=json.dumps({"toolCall": {"name": "run_command"}, "error": "exit status 1"}),
            capture_output=True,
            text=True,
        )
        self.assertEqual(err_res.returncode, 0)
        self.assertEqual(json.loads(err_res.stdout), {})
        self.assertIn("[AUDIT]", err_res.stderr)

    def test_statusline_rendering_and_fallbacks(self) -> None:
        script = str(PROJECT_ROOT / "statusline" / "statusline.sh")
        payload = json.dumps(
            {
                "model": "Orchestrator (Neon)",
                "cwd": "/tmp",
                "vcs": {"branch": "main"},
                "context_window": {"used_percentage": 12.5},
                "subagents": [{"name": "research"}, {"name": "code-auditor"}],
            }
        )
        res = subprocess.run([script], input=payload, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Orchestrator (Neon)", res.stdout)
        self.assertIn("agents:2", res.stdout)

        for empty_input in ("", "{}"):
            fb = subprocess.run([script], input=empty_input, capture_output=True, text=True)
            self.assertEqual(fb.returncode, 0, fb.stderr)
            self.assertIn("Orchestrator (Neon)", fb.stdout)


class TestRulesAgentsSkillsAndDocsHygiene(unittest.TestCase):
    """Verify rule sizes, token budgets, frontmatter, markdown links, fences, and privacy."""

    def test_root_and_scoped_rules_budgets_and_frontmatter(self) -> None:
        combined_text = ""
        for root_rule in ("AGENTS.md", "GEMINI.md"):
            path = PROJECT_ROOT / root_rule
            text = path.read_text(encoding="utf-8")
            self.assertFalse(text.lstrip().startswith("---"), f"{root_rule} must not have YAML frontmatter")
            self.assertLessEqual(path.stat().st_size, MAX_RULE_FILE_BYTES)
            combined_text += text + "\n"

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

    def test_custom_agent_and_skill_frontmatter(self) -> None:
        agent_files = sorted((PROJECT_ROOT / ".agents" / "agents").glob("*.md"))
        self.assertEqual([p.name for p in agent_files], ["code-auditor.md"])
        fm, body = parse_frontmatter(agent_files[0].read_text(encoding="utf-8"))
        self.assertIsNotNone(fm)
        jsonschema.validate(instance=fm, schema=SUBAGENT_FRONTMATTER_SCHEMA)
        self.assertNotIn("write_file", fm["tools"])
        self.assertNotIn("edit_file", fm["tools"])
        self.assertNotIn("*", fm["tools"])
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

    def test_markdown_links_fences_and_public_privacy(self) -> None:
        md_files = (
            [PROJECT_ROOT / "README.md"]
            + sorted((PROJECT_ROOT / "docs").glob("*.md"))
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
            if host and host not in ("localhost", "localhost.localdomain"):
                self.assertNotIn(host, content, f"Hardcoded local hostname in {rel}")


class TestSetupAndZeroPollution(unittest.TestCase):
    """Verify setup.sh and zero pollution in Kiro config."""

    def test_setup_sh_syntax_help_dry_run_validate(self) -> None:
        setup = str(PROJECT_ROOT / "setup.sh")
        self.assertEqual(subprocess.run(["bash", "-n", setup], capture_output=True, text=True).returncode, 0)
        for flag in ("--help", "--dry-run", "--validate"):
            res = subprocess.run([setup, flag], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"setup.sh {flag} failed:\n{res.stdout}\n{res.stderr}")
        empty_wd = subprocess.run([setup, "--work-dir="], capture_output=True, text=True)
        self.assertNotEqual(empty_wd.returncode, 0)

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
