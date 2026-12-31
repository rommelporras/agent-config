# Changelog

All notable changes to this project will be documented here.

Format based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [v0.5.1](https://github.com/rommelporras/agent-config/releases/tag/v0.5.1) - 2026-12-31

### Changed
- **Code modularity & static guardrails**: Split `learn-brain-sweep` (`proposal_schema.py`, `outbox.py`) and 4 legacy `tests/test_brain_sweep/` files under 400 lines, driving `LEGACY_LINE_CEILINGS` in `tests/test_file_size_ratchet.py` to empty; removed all `# noqa: C901` suppressions repo-wide (`0` remaining); renamed `usage_analyzer/helpers.py` to `parsing.py` and replaced opaque variable names across `usage_analyzer/` and `repo_map.py`; expanded `mypy` coverage in CI, `README.md`, and `/ship` to 38 source files.
- **Claude hook & test modularity**: Extracted command-substitution checks from `claude/hooks/bash-write-protect.sh` into `claude/hooks/lib/bash_write_protect_subst.sh` with fail-closed `exit 2` loading, and split `tests/test_claude_config.py` into `claude_hook_fixture.py`, `test_claude_config.py`, and `test_claude_hooks.py`.
- **Host-scoped PR workflow & `/ship` fallback**: Scoped automated PR and parallel-worktree workflows in `shared/AGENTS.md` (with `claude/CLAUDE.md` and `claude/skills/commit/SKILL.md` aligned) to `github.com` remotes while keeping non-GitHub remotes on the active branch by default; added a protected-`main` PR fallback to `.agents/skills/ship/SKILL.md` and a retro drift guard.
- **Documentation & tracker hygiene**: Fixed stale paths, push-policy wording, and skill documentation across 10 Markdown files, and marked Desktop GUI `Ask #4` complete in `antigravity/docs/desktop-permissions.md`.

### Fixed
- **`learn-brain-sweep` hardening & typing**: Added symlink and non-dict JSON guards to `sanitizer.py` blocklist loading, tightened `outbox._is_valid_retry_proposal` with `TypeGuard`, and resolved 6 test `mypy` errors.

## [v0.5.0](https://github.com/rommelporras/agent-config/releases/tag/v0.5.0) - 2026-12-31

### Added
- **Cross-surface `/learn-brain-sweep` skill (`.agents/skills/learn-brain-sweep/`)**: Added explicit-only, privilege-separated scanner and publisher (`scan_brain_sessions.py`) with closed-schema validation, blind privacy verifier gating, `0600` local digest default, opt-in private-repo GitHub Issue publishing, and state/outbox locking (`tests/test_brain_sweep/`).
- **CI & static-quality ratchet**: Added PR/push verification workflow (`.github/workflows/ci.yml`), `ruff`, strict `mypy` (19 source files), and a 450-line file-size ratchet (`tests/test_file_size_ratchet.py`).
- **Skills & metadata budgets**: Added `correct`, `blast-radius`, and `humanizer` skills (renaming `semantic-review-refactor` to `diff-review` and adding `pstack` guide), dual deployed-header always-on rule budget gates (`< 3,300` global / `< 4,000` combined est. tokens), a `< 2,500` est. token global AGY skill metadata budget test, Desktop `Ask #4` (`gh` PR/release mutations with `-R`/`--repo` matching), and Codex explicit-only `agents/openai.yaml` gating for `ship`, `handoff`, `no-comments`, and `correct`.

### Changed
- **Modularized scripts & tests**: Split `learn-brain-sweep`, `antigravity/tests/test_suite.py` (into 9 modules), `setup.sh` (into 6 libs), `tests/test_codex_setup.py`, `analyze_usage.py` (`usage_analyzer/`), `claude/hooks/bash-write-protect.sh`, and `antigravity/setup.sh` so zero script monoliths remain on `LEGACY_LINE_CEILINGS`.
- **Policy & workflow governance**: Permitted offline/read-only `agy` validation subcommands (`agy plugin validate`, `agy agents`, `agy --version`, `RUN_LIVE_AGY_TESTS=1 ./antigravity/tests/run_tests.sh`) while keeping prompt/interactive `agy` sessions denied; required `TL;DR` bookends, undraft-before-ready PRs, linked worktrees, autonomous warning triage, and direct AGY-only reviewer delegation.
- **Docs & cleanup**: Synced Desktop 2.0 `AGENT → Permissions` paths, `.agents/skills/ship/SKILL.md` verification gate with CI, `antigravity/AGENTS.md`, `commit`/`milestone-signoff`/`retro` skill paths, and `UPSTREAM.md` provenance notes; made `shared/skills/blast-radius/SKILL.md` harness-neutral; removed completed `docs/superpowers/plans/2026-12-30-*.md` files.

### Fixed
- **Installer & hook hardening**: Hardened `setup.sh` globbing, rollback staging, parent ordering, newline parsing, and AGY skill discovery; hardened Claude `PreToolUse` hooks (`protect-sensitive.sh`, `scan-secrets.sh`, `bash-write-protect.sh` with fail-closed helper loading) and statusline validation.
- **`learn-brain-sweep` live accuracy & privacy**: Excluded home-internal paths and tracked `agent-config` path stems from auto-extracted blocklist terms (using token-boundary matching and preserving explicit `.local/privacy-blocklist.txt` entries); restricted `is_self_audit_session` to user/sentinel/command invocations; added FIFO parallel-turn `DONE`-status `permission_denials` tracking with line-anchored `FAILED_EXIT_CODE_RE`; counted overlapping ranges only in `duplicate_reads`; stripped XML metadata and redacted case-insensitive Linux/WSL/Windows home prefixes in `user_snippets`; filtered long imperative task constraints and reset error clusters across `USER_INPUT`.
- **`usage_analyzer` & `agy` deny parity**: Rejected mutating `find` flags in `_is_read_only_call`, rejected negative `--limit` on CLI and API, fixed overlapping-only `duplicate_reads` counts, and closed `agy` deny regex bypasses (flags, wrappers, subshells, multiline chains).

## [v0.4.0](https://github.com/rommelporras/agent-config/releases/tag/v0.4.0) - 2026-12-28

### Added
- **Opt-in Claude Code harness (`claude/`)**: Imported `rommelporras/claude-config` with full git history via `git subtree add` and modernized it against `shared/AGENTS.md`, enabling native Claude Code `sandbox`, expanded `permissions.deny`, fail-closed `PreToolUse` hooks (`protect-sensitive.sh`, `scan-secrets.sh`, `bash-write-protect.sh`), per-skill symlinks, and `tests/test_claude_config.py`.
- **Active-harness lifecycle (`setup.sh`)**: Added `harnesses.env.example` (defaulting to `ACTIVE_HARNESSES="antigravity"`), gitignored `.local/harnesses.env` parsing, `--harnesses` CLI override, inactive-harness skipping, opt-in `~/.claude` isolation/rollback guards, `SessionStart` mode surfacing (`AGY-only`, `AGY+Codex`, `AGY+Claude`, `AGY+Codex+Claude`), and `tests/test_harness_lifecycle.py`.
- **Shared skills**: Added `python-systems-sre`, `no-comments`, `checkpointed-code-audit`, and `checkpointed-slice-executor`, and promoted 6 harness-agnostic skills (`investigate-first`, `migration`, `safe-refactor`, `semantic-review-refactor`, `spec-plan-critic`, `surgical-patch`) from `codex/skills/` into `shared/skills/` (13 shared skills linked per-skill across active harnesses).

### Changed
- **Workflow & delivery governance (`shared/AGENTS.md`, `antigravity-workflow.md`)**: Standardized PR-only delivery to `main`, untrusted public-issue/PR review policy, cross-harness `agy` CLI invocation restriction, mode-aware `handoff`/`milestone-signoff` workflows, and shared spec/plan verification gates.
- **Documentation**: Streamlined root `README.md` for readability and synced `claude/README.md`, `antigravity/README.md`, `antigravity/AGENTS.md`, and `antigravity/docs/{TODO,architecture-and-safety,cheatsheet}.md`.

### Fixed
- Hardened `python-systems-sre` retry, non-reaping process-group cleanup, and I/O/Kubernetes guards, tightened fail-fast release gates in `shared/skills/ship`, and fixed a backup-dir flake in `tests/test_antigravity_settings.py`.

## [v0.3.1](https://github.com/rommelporras/agent-config/releases/tag/v0.3.1) - 2026-12-07

### Added
- Key-level merge in `setup.sh` for `~/.gemini/antigravity-cli/settings.json` (`0600`), syncing `enableTerminalSandbox`, `permissions`, and `statusLine` (with `command` resolved to `antigravity/statusline/statusline.sh`) while preserving `agy` runtime keys (`model`, `orchestrator`, `trustedWorkspaces`) with `--check`/`--dry-run`, preflight, and rollback support.
- Regression suite in `tests/test_antigravity_settings.py` covering fresh seeding, runtime-key preservation, relative/absolute symlink replacement, `0644` mode drift + rollback, invalid/non-dict JSON rejection, FIFO detection, and parent-file conflicts.

### Changed
- Updated `README.md`, `antigravity/AGENTS.md`, `antigravity/docs/architecture-and-safety.md`, and `antigravity/docs/cheatsheet.md` to document the `python3` prerequisite, `0600` key-merged `settings.json` wiring, and `../setup.sh` monorepo commands.

## [v0.3.0](https://github.com/rommelporras/agent-config/releases/tag/v0.3.0) - 2026-12-07

### Added
- Global `/ship` (`$ship`) skill in `shared/skills/ship/SKILL.md` linked via `setup.sh` for `feature/*` PR/CI/merge workflows and SemVer/`CHANGELOG.md`/tag/GitHub Release shipping on `main`, while preserving repo-local `.agents/skills/ship/SKILL.md` precedence inside `agent-config`.
- Global `/handoff` (`$handoff`) skill in `shared/skills/handoff/SKILL.md` plus `§7 Cross-Agent Continuity` in `shared/AGENTS.md` for session-start `HANDOFF.md`/`TODO.md` checks, live checklist updates, `<60`-line handoff snapshots, and post-merge cleanup.
- Copy-paste Antigravity Desktop UI rules and manual sync tracker in `antigravity/docs/desktop-permissions.md`.

### Changed
- Updated `antigravity/settings/settings.json` to move non-force `main`/`master` `git push` from `deny` to `ask` (retaining `--force`, `-f`, `--force-with-lease`, `--force-if-includes`, `+` refspecs, `git clean -f`, and `git reset --hard` in `deny`), add read-only `/handoff`/`/ship` git allow rules, and gate `gh pr create/merge` and `gh release create` under `ask`.
- Strengthened spec, review, and security workflows across `shared/AGENTS.md`, `antigravity/.agents/rules/antigravity-workflow.md`, `design-spec`, `spec-plan-critic`, `surgical-patch`, `retro`, `go-systems-security` (`linux-fs-toctou.md`, `subprocess-git.md`), and `react-vite-ts` (`untrusted-ui-and-api.md`).
- Deduplicated Desktop regexes from `antigravity/docs/desktop-app.md`, synced skill/doc indexes (`README.md`, `antigravity/AGENTS.md`, `antigravity/README.md`, `antigravity/docs/cheatsheet.md`, `antigravity/docs/architecture-and-safety.md`), and generalized `shared/skills/*` test discovery in `tests/test_codex_setup.py` and `antigravity/tests/test_suite.py`.

### Fixed
- Resolved `/ship` and `/handoff` permission precedence overlaps in `antigravity/settings/settings.json` and synced `allow`/`ask` documentation in `antigravity/docs/architecture-and-safety.md`.

## [v0.2.0](https://github.com/rommelporras/agent-config/releases/tag/v0.2.0) - 2026-12-03

### Added
- Repo-local `/ship` release workflow in `.agents/skills/ship/SKILL.md`.
- `./setup.sh --check` drift detection (exits `2` on drift), `CODEX_HOME` persistence and `$HOME` containment checks, and ownership-checked retirement of removed Codex roles/skills.
- Regression suites in `tests/` covering rollback progress/retries, ancestor/path validation, and crash-safe staging cleanup.

### Changed
- Hardened `setup.sh` with directory-fd `flock`, atomic sibling staging, per-row `.rollback-done` checkpoints, full parent-chain validation, and shell-escaped `rollback.sh`.
- Streamlined Codex harness to a single `reviewer` role (`gpt-6.2-astra`, `medium` effort, inheriting parent sandbox) and 7 skills; made `semantic-review-refactor` strictly read-only.
- Trimmed `shared/AGENTS.md` and updated `README.md` prerequisites, sandbox notes, and rollback examples.

### Fixed
- Go formatting/binary verification gates in `shared/references/stack-verification-gates.md` and `shared/skills/go-systems-security/SKILL.md`, plus FIFO-safe `openat` and `fsync`/rename ordering in `linux-fs-toctou.md`.
- Per-script `bash -n` checks in `.agents/skills/ship/SKILL.md` and aligned `migration` UI metadata.

## [v0.1.0](https://github.com/rommelporras/agent-config/releases/tag/v0.1.0) - 2026-12-02

Initial consolidated multi-tool release for Google Antigravity and OpenAI Codex (CLI & Desktop), with `claude/` and `kiro/` reserved for future consolidation.

### Added
- **Shared standards & references**: Single-source [shared/AGENTS.md](shared/AGENTS.md) covering repo discovery, human-readable naming/comment discipline, TDD/refactor invariants, read-only cloud/IaC guardrails, and Git safety, plus on-demand guides in `shared/references/`.
- **Cross-tool installer (`setup.sh`)**: Pure-Bash preflight validator, `--dry-run`, idempotent short-circuit, backup manifests under `~/.agent-config-backup/`, automatic `ERR`/`INT`/`TERM` rollback, manual `--rollback`, and sibling-harness isolation (`~/.claude`, `~/.kiro`, `AGENT_CONFIG_FORBIDDEN_PATHS`).
- **Antigravity harness (`antigravity/`)**: Always-on `antigravity-workflow.md` + generated `shared-standards.md`, read-only `code-auditor` and specialist reviewers, `SessionStart` hook, statusline, 7 managed skills (6 dedicated including `in-your-own-words` + shared `go-systems-security`), NVM-safe MCP example template, and monorepo guard on `antigravity/setup.sh`.
- **Codex harness (`codex/`)**: `AGENTS.md` symlink to `shared/AGENTS.md`, 9 managed skills (`investigate-first`, `lean-build`, `migration`, `safe-refactor`, `surgical-patch`, `verify-and-stop`, `spec-plan-critic`, `semantic-review-refactor`, and shared `go-systems-security`), and 3 tiered subagents (`reviewer` on `gpt-6.2-astra` `high` `read-only`, `explorer` on `gpt-6.2-sol` `low` `read-only`, `quick-worker` on `gpt-6.2-sol` `medium` `workspace-write`) installed as `0644` regular files into `~/.codex/agents/`.
- **Verification & docs**: Root installer/Codex test suite (`tests/`), synced Antigravity behavioral suite (`antigravity/tests/`), root [README.md](README.md) with Ubuntu 24.04/26.04 WSL bootstrap guide, and MIT [LICENSE](LICENSE).
