"""Check interruption recovery at both atomic publication sites."""

import os
from pathlib import Path
import shlex
import signal

from test_codex_setup import InstallerFixture


class SetupStagingTests(InstallerFixture):
    def interrupt_publication(self, destination, env_overrides=None):
        commands = self.home / "test-commands"
        commands.mkdir()
        move = commands / "mv"
        move.write_text(
            "#!/usr/bin/env bash\n"
            f'if [[ "${{@: -1}}" == {shlex.quote(str(destination))} ]]; then\n'
            '  kill -KILL "$PPID"\n'
            '  exit 1\n'
            'fi\n'
            'exec /usr/bin/mv "$@"\n'
        )
        move.chmod(0o755)
        merged_env = {"PATH": f'{commands}:{os.environ["PATH"]}'}
        if env_overrides:
            merged_env.update(env_overrides)
        result = self.run_setup(env_overrides=merged_env)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)
        return self.get_backup()

    def test_rule_stage_is_cleaned_after_interrupted_publication(self):
        rules = self.checkout / "antigravity/.agents/rules"
        destination = rules / "shared-standards.md"
        destination.write_text("previous rule\n")
        before_names = set(rules.iterdir())

        backup = self.interrupt_publication(destination)
        self.assert_success("--rollback", backup)

        self.assertEqual(destination.read_text(), "previous rule\n")
        self.assertEqual(set(rules.iterdir()), before_names)

    def test_role_stage_is_cleaned_before_restoring_symlinked_agents_parent(self):
        original = self.home / "original-agents"
        original.mkdir()
        preserved = original / "local-role.toml"
        preserved.write_text("local role\n")
        agents = self.home / ".codex/agents"
        agents.parent.mkdir()
        agents.symlink_to(original, target_is_directory=True)

        backup = self.interrupt_publication(
            agents / "reviewer.toml",
            env_overrides={"ACTIVE_HARNESSES": "antigravity,codex"},
        )
        self.assert_success("--rollback", backup)

        self.assertTrue(agents.is_symlink())
        self.assertEqual(agents.readlink(), original)
        self.assertEqual(set(original.iterdir()), {preserved})
        self.assertEqual(preserved.read_text(), "local role\n")

    def test_symlinked_home_rollback_cleans_stage_record(self):
        link_home = self.checkout.parent / "link-home"
        link_home.symlink_to(self.home, target_is_directory=True)
        rules = self.checkout / "antigravity/.agents/rules"
        destination = rules / "shared-standards.md"
        destination.write_text("previous rule\n")
        before_names = set(rules.iterdir())

        backup = self.interrupt_publication(destination, env_overrides={"HOME": str(link_home)})
        self.assert_success("--rollback", backup, env_overrides={"HOME": str(link_home)})

        self.assertEqual(destination.read_text(), "previous rule\n")
        self.assertEqual(set(rules.iterdir()), before_names)
