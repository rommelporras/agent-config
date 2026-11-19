# Antigravity CLI Config Repository Rules (`AGENTS.md`)

Repo-local steering rules for `~/personal/antigravity-config`.

## 1. Repository Purpose & Isolation
- Standalone, open-source Antigravity CLI (`agy` v1.5.12+) configuration harness configured **Orchestrator-first** (`Orchestrator (Neon)` default; `Orchestrator (Argon)` for deep audits/refactors).
- **Zero Pollution**: Never copy or generate AGY config files (`AGENTS.md`, `GEMINI.md`, `.agents/`, `hooks.json`, `mcp_config.json`, `settings.json`) inside external repositories or `$KIRO_CONFIG_ROOT`.
- **Public-Repo Privacy**: Never embed personal usernames, local hostnames, AWS account IDs, internal domains, or corporate project identifiers in tracked files.

## 2. Configuration Layout & Budgets
- **Global config** (linked by `setup.sh`): `settings/settings.json`, `mcp/mcp_config.json`, `hooks/global-hooks.json` (global `SessionStart` convention discovery -> `~/.gemini/config/hooks.json`), `.agents/rules/`, `.agents/agents/`, `skills/`.
- **Workspace-only config**: `hooks/hooks.json` (`PreToolUse`/`PostToolUse` linked to `.agents/hooks.json` so workspace hooks do not fail in external repos).
- **Rule Limits**: Keep every rule file `<= 24,000` bytes without YAML frontmatter in `AGENTS.md`/`GEMINI.md`, and keep cumulative always-on rules well under the 20,000-token `defaultRulesBudget`.

## 3. Repository Verification Gates
Before concluding any change in this repository, ensure all pass:
- `./setup.sh --validate` (valid JSON, `^command\(.+\)$` allow rules, executable hook/statusline scripts)
- `./tests/run_tests.sh` (full behavioral suite, including live `agy plugin validate --strict` and `agy agents`)
- `git diff` secret/privacy scan and doc-sync verification across `README.md` and `docs/*.md`
