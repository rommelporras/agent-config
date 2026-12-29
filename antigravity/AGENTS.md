# Antigravity CLI Config Repository Rules (`AGENTS.md`)

Repo-local steering rules for this Antigravity CLI configuration repository.

## 1. Repository Purpose & Isolation
- Standalone, open-source Antigravity CLI (`agy` v1.5.12+) configuration harness configured **Orchestrator-first** (`Orchestrator (Neon)` default; `Orchestrator (Argon)` for deep audits/refactors).
- **Zero Pollution**: Never copy this repository's global AGY steering or config files (`GEMINI.md`, `.agents/`, `hooks.json`, `mcp_config.json`, `settings.json`) into external repositories or `$KIRO_CONFIG_ROOT`; read a repository's own vendor-neutral root `AGENTS.md` read-only when present.
- **Public-Repo Privacy**: Never embed personal usernames, local hostnames, AWS account IDs, internal domains, or corporate project identifiers in tracked files.

## 2. Configuration Layout & Budgets
- **Global config** (linked by root `../setup.sh` into `~/.gemini/` when `antigravity` is active; `.local/harnesses.env` or `--harnesses` controls active harnesses, defaulting to `antigravity`-only): `settings/settings.json` (key-merged into `~/.gemini/antigravity-cli/settings.json` preserving runtime keys), `hooks/global-hooks.json` (`~/.gemini/config/hooks.json`; `SessionStart` surfaces active harness mode `AGY-only`/`AGY+Codex`/`AGY+Claude`/`AGY+Codex+Claude`), `.local/mcp_config.json` (`~/.gemini/config/mcp_config.json`), `.agents/rules/` (`antigravity-workflow.md` + generated `shared-standards.md` from `../shared/AGENTS.md`), `.agents/agents/`, and `21` per-skill links (`6` in `skills/*` + `15` in `../shared/skills/*`). `antigravity/setup.sh --materialize-only` generates `.local/` configs; `antigravity/setup.sh --plugins` manages third-party plugins.
- **Workspace-only config**: `.agents/mcp_config.json` -> `../.local/mcp_config.json` (generated locally).
- **Rule Limits**: `AGENTS.md` is the sole repo-local rule file (no YAML frontmatter). Keep every rule file `<= 24,000` bytes and combined always-on rules `< 4,000` tokens (well inside AGY's `20,000`-token `defaultRulesBudget`).
- **Session Handoff & Backlog**: Keep [docs/TODO.md](docs/TODO.md) active-only (delete finished items and completed `docs/specs/` folders once verified; rely on git history + commit bodies instead of `resolved.md` or `## Done` logs, and keep entries free of personal/internal paths).

## 3. Repository Verification Gates
Before concluding any change in this repository, verify:
- `./setup.sh --validate` (valid JSON, `^command\(.+\)$` rules, executable scripts with clean `bash -n`)
- `bash -n` and `shellcheck` on any modified shell scripts
- `python3 -m unittest discover -s ../tests -v` and `./tests/run_tests.sh` (run with `PATH` excluding `agy` per `shared/AGENTS.md`; live `agy plugin validate --strict` and `agy agents` checks are run by the maintainer)
- `git diff` secret/privacy scan and doc-sync check across `README.md` and [docs/](docs/architecture-and-safety.md)
