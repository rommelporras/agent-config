"""Lifecycle, precedence, isolation, and rollback tests for active harnesses."""

import os
from pathlib import Path
from test_codex_setup import InstallerFixture


class HarnessLifecycleTests(InstallerFixture):
    def test_default_absent_harnesses_env_runs_agy_only(self):
        self.assertFalse((self.checkout / ".local/harnesses.env").exists())

        dry = self.assert_success("--dry-run")
        self.assertIn("Active: antigravity", dry)
        self.assertEqual(list(self.home.iterdir()), [])

        out = self.assert_success()
        self.assertIn("Active: antigravity", out)
        self.assertTrue((self.home / ".gemini/config/agents").is_symlink())
        self.assertTrue((self.home / ".gemini/config/rules").is_symlink())
        self.assertTrue((self.home / ".gemini/config/skills/design-spec").is_symlink())
        self.assertTrue((self.checkout / "antigravity/.agents/rules/shared-standards.md").is_file())

        self.assertFalse((self.home / ".codex").exists())
        self.assertFalse((self.home / ".agents").exists())
        self.assertFalse((self.home / ".claude").exists())

        backup = self.get_backup()
        self.assertEqual((backup / "active_harnesses").read_text().strip(), "antigravity")
        self.assertFalse((backup / "codex_home").exists())

        self.assertEqual(self.run_setup("--check").returncode, 0)
        self.assert_success("--rollback", backup)
        self.assertFalse((self.home / ".gemini/config/agents").exists())
        self.assertFalse((self.checkout / "antigravity/.agents/rules/shared-standards.md").exists())

    def test_harnesses_env_file_parsing_and_precedence(self):
        local_dir = self.checkout / ".local"
        local_dir.mkdir(exist_ok=True)
        marker = self.home / "pwned"
        (local_dir / "harnesses.env").write_text(
            f'# $(touch {marker})\n'
            f'# CLAUDE_PLAN_NOTE="private note"\n'
            'export ACTIVE_HARNESSES="antigravity, codex" # inline comment\n',
            encoding="utf-8",
        )

        dry = self.assert_success("--dry-run")
        self.assertIn("Active: antigravity codex", dry)
        self.assertFalse(marker.exists())

        env_override = self.assert_success(
            "--dry-run", env_overrides={"ACTIVE_HARNESSES": "codex"}
        )
        self.assertIn("Active: codex", env_override)

        cli_override = self.assert_success(
            "--dry-run", "--harnesses=claude", env_overrides={"ACTIVE_HARNESSES": "codex"}
        )
        self.assertIn("Active: claude", cli_override)

        cli_space = self.assert_success("--dry-run", "--harnesses", "antigravity claude")
        self.assertIn("Active: antigravity claude", cli_space)

    def test_harnesses_validation_and_error_cases(self):
        local_dir = self.checkout / ".local"
        local_dir.mkdir(exist_ok=True)
        (local_dir / "harnesses.env").write_text('ACTIVE_HARNESSES="antigravity"\n')

        bad_invocations = [
            (["--harnesses="], None),
            (["--harnesses", ""], None),
            (["--harnesses", " , "], None),
            (["--harnesses", "antigravity,kiro"], None),
            (["--harnesses", "bogus"], None),
            (["--dry-run"], {"ACTIVE_HARNESSES": ""}),
            (["--dry-run"], {"ACTIVE_HARNESSES": "bogus"}),
        ]
        for args, env_ovr in bad_invocations:
            with self.subTest(args=args, env=env_ovr):
                res = self.run_setup(*args, env_overrides=env_ovr)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertEqual(list(self.home.iterdir()), [])

        # Symlinked or directory .local/harnesses.env must be rejected without sourcing.
        env_file = local_dir / "harnesses.env"
        env_file.unlink()
        target = self.home / "outside.env"
        target.write_text('ACTIVE_HARNESSES="antigravity"\n')
        env_file.symlink_to(target)
        res_sym = self.run_setup("--dry-run")
        self.assertEqual(res_sym.returncode, 1)
        env_file.unlink()
        target.unlink()

        env_file.mkdir()
        res_dir = self.run_setup("--dry-run")
        self.assertEqual(res_dir.returncode, 1)
        env_file.rmdir()

        # Explicit empty ACTIVE_HARNESSES="" in .local/harnesses.env must abort.
        env_file.write_text('ACTIVE_HARNESSES=""\n')
        self.assertEqual(self.run_setup("--dry-run").returncode, 1)

        # Comments-only .local/harnesses.env falls back to antigravity default.
        env_file.write_text('# only notes\n# CLAUDE_PLAN_NOTE="ok"\n')
        self.assertIn("Active: antigravity", self.assert_success("--dry-run"))

    def test_inactive_harnesses_skipped_and_existing_symlinks_untouched(self):
        codex_agents_md = self.home / ".codex/AGENTS.md"
        codex_agents_md.parent.mkdir(parents=True)
        codex_custom = self.home / "custom-codex-agents.md"
        codex_custom.write_text("keep codex\n")
        codex_agents_md.symlink_to(codex_custom)

        claude_md = self.home / ".claude/CLAUDE.md"
        claude_md.parent.mkdir(parents=True)
        claude_custom = self.home / "custom-claude.md"
        claude_custom.write_text("keep claude\n")
        claude_md.symlink_to(claude_custom)

        # AGY-only mode leaves Codex and Claude targets untouched and reports converged.
        self.assert_success()
        self.assertEqual(self.run_setup("--check").returncode, 0)
        self.assertEqual(codex_agents_md.readlink(), codex_custom)
        self.assertEqual(claude_md.readlink(), claude_custom)
        self.assertTrue((self.checkout / "codex/AGENTS.md").exists())
        self.assertTrue((self.checkout / "claude/CLAUDE.md").exists())

        # Codex-only mode leaves Antigravity untouched and does not generate shared-standards.md.
        generated_rule = self.checkout / "antigravity/.agents/rules/shared-standards.md"
        generated_rule.unlink()
        agy_agents = self.home / ".gemini/config/agents"
        if agy_agents.is_symlink() or agy_agents.exists():
            agy_agents.unlink()
        agy_agents.parent.mkdir(parents=True, exist_ok=True)
        agy_custom = self.home / "custom-agy-agents"
        agy_custom.mkdir()
        agy_agents.symlink_to(agy_custom)

        self.assert_success("--harnesses", "codex")
        self.assertEqual(self.run_setup("--check", "--harnesses", "codex").returncode, 0)
        self.assertEqual(agy_agents.readlink(), agy_custom)
        self.assertFalse(generated_rule.exists())
        self.assertEqual(claude_md.readlink(), claude_custom)

    def test_claude_path_isolation_guards(self):
        # When claude is inactive, ~/.claude is forbidden.
        res_inactive = self.run_setup(
            "--dry-run",
            "--harnesses",
            "antigravity,codex",
            env_overrides={"CODEX_HOME": str(self.home / ".claude/codex")},
        )
        self.assertEqual(res_inactive.returncode, 1)
        self.assertIn("forbidden", res_inactive.stderr.lower())

        # Even when claude IS active, CODEX_HOME inside ~/.claude is rejected.
        res_codex_in_claude = self.run_setup(
            "--dry-run",
            "--harnesses",
            "antigravity,codex,claude",
            env_overrides={"CODEX_HOME": str(self.home / ".claude/codex")},
        )
        self.assertEqual(res_codex_in_claude.returncode, 1)
        self.assertIn("claude path", res_codex_in_claude.stderr.lower())

        # Even when claude IS active, Antigravity parent redirected into ~/.claude is rejected.
        claude_dir = self.home / ".claude"
        claude_dir.mkdir()
        gemini_dir = self.home / ".gemini"
        gemini_dir.mkdir()
        (gemini_dir / "config").symlink_to(claude_dir, target_is_directory=True)
        res_agy_in_claude = self.run_setup("--dry-run", "--harnesses", "antigravity,claude")
        self.assertEqual(res_agy_in_claude.returncode, 1)

    def test_claude_opt_in_lifecycle_dry_run_check_install_and_rollback(self):
        claude_dir = self.home / ".claude"
        (claude_dir / "projects").mkdir(parents=True)
        (claude_dir / "projects/session.jsonl").write_text("{}\n")
        (claude_dir / "history.jsonl").write_text("history\n")
        (claude_dir / ".credentials.json").write_text("{}\n")
        (claude_dir / "settings.local.json").write_text('{"local": true}\n')

        legacy_skills = self.home / "legacy-claude-skills"
        legacy_skills.mkdir()
        (claude_dir / "skills").symlink_to(legacy_skills, target_is_directory=True)

        dry = self.assert_success("--dry-run", "--harnesses", "antigravity,claude")
        self.assertIn("WRONG_SYMLINK", dry)
        self.assertTrue((claude_dir / "skills").is_symlink())
        self.assertFalse((claude_dir / "CLAUDE.md").exists())

        check_drift = self.run_setup("--check", "--harnesses", "antigravity,claude")
        self.assertEqual(check_drift.returncode, 2, check_drift.stdout + check_drift.stderr)

        self.assert_success("--harnesses", "antigravity,claude")
        self.assertEqual(self.run_setup("--check", "--harnesses", "antigravity,claude").returncode, 0)

        # Runtime files preserved untouched.
        self.assertEqual((claude_dir / "projects/session.jsonl").read_text(), "{}\n")
        self.assertEqual((claude_dir / "history.jsonl").read_text(), "history\n")
        self.assertEqual((claude_dir / ".credentials.json").read_text(), "{}\n")
        self.assertEqual((claude_dir / "settings.local.json").read_text(), '{"local": true}\n')

        # Per-file/dir symlinks.
        for name in ("CLAUDE.md", "settings.json", "statusline-command.sh", "hooks", "agents", "output-styles"):
            dst = claude_dir / name
            self.assertTrue(dst.is_symlink(), f"Expected symlink: {dst}")
            self.assertEqual(dst.resolve(strict=True), (self.checkout / "claude" / name).resolve(strict=True))

        # Per-file rules.
        self.assertTrue((claude_dir / "rules").is_dir())
        self.assertFalse((claude_dir / "rules").is_symlink())
        self.assertEqual(
            (claude_dir / "rules/shared-standards.md").resolve(strict=True),
            (self.checkout / "shared/AGENTS.md").resolve(strict=True),
        )
        for rule in (self.checkout / "claude/rules").glob("*.md"):
            self.assertEqual(
                (claude_dir / "rules" / rule.name).resolve(strict=True),
                rule.resolve(strict=True),
            )

        # Per-skill symlinks (claude/skills/* + shared/skills/* -> 18 total)
        # and AGY skills (6 + 15 -> 21 total).
        self.assertTrue((claude_dir / "skills").is_dir())
        self.assertFalse((claude_dir / "skills").is_symlink())
        claude_skill_links = [p for p in (claude_dir / "skills").iterdir() if p.is_symlink()]
        self.assertEqual(len(claude_skill_links), 18)
        agy_skill_links = [p for p in (self.home / ".gemini/config/skills").iterdir() if p.is_symlink()]
        self.assertEqual(len(agy_skill_links), 21)
        for skill_root in (self.checkout / "claude/skills", self.checkout / "shared/skills"):
            for skill in skill_root.iterdir():
                if skill.is_dir():
                    link = claude_dir / "skills" / skill.name
                    self.assertTrue(link.is_symlink(), f"Expected skill symlink: {link}")
                    self.assertEqual(link.resolve(strict=True), skill.resolve(strict=True))

        # Rollback restores legacy skills symlink and keeps runtime files.
        backup = self.get_backup()
        self.assertEqual((backup / "active_harnesses").read_text().strip(), "antigravity claude")
        self.assertFalse((backup / "codex_home").exists())

        # Rollback skips CODEX_HOME validation when codex is inactive in active_harnesses.
        self.assert_success(
            "--rollback",
            backup,
            env_overrides={"CODEX_HOME": "/outside/home/should-be-ignored"},
        )
        self.assertEqual((claude_dir / "skills").readlink(), legacy_skills)
        self.assertFalse((claude_dir / "CLAUDE.md").exists())
        self.assertFalse((claude_dir / "rules").exists())
        self.assertEqual((claude_dir / "projects/session.jsonl").read_text(), "{}\n")

    def test_claude_root_symlink_or_file_and_conflicts_rejected_without_mutation(self):
        outside = self.home / "outside-claude"
        outside.mkdir()
        claude_dir = self.home / ".claude"
        claude_dir.symlink_to(outside, target_is_directory=True)

        for args in [("--dry-run",), ("--check",), ()]:
            res = self.run_setup(*args, "--harnesses", "claude")
            self.assertEqual(res.returncode, 1)
            self.assertIn("CONFLICT", res.stderr)
            self.assertEqual(list(outside.iterdir()), [])
        claude_dir.unlink()

        claude_dir.write_text("not a dir\n")
        for args in [("--dry-run",), ("--check",), ()]:
            res = self.run_setup(*args, "--harnesses", "claude")
            self.assertEqual(res.returncode, 1)
            self.assertIn("CONFLICT", res.stderr)
        claude_dir.unlink()

        claude_dir.mkdir()
        (claude_dir / "hooks").mkdir()
        res_hooks_dir = self.run_setup("--harnesses", "claude")
        self.assertEqual(res_hooks_dir.returncode, 1)
        self.assertIn("CONFLICT", res_hooks_dir.stderr)

    def test_rollback_rejects_claude_backup_move_nested_symlinks_and_tampered_harnesses(self):
        self.assert_success("--harnesses", "antigravity,claude")
        backup = self.get_backup()
        items_dir = backup / "items"
        dummy = items_dir / "1_dummy"
        dummy.write_text("x\n")

        claude_dir = self.home / ".claude"
        bad_manifests = [
            f"BACKUP_MOVE\t{claude_dir}\t{dummy}\trelocated\n",
            f"CREATED_DIR\t{claude_dir / 'hooks'}\t\tclaude-hooks\n",
            f"CREATED_SYMLINK\t{claude_dir / 'skills/nested/sub'}\t{self.checkout / 'shared/skills/ship'}\tlinked\n",
            f"CREATED_SYMLINK\t{claude_dir / 'skills/..'}\t{self.checkout / 'shared/skills/ship'}\tlinked\n",
            f"CREATED_SYMLINK\t{claude_dir / 'rules/nested/r.md'}\t{self.checkout / 'shared/AGENTS.md'}\tlinked\n",
            f"CREATED_SYMLINK\t{self.home / '.gemini/config/skills/a/b'}\t{self.checkout / 'shared/skills/ship'}\tlinked\n",
            f"CREATED_SYMLINK\t{self.home / '.codex/AGENTS.md'}\t{self.checkout / 'codex/AGENTS.md'}\tlinked\n",
        ]
        manifest = backup / "manifest.tsv"
        orig_manifest = manifest.read_text()
        for row in bad_manifests:
            with self.subTest(row=row.strip()):
                manifest.write_text("ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n" + row)
                res = self.run_setup("--rollback", backup)
                self.assertEqual(res.returncode, 1)
                self.assertIn("Disallowed rollback destination", res.stderr)
        manifest.write_text(orig_manifest)
        dummy.unlink()

        # Tampered active_harnesses rejected (invalid token, symlink, hardlink).
        ah_file = backup / "active_harnesses"
        orig_ah = ah_file.read_text()
        ah_file.write_text("antigravity bogus\n")
        self.assertEqual(self.run_setup("--rollback", backup).returncode, 1)

        ah_file.unlink()
        other = self.home / "other-ah"
        other.write_text(orig_ah)
        ah_file.symlink_to(other)
        self.assertEqual(self.run_setup("--rollback", backup).returncode, 1)
        ah_file.unlink()

        os.link(other, ah_file)
        self.assertEqual(self.run_setup("--rollback", backup).returncode, 1)
        ah_file.unlink()
        other.unlink()
        ah_file.write_text(orig_ah)

        # Valid rollback completes cleanly once restored.
        self.assert_success("--rollback", backup)

    def test_historical_backup_without_active_harnesses_forbids_claude(self):
        legacy_backup = self.home / ".agent-config-backup/setup-legacy-no-ah"
        legacy_backup.mkdir(parents=True)
        (legacy_backup / "manifest.tsv").write_text(
            "ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n"
            f"CREATED_SYMLINK\t{self.home / '.claude/CLAUDE.md'}\t{self.checkout / 'claude/CLAUDE.md'}\tlinked\n"
        )
        res = self.run_setup("--rollback", legacy_backup)
        self.assertEqual(res.returncode, 1)
        self.assertIn("Disallowed rollback destination", res.stderr)

    def test_all_three_harnesses_converge_with_expected_skill_counts(self):
        self.assert_success("--harnesses", "antigravity,codex,claude")
        self.assertEqual(self.run_setup("--check", "--harnesses", "antigravity,codex,claude").returncode, 0)
        self.assertEqual(len(list((self.home / ".gemini/config/skills").iterdir())), 21)
        self.assertEqual(len(list((self.home / ".agents/skills").iterdir())), 15)
        self.assertEqual(len(list((self.home / ".claude/skills").iterdir())), 18)
        self.assert_success("--rollback", self.get_backup())
        self.assertFalse((self.home / ".claude").exists())

    def test_glob_characters_in_harnesses_are_rejected(self):
        local_dir = self.checkout / ".local"
        local_dir.mkdir(exist_ok=True)
        for args, env_ovr, file_text in [
            (["--dry-run", "--harnesses", "c*"], None, None),
            (["--dry-run", "--harnesses", "a*"], None, None),
            (["--dry-run", "--harnesses", "antigravity\nbogus"], None, None),
            (["--dry-run"], {"ACTIVE_HARNESSES": "c*"}, None),
            (["--dry-run"], {"ACTIVE_HARNESSES": "antigravity\nbogus"}, None),
            (["--dry-run"], None, 'ACTIVE_HARNESSES="c*"\n'),
        ]:
            env_file = local_dir / "harnesses.env"
            if file_text is not None:
                env_file.write_text(file_text, encoding="utf-8")
            elif env_file.exists():
                env_file.unlink()
            with self.subTest(args=args, env=env_ovr, file_text=file_text):
                res = self.run_setup(*args, env_overrides=env_ovr)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertEqual(list(self.home.iterdir()), [])

    def test_fresh_home_agy_rollback_removes_gemini_config_dir(self):
        self.assert_success()
        backup = self.get_backup()
        manifest_text = (backup / "manifest.tsv").read_text(encoding="utf-8")
        config_line = f"CREATED_DIR\t{self.home / '.gemini/config'}\t"
        skills_line = f"CREATED_DIR\t{self.home / '.gemini/config/skills'}\t"
        self.assertIn(config_line, manifest_text)
        self.assertIn(skills_line, manifest_text)
        self.assertLess(manifest_text.index(config_line), manifest_text.index(skills_line))

        self.assert_success("--rollback", backup)
        self.assertFalse((self.home / ".gemini/config").exists())

    def test_agy_skills_discovered_dynamically_and_collision_rejected(self):
        extra_skill = self.checkout / "antigravity/skills/custom-extra"
        extra_skill.mkdir(parents=True)
        (extra_skill / "SKILL.md").write_text("---\nname: custom-extra\ndescription: extra skill\n---\n")

        self.assert_success()
        linked = self.home / ".gemini/config/skills/custom-extra"
        self.assertTrue(linked.is_symlink())
        self.assertEqual(linked.resolve(strict=True), extra_skill.resolve(strict=True))

        colliding_skill = self.checkout / "antigravity/skills/ship"
        colliding_skill.mkdir(parents=True)
        (colliding_skill / "SKILL.md").write_text("---\nname: ship\ndescription: colliding skill\n---\n")
        res = self.run_setup("--dry-run")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("collision", res.stderr.lower())
