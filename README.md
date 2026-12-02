# agent-config

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Latest Release](https://img.shields.io/github/v/release/rommelporras/agent-config)](https://github.com/rommelporras/agent-config/releases)
[![Changelog](https://img.shields.io/badge/changelog-CHANGELOG.md-blue)](CHANGELOG.md)

Unified global configuration for **Google Antigravity** (CLI & Desktop) and **OpenAI Codex** (CLI & Desktop) — one repo, every project protected.

- **Single source of truth**: [shared/AGENTS.md](shared/AGENTS.md) feeds both Codex (`~/.codex/AGENTS.md`) and Antigravity's generated `shared-standards.md` rule.
- **Lean context footprint**: Short always-on rules; language references (`shared/references/`) and skills (`SKILL.md`) load only on demand.
- **Tiered model routing**: Heavy reviews on `Argon` / `gpt-6.2-astra` (`high`, `read-only`), standard edits on `Neon` / `medium`, and fast lookups on `gpt-6.2-sol`.
- **Zero workspace pollution**: External repositories inherit global settings without adding tool-specific config files, and sibling harnesses (`~/.claude`, `~/.kiro`) are never touched.
- **Safe & reversible install**: `./setup.sh` validates canonical paths upfront, supports `--dry-run`, records backups in `~/.agent-config-backup/`, and rolls back on failure or via `--rollback`.

## Table of Contents

- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [What's Included](#whats-included)
- [Security & Precedence](#security--precedence)
- [Verification & Rollback](#verification--rollback)
- [Further Docs](#further-docs)
- [License](#license)

---

## Architecture

```text
agent-config/                       ← versioned source of truth
├── setup.sh                        ← cross-tool preflight, link/copy & rollback installer
├── shared/
│   ├── AGENTS.md                   ← concise global engineering, naming, comment & security rules
│   ├── references/                 ← on-demand naming/layout & per-language verification gates
│   └── skills/go-systems-security/ ← shared Go systems & security skill
├── antigravity/                    ← Antigravity rules, agents, hooks, MCP templates & 6 skills
├── codex/                          ← Codex AGENTS.md symlink, 8 dedicated skills & 3 subagents
├── tests/                          ← root installer & Codex wiring test suite
├── claude/                         ← reserved for future Claude Code consolidation
└── kiro/                           ← reserved for future Kiro CLI consolidation

Live wiring in $HOME (managed by ./setup.sh):
├── ~/.gemini/config/
│   ├── {agents,rules,hooks.json,mcp_config.json} ──→ agent-config/antigravity/...
│   └── skills/<name> (7 symlinks)                 ──→ antigravity/skills/* + shared/skills/*
├── ~/.codex/
│   ├── AGENTS.md                                  ──→ agent-config/codex/AGENTS.md → shared/AGENTS.md
│   └── agents/*.toml (0644 copies)                ◀── agent-config/codex/agents/*.toml
└── ~/.agents/skills/<name> (9 symlinks)           ──→ codex/skills/* + shared/skills/*
```

> `~/.codex/agents/*.toml` are installed as regular `0644` file copies rather than symlinks because Codex (`>= 0.149`) rejects symlinked role files.

---

## Quick Start

### 1. Prerequisites (Ubuntu 24.04 / 26.04 WSL & Linux)
- **Required for `./setup.sh`**: `bash` and GNU coreutils (`git` to clone). No Python or Node.js runtime is required to link configs.
- **Recommended tooling**:
  ```bash
  sudo apt update && sudo apt install -y git curl jq python3 shellcheck
  ```
  - Optional for `antigravity/tests/run_tests.sh`: `python3-yaml` and `python3-jsonschema`.
  - Optional for the `filesystem` MCP server: Node.js + `npx` (system package or NVM).

### 2. Clone, Preview & Install
```bash
git clone git@github.com:rommelporras/agent-config.git ~/personal/agent-config
cd ~/personal/agent-config

# Optional: generate gitignored antigravity/.local/{settings.json,global-hooks.json,mcp_config.json}
./antigravity/setup.sh --materialize-only

# Preview all planned symlinks and file copies without modifying disk
./setup.sh --dry-run

# Apply idempotently (records manifest under ~/.agent-config-backup/)
./setup.sh
```

### 3. Machine-Local Post-Install Steps
- **Filesystem MCP server (optional)**: Copy [antigravity/mcp/mcp_config.example.json](antigravity/mcp/mcp_config.example.json) to `antigravity/.local/mcp_config.json` (gitignored), set your absolute `npx` path and `env.PATH` (needed with NVM so Desktop apps resolve `node`), and scope `args` to only the directories you want exposed.
- **Antigravity plugins (optional)**: `./antigravity/setup.sh --plugins` installs third-party plugins into `~/.gemini/config/plugins/`.
- **Codex trust & defaults**: `./setup.sh` never modifies `~/.codex/config.toml`; manage project trust and optional `[agents]` defaults directly in Codex.

---

## What's Included

| Harness | Managed Skills | Agents / Model Tiering |
|---|---|---|
| **Antigravity** (`~/.gemini/config/skills/`) | `commit`, `design-spec`, `go-systems-security`, `in-your-own-words`, `milestone-signoff`, `react-vite-ts`, `retro` | `Orchestrator (Neon)` default, `Argon` for deep refactors/audits; read-only `code-auditor` & specialist reviewers |
| **Codex** (`~/.agents/skills/` & `~/.codex/agents/`) | `go-systems-security`, `investigate-first`, `lean-build`, `migration`, `safe-refactor`, `semantic-review-refactor`, `spec-plan-critic`, `surgical-patch`, `verify-and-stop` | `reviewer` (`gpt-6.2-astra`, `high`, `read-only`), `explorer` (`gpt-6.2-sol`, `low`, `read-only`), `quick-worker` (`gpt-6.2-sol`, `medium`, `workspace-write`) |

---

## Security & Precedence

- **Global vs. Project**: Project-level `AGENTS.md` / `.agents/` files layer on top of global rules without overwriting them; global personal skills take precedence if a name collides.
- **Guardrails**: Blocks credential reads (`.env*`, `*token*`, `*secret*`, `~/.ssh/*`, `~/.aws/credentials`), enforces read-only cloud/IaC CLIs (`terraform`, `helm`, `kubectl`, `aws`), and forbids direct `main`/`master` commits, `--force`, `git reset --hard`, or AI attribution.
- **Sibling isolation**: `./setup.sh` refuses to write through symlinks resolving into `~/.claude`, `~/.kiro`, or any colon-separated path in `AGENT_CONFIG_FORBIDDEN_PATHS`.

---

## Verification & Rollback

```bash
bash -n setup.sh && shellcheck -S warning setup.sh
python3 -m unittest discover -s tests -v
(cd antigravity && ./setup.sh --validate && ./tests/run_tests.sh)

# Roll back a specific setup run
./setup.sh --rollback ~/.agent-config-backup/setup-<timestamp>
```

---

## Further Docs

- [shared/AGENTS.md](shared/AGENTS.md) — Global engineering, naming, comment, and security standards
- [antigravity/README.md](antigravity/README.md) — Antigravity-specific harness blueprint and commands
- [antigravity/docs/desktop-app.md](antigravity/docs/desktop-app.md) — Antigravity Desktop & WSL setup notes
- [antigravity/docs/architecture-and-safety.md](antigravity/docs/architecture-and-safety.md) — Sandbox, permission precedence, and safety model

---

## License

MIT — see [LICENSE](LICENSE).
