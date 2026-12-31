# tethys

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Latest Release](https://img.shields.io/github/v/release/rommelporras/tethys)](https://github.com/rommelporras/tethys/releases)
[![Changelog](https://img.shields.io/badge/changelog-CHANGELOG.md-blue)](CHANGELOG.md)

Personal global configuration for AI coding agents — **Google Antigravity**, **OpenAI Codex**, and opt-in **Claude Code**. Shared rules and skills live in `shared/`, and `./setup.sh` installs them into `$HOME` with preflight checks, backups, and `--rollback` without writing tool-specific files into external repos.

## Harnesses

| Harness | Default | Target in `$HOME` | Docs |
|---|---|---|---|
| **Antigravity** (CLI & Desktop) | Active | `~/.gemini/config/`, `~/.gemini/antigravity-cli/settings.json` | [antigravity/README.md](antigravity/README.md) |
| **Codex** (CLI & Desktop) | Opt-in | `$CODEX_HOME` (`~/.codex/`), `~/.agents/skills/` | [codex/AGENTS.md](codex/AGENTS.md) |
| **Claude Code** | Opt-in | `~/.claude/` | [claude/README.md](claude/README.md) |
| **Kiro CLI** | Reserved | Untouched (`~/.kiro` is protected) | — |

Active harnesses resolve in order: `--harnesses <list>` > `ACTIVE_HARNESSES` env var > gitignored `.local/harnesses.env` > default `antigravity`. Inactive harnesses are skipped without touching existing links or deleting repo files.

## Quick Start

Requires `bash`, GNU coreutils, `flock`, and `python3` (`jq` and `shellcheck` recommended for hooks and lint checks).

```bash
git clone https://github.com/rommelporras/tethys.git ~/personal/tethys
cd ~/personal/tethys

# Optional: persist active harnesses locally (defaults to antigravity-only)
mkdir -p .local && cp harnesses.env.example .local/harnesses.env

# Preview, install, and verify
./setup.sh --dry-run
./setup.sh
./setup.sh --check
```

Useful commands:
- Enable another harness for one run: `./setup.sh --harnesses antigravity,codex` or `./setup.sh --harnesses antigravity,claude`
- Roll back an install: `./setup.sh --rollback ~/.tethys-backup/<timestamp>`
- Optional Antigravity `.local/` templates or plugins: `./antigravity/setup.sh --materialize-only` or `./antigravity/setup.sh --plugins`

## Repository Layout

```text
tethys/
├── setup.sh                # Cross-harness installer (--dry-run, --check, --harnesses, --rollback)
├── scripts/
│   ├── run_root_tests.py   # Parallel root test runner with per-module timing summary
│   └── setup/              # Modular libraries sourced by setup.sh
├── harnesses.env.example   # Template for gitignored .local/harnesses.env
├── shared/
│   ├── AGENTS.md           # Global engineering, naming, testing, and security standards
│   ├── references/         # On-demand stack naming/layout and verification guides
│   └── skills/             # 15 shared skills linked per-skill into active harnesses
├── antigravity/            # Antigravity rules, agents, hooks, MCP templates, and 6 skills
├── codex/                  # Codex AGENTS.md link and reviewer role (uses shared/skills/)
├── claude/                 # Opt-in Claude Code config, fail-closed hooks, agents, and 3 skills
├── tests/                  # Installer, lifecycle, and Claude config tests
└── kiro/                   # Reserved
```

Skills are linked individually (never as a whole-directory symlink) so project-local skills keep working. Codex role files under `~/.codex/agents/` are installed as `0644` regular files (Codex rejects symlinked roles), and `~/.gemini/antigravity-cli/settings.json` is key-merged (`0600`) to preserve runtime keys.

## Skills

**Shared across all active harnesses (`shared/skills/`):**
- *Engineering*: `go-systems-security`, `python-systems-sre`, `surgical-patch`, `migration`, `investigate-first`, `correct`
- *Review & Audit*: `spec-plan-critic`, `diff-review`, `blast-radius`, `no-comments`, `checkpointed-code-audit`, `checkpointed-slice-executor`
- *Workflow & Docs*: `handoff`, `humanizer`, `ship`

**Harness-specific extras:**
- *Antigravity (`antigravity/skills/`)*: `commit`, `design-spec`, `in-your-own-words`, `milestone-signoff`, `react-vite-ts`, `retro`
- *Claude Code (`claude/skills/`)*: `commit`, `push`, `explain-code`
- *Repo-local (`.agents/skills/`)*: `ship`, `learn-brain-sweep` (explicit-only cross-surface transcript sweep; zero external-repo token overhead)

## Security & Safety

- **Layering**: Project-level `AGENTS.md`, `.agents/`, and `CLAUDE.md` files override or extend global rules.
- **Enforcement**: [shared/AGENTS.md](shared/AGENTS.md) defines operating rules (credential hygiene, read-only cloud/IaC CLIs, git safety); enforcement comes from each harness's sandbox, `settings.json` deny lists, and Claude's fail-closed `PreToolUse` hooks.
- **Isolation**: `./setup.sh` refuses to write into `~/.kiro`, paths in `TETHYS_FORBIDDEN_PATHS`, or `~/.claude` unless `claude` is explicitly enabled, and records a backup manifest for every run.

## Verification

```bash
bash -n setup.sh scripts/setup/*.sh antigravity/setup.sh antigravity/scripts/*.sh antigravity/statusline/statusline.sh antigravity/hooks/scripts/*.sh antigravity/tests/run_tests.sh claude/hooks/*.sh claude/hooks/lib/*.sh claude/statusline-command.sh claude/catalog/hooks/*.sh
shellcheck -S warning setup.sh scripts/setup/*.sh antigravity/setup.sh antigravity/scripts/*.sh antigravity/statusline/statusline.sh antigravity/hooks/scripts/*.sh antigravity/tests/run_tests.sh claude/hooks/*.sh claude/hooks/lib/*.sh claude/statusline-command.sh claude/catalog/hooks/*.sh
./setup.sh --check
uvx ruff check .
uvx mypy scripts tests antigravity/tests antigravity/hooks/scripts/repo_map.py antigravity/skills/retro/scripts .agents/skills/learn-brain-sweep/scripts
python3 scripts/run_root_tests.py --workers 4 --slow-top 10
./antigravity/tests/run_tests.sh
```

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs three parallel jobs (`lint`, `antigravity-tests`, and `root-tests`) gated by a `verify` aggregator job on pull requests, pushes to `main`, and manual dispatches. `lint` runs `bash -n`, `shellcheck -S warning`, `actionlint`, `ruff check .`, and `mypy` across all tracked Python directories (`strict` on `brain_sweep`, `scan_brain_sessions`, and `run_root_tests`). `antigravity-tests` runs `(cd antigravity && ./setup.sh --validate)` and `./antigravity/tests/run_tests.sh` (including tracked `.json`, `.yml`, `.yaml`, and `.toml` parsing). `root-tests` runs `python3 scripts/run_root_tests.py --workers 4 --slow-top 10` (including the 450-line file-size ratchet in `tests/test_file_size_ratchet.py`); sequential `python3 -m unittest discover -s tests -v` stays supported locally. `./setup.sh --check` is a local post-install check and does not run in CI.

`./antigravity/tests/run_tests.sh` also enforces dual deployed always-on rule budgets (`< 3,300` est. tokens global / `< 4,000` est. tokens combined, including the `128`-byte generated header from `setup.sh`), validates frontmatter across root `.agents/skills/`, and checks links, fences, and privacy across `antigravity/docs/` and root `.agents/skills/`.

Note: Per [shared/AGENTS.md](shared/AGENTS.md#5-security-privacy-cloud--git-operating-instructions), `agy` prompt and interactive sessions (`agy -p`, `agy --print`, `agy --agent`, bare `agy`) remain restricted, while offline validation subcommands (`agy plugin validate`, `agy agents`, `agy --version`, and `RUN_LIVE_AGY_TESTS=1 ./antigravity/tests/run_tests.sh`) are allowed. `antigravity/setup.sh --validate` checks `agy` by path only.

## Docs

- [shared/AGENTS.md](shared/AGENTS.md) — Shared engineering and security standards
- [harnesses.env.example](harnesses.env.example) — Local active-harness template
- [Skills Guide](antigravity/docs/skills-guide.md) — When and how to use each skill, tie-breakers, and prompt examples
- [antigravity/README.md](antigravity/README.md) · [Cheatsheet](antigravity/docs/cheatsheet.md) · [Architecture & Safety](antigravity/docs/architecture-and-safety.md) · [Desktop App](antigravity/docs/desktop-app.md) · [Desktop Permissions](antigravity/docs/desktop-permissions.md)
- [claude/README.md](claude/README.md) — Opt-in Claude Code setup and security hooks
- [codex/AGENTS.md](codex/AGENTS.md) — Codex instructions link

## Contributing & License

Changes to `main` go through pull requests (`feature/<name>` branches) with the verification commands above passing. [`.github/workflows/pr-title.yml`](.github/workflows/pr-title.yml) checks that PR titles follow Conventional Commits, and [`.github/dependabot.yml`](.github/dependabot.yml) groups weekly GitHub Actions updates.

MIT — see [LICENSE](LICENSE).
