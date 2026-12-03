# Changelog

All notable changes to this project will be documented here.

Format based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
