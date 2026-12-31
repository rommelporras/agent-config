# Antigravity CLI Config Repository Rules (`AGENTS.md`)

Repo-local steering rules for this Antigravity CLI configuration repository.

## 1. Repository Purpose & Isolation
- Standalone, open-source Antigravity CLI (`agy` v1.5.12+) configuration harness configured **Orchestrator-first** (`Orchestrator (Neon)` default; standalone `Gemini Neon (High)` for deep audits/refactors, `(Medium)` otherwise).
- **Zero Pollution**: Never copy this repository's global AGY steering or config files (`GEMINI.md`, `.agents/`, `hooks.json`, `mcp_config.json`, `settings.json`) into external repositories or `$KIRO_CONFIG_ROOT`; read a repository's own vendor-neutral root `AGENTS.md` read-only when present.
- **Public-Repo Privacy**: Never embed personal usernames, local hostnames, AWS account IDs, internal domains, or corporate project identifiers in tracked files.

## 2. Configuration Layout & Budgets
- **Global config** (`../setup.sh` -> `~/.gemini/`, default `antigravity`-only via `.local/harnesses.env` or `--harnesses`): `./setup.sh --materialize-only|--plugins` (from `antigravity/`); `SessionStart` reports mode labels; `.agents/rules/` holds `antigravity-workflow.md` + generated `shared-standards.md` (`../shared/AGENTS.md`). Layout: [README.md](README.md) · [architecture](docs/architecture-and-safety.md).
- **Repo-local config**: repo-local skills live in `../.agents/skills/` (`ship`, explicit-only `learn-brain-sweep`); `.agents/mcp_config.json` is wired only by standalone `setup.sh` outside `tethys`.
- **Rule Limits**: `AGENTS.md` is the sole repo-local rule file (no YAML frontmatter). Keep every rule file `<= 24,000` bytes and deployed always-on rules `< 3,300` est. tokens global / `< 4,000` est. tokens combined (including the `128`-byte `render_shared_rule()` header; well inside AGY's `20,000`-token `defaultRulesBudget`).
- **Session Handoff & Backlog**: Keep [docs/TODO.md](docs/TODO.md) active-only (delete finished items and completed `docs/specs/` folders once verified; rely on git history + commit bodies instead of `resolved.md` or `## Done` logs, and keep entries free of personal/internal paths).

## 3. Repository Verification Gates
Before concluding any change in this repository, verify (run from `antigravity/` unless noted):
- `./setup.sh --validate` (valid JSON, `^command\(.+\)$` rules, executable scripts with clean `bash -n`)
- `bash -n` and `shellcheck` on any modified shell scripts
- From repo root: `python3 -m unittest discover -s tests -v`; from `antigravity/`: `./tests/run_tests.sh` (`RUN_LIVE_AGY_TESTS=1` allowed for offline skill/agent/rule/hook/plugin checks)
- `git diff` secret/privacy scan and doc-sync check across `README.md` and [docs/](docs/architecture-and-safety.md)
