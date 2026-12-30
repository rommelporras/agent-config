"""Shared isolated checkout fixture for root setup.sh tests."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT_SKILL_TEMPLATES = {
    "checkpointed-code-audit": "checkpoint-spec.md",
    "checkpointed-slice-executor": "checkpoint-plan.md",
}

RETIRED_EXPLORER_TOML = b"""name = "explorer"
description = "Fast read-only codebase search, symbol tracing, caller lookups, and dependency mapping."
model = "gpt-6.2-sol"
model_reasoning_effort = "low"
sandbox_mode = "read-only"
developer_instructions = \"\"\"
Operate strictly read-only: never modify files or run mutating commands.

- Follow `$investigate-first` when tracing ambiguous failures: separate observed symptoms from inferred causes, locate exact `file:line` callers and entry points, and stop once evidence answers the question.
- Return concise, factual findings with exact file paths, symbol names, and line numbers.
\"\"\"
"""


class InstallerFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=REPO_ROOT)
        self.addCleanup(temporary.cleanup)
        self.checkout = Path(temporary.name) / "checkout"
        self.home = Path(temporary.name) / "home"
        self.home.mkdir()
        self.config = self.home / ".codex/config.toml"
        self.checkout.mkdir()
        shutil.copy2(REPO_ROOT / "setup.sh", self.checkout / "setup.sh")
        shutil.copy2(REPO_ROOT / "harnesses.env.example", self.checkout / "harnesses.env.example")
        shutil.copytree(REPO_ROOT / "scripts", self.checkout / "scripts", symlinks=True)
        for name in ("codex", "shared", "claude"):
            shutil.copytree(REPO_ROOT / name, self.checkout / name, symlinks=True)

        antigravity = self.checkout / "antigravity"
        for directory in (".agents/agents", ".agents/rules", ".local"):
            (antigravity / directory).mkdir(parents=True)
        (antigravity / ".agents/rules/antigravity-workflow.md").touch()
        for filename in ("global-hooks.json", "mcp_config.json"):
            (antigravity / ".local" / filename).write_text("{}\n")
        for name in ("commit", "milestone-signoff", "react-vite-ts", "retro", "in-your-own-words"):
            skill_dir = antigravity / "skills" / name
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(f"---\nname: {name}\ndescription: fixture\n---\n")
        shutil.copytree(
            REPO_ROOT / "antigravity/skills/design-spec",
            antigravity / "skills/design-spec",
            symlinks=True,
        )

    def run_setup(self, *arguments, env_overrides=None):
        env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}
        if env_overrides:
            env.update(env_overrides)
        return subprocess.run(
            [self.checkout / "setup.sh", *arguments],
            cwd=self.checkout,
            env=env,
            text=True, capture_output=True, timeout=15,
        )

    def assert_success(self, *arguments, env_overrides=None):
        result = self.run_setup(*arguments, env_overrides=env_overrides)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def get_backup(self):
        backups = list((self.home / ".agent-config-backup").glob("setup-*"))
        self.assertEqual(len(backups), 1)
        return backups[0]
