"""Schema and permission contract tests for Antigravity JSON configs."""

import json
import stat
import subprocess
import tomllib
import unittest
from typing import Any

import jsonschema
import yaml
from schemas import (
    HOOKS_CONFIG_SCHEMA,
    MCP_CONFIG_SCHEMA,
    MONOREPO_ROOT,
    PROJECT_ROOT,
    SETTINGS_SCHEMA,
    expand_command_path,
)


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
            "command(make *)",
            "command(gofmt -w *)",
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
            "command(go vet *)",
            "command(go test *)",
            "command(go build *)",
            "command(gofmt -l *)",
            "command(staticcheck *)",
            "command(govulncheck *)",
            "command(make test)",
            "command(make test-go)",
            "command(make test-browser)",
            "command(npm run typecheck)",
            "command(npm run lint)",
        ):
            self.assertIn(required_allow, allowlist)

        asklist = settings["permissions"]["ask"]
        for required_ask in (
            "command(git commit *)",
            "command(git push *)",
            "command(git -* push *)",
            "command(git switch *)",
            "command(git branch -D *)",
            "command(pip3 install *)",
            "command(uv add *)",
            "command(go get *)",
            "command(go install *)",
            "command(go mod tidy)",
            "command(npm ci)",
        ):
            self.assertIn(required_ask, asklist)

        denylist = settings["permissions"]["deny"]
        for disallowed_deny in (
            "command(git push * main*)",
            "command(git push * master*)",
            "command(git -* push * main*)",
            "command(git -* push * master*)",
            "command(git push * main)",
            "command(git push * master)",
            "command(git push * *:main)",
            "command(git push * *:master)",
            "command(git push * *refs/heads/main)",
            "command(git push * *refs/heads/master)",
            "command(git -* push * main)",
            "command(git -* push * master)",
            "command(git -* push * *:main)",
            "command(git -* push * *:master)",
            "command(git -* push * *refs/heads/main)",
            "command(git -* push * *refs/heads/master)",
        ):
            self.assertNotIn(disallowed_deny, denylist)

        for expected_deny in (
            "command(sudo *)",
            "command(rm -rf /)",
            "command(*rm *--no-preserve-root*)",
            "command(git push --force *)",
            "command(git push --force-with-lease*)",
            "command(git push --force-if-includes*)",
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

    def test_all_tracked_json_yaml_and_toml_files_parse_cleanly(self) -> None:
        raw_output = subprocess.check_output(
            ["git", "ls-files", "-z", "*.json", "*.yml", "*.yaml", "*.toml"],
            cwd=MONOREPO_ROOT,
            text=False,
        )
        rel_paths = sorted(item.decode("utf-8") for item in raw_output.split(b"\0") if item)
        json_paths = [rel for rel in rel_paths if rel.endswith(".json")]
        yaml_paths = [rel for rel in rel_paths if rel.endswith((".yml", ".yaml"))]
        toml_paths = [rel for rel in rel_paths if rel.endswith(".toml")]
        self.assertGreater(len(json_paths), 0)
        self.assertGreater(len(yaml_paths), 0)
        self.assertGreater(len(toml_paths), 0)

        for rel_path in json_paths:
            with self.subTest(path=rel_path):
                parsed_json: Any = json.loads((MONOREPO_ROOT / rel_path).read_text(encoding="utf-8"))
                self.assertIsInstance(parsed_json, (dict, list))

        for rel_path in yaml_paths:
            with self.subTest(path=rel_path):
                parsed_yaml: Any = yaml.safe_load((MONOREPO_ROOT / rel_path).read_text(encoding="utf-8"))
                self.assertIsInstance(parsed_yaml, (dict, list))

        for rel_path in toml_paths:
            with self.subTest(path=rel_path):
                parsed_toml = tomllib.loads((MONOREPO_ROOT / rel_path).read_text(encoding="utf-8"))
                self.assertIsInstance(parsed_toml, dict)


if __name__ == "__main__":
    unittest.main()
