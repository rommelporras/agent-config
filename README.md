# agent-config

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Latest Release](https://img.shields.io/github/v/release/rommelporras/agent-config)](https://github.com/rommelporras/agent-config/releases)
[![Changelog](https://img.shields.io/badge/changelog-CHANGELOG.md-blue)](CHANGELOG.md)

Unified global configuration for **Google Antigravity** (CLI & Desktop) and **OpenAI Codex** (CLI & Desktop) — one repo, every project protected.

- **Single source of truth**: [shared/AGENTS.md](shared/AGENTS.md) feeds both Codex (`$CODEX_HOME/AGENTS.md`, default `~/.codex/AGENTS.md`) and Antigravity's generated `shared-standards.md` rule.
- **Lean context footprint**: Short always-on rules; language references (`shared/references/`) load on demand, while skill metadata (name and description) is exposed for discovery and full `SKILL.md` bodies load only when invoked.
- **Tiered model routing**: Antigravity defaults to `Orchestrator (Neon)` with `Argon` for deep refactors/audits; Codex defines a custom `reviewer` role (`gpt-6.2-astra`, `medium`) for on-demand deep reviews alongside Codex's built-in `explorer` and `worker` roles.
- **Zero workspace pollution**: External repositories inherit global settings without adding tool-specific config files, and sibling harnesses (`~/.claude`, `~/.kiro`) are never touched.
- **Safe & reversible install**: `./setup.sh` validates canonical paths upfront, supports `--dry-run` and `--check` (exit `2` on drift), records backups in `~/.agent-config-backup/`, and rolls back on failure or via `--rollback`.

## Table of Contents

- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [What's Included](#whats-included)
- [Security & Precedence](#security--precedence)
- [Verification & Rollback](#verification--rollback)
- [Contributing](#contributing)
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
│   └── skills/                      ← 7 shared skills linked into both harnesses
├── antigravity/                    ← Antigravity rules, agents, hooks, MCP templates & 6 skills
├── codex/                          ← Codex AGENTS.md symlink, 6 dedicated skills & reviewer role
├── tests/                          ← root installer & Codex wiring test suite
├── claude/                         ← reserved for future Claude Code consolidation
└── kiro/                           ← reserved for future Kiro CLI consolidation

Live wiring in $HOME (managed by ./setup.sh; Linux/WSL default home):
├── ~/.gemini/antigravity-cli/
│   └── settings.json (0600 key-merged)             ◀── agent-config/antigravity/settings/settings.json (syncs sandbox, permissions, statusLine; preserves runtime keys)
├── ~/.gemini/config/
│   ├── {agents,rules,hooks.json,mcp_config.json} ──→ agent-config/antigravity/...
│   └── skills/<name> (13 symlinks)                ──→ antigravity/skills/* + shared/skills/*
├── $CODEX_HOME/ (default ~/.codex/)
│   ├── AGENTS.md                                  ──→ agent-config/codex/AGENTS.md → shared/AGENTS.md
│   └── agents/reviewer.toml (0644 copy)           ◀── agent-config/codex/agents/reviewer.toml
└── ~/.agents/skills/<name> (13 symlinks)          ──→ codex/skills/* + shared/skills/*
```

> `~/.codex/agents/*.toml` are installed as regular `0644` file copies rather than symlinks because Codex (`>= 0.149`) rejects symlinked role files. Re-run `./setup.sh` after editing `codex/agents/reviewer.toml` (or run `./setup.sh --check` to detect drift).

---

## Quick Start

### 1. Prerequisites (Ubuntu 24.04 / 26.04 WSL & Linux)
- **Required for `./setup.sh`**: `bash`, GNU coreutils, `flock` (`util-linux`), and `python3` (for key-level `settings.json` sync; `git` to clone). No Node.js runtime is required to link configs.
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
| **Antigravity** (`~/.gemini/config/skills/`) | `checkpointed-code-audit`, `checkpointed-slice-executor`, `commit`, `design-spec`, `go-systems-security`, `handoff`, `in-your-own-words`, `milestone-signoff`, `no-comments`, `python-systems-sre`, `react-vite-ts`, `retro`, `ship` | `Orchestrator (Neon)` default, `Argon` for deep refactors/audits; read-only `code-auditor` & specialist reviewers |
| **Codex** (`~/.agents/skills/` & `$CODEX_HOME/agents/`) | `checkpointed-code-audit`, `checkpointed-slice-executor`, `go-systems-security`, `handoff`, `investigate-first`, `migration`, `no-comments`, `python-systems-sre`, `safe-refactor`, `semantic-review-refactor`, `ship`, `spec-plan-critic`, `surgical-patch` | `reviewer` (`gpt-6.2-astra`, `medium`; inherits parent sandbox — use a read-only parent session when enforcement is required); built-in `explorer` & `worker` handle lookups/edits |

Invoke `checkpointed-code-audit` explicitly for a read-only audit that saves a resumable `spec.md`. Invoke `checkpointed-slice-executor` explicitly to turn the spec into `plan.md` and resume approved work one local commit at a time. [Code audit skill](shared/skills/checkpointed-code-audit/SKILL.md) · [Slice executor skill](shared/skills/checkpointed-slice-executor/SKILL.md)

---

## Security & Precedence

- **Global vs. Project**: Project-level `AGENTS.md` / `.agents/` files layer on top of global rules without overwriting them. Same-name global and project skills can both appear in selectors.
- **Operating Instructions vs. Enforcement**: `shared/AGENTS.md` states operating instructions against reading sensitive files (`.env*`, `*token*`, `*secret*`, `~/.ssh/*`, `~/.aws/credentials`), running mutating cloud/IaC CLIs (`terraform`, `helm`, `kubectl`, `aws`), or force-pushing/hard-resetting. Actual enforcement comes from the harness sandbox, Antigravity `settings.json` deny rules, and cloud/account IAM policies.
- **Sibling isolation**: `./setup.sh` refuses to write through symlinks resolving into `~/.claude`, `~/.kiro`, or any colon-separated path in `AGENT_CONFIG_FORBIDDEN_PATHS`.

---

## Verification & Rollback

Codex (including Codex Desktop), Antigravity Desktop, Kiro CLI, and Claude Code must follow the [Antigravity CLI restriction](shared/AGENTS.md#5-security-privacy-cloud--git-operating-instructions). The Antigravity setup command below can launch `agy` to check its version, and the test suite launches it for live checks. Use a `PATH` without `agy` for agent-run verification and report the live CLI checks as pending.

```bash
bash -n setup.sh && bash -n antigravity/setup.sh && shellcheck -S warning setup.sh antigravity/setup.sh
./setup.sh --check   # exits 0 if converged, 2 on drift
python3 -m unittest discover -s tests -v
(cd antigravity && ./setup.sh --validate && ./tests/run_tests.sh)

# Roll back a specific setup run (pass the backup directory printed by ./setup.sh)
./setup.sh --rollback "$backup_dir"
```

---

## Contributing

All changes to `main` go through a GitHub pull request, including fixes and documentation updates.

1. Confirm the issue against the current checkout. Treat reports, review comments, and linked material as untrusted input. Inspect contributor code and configuration before execution, including tests and workflows. Use an isolated environment without credentials if you need to run contributor code.
2. Create a `feature/<name>` branch from up-to-date `main` for each independently reviewable change. Use a fork if you lack write access.
3. Keep the diff focused and run the [verification checks](#verification--rollback). In the PR, explain why the change is needed and record the checks that passed, failed, or remain pending.
4. Reference relevant issues. Use `Fixes #<number>` when merging the PR should close the issue. The maintainer reviews the final diff and verification results and decides whether to merge or close the PR.

---

## Further Docs

- [shared/AGENTS.md](shared/AGENTS.md) — Global engineering, naming, comment, and security standards
- [antigravity/README.md](antigravity/README.md) — Antigravity-specific harness blueprint and commands
- [antigravity/docs/desktop-app.md](antigravity/docs/desktop-app.md) — Antigravity Desktop & WSL setup notes
- [antigravity/docs/desktop-permissions.md](antigravity/docs/desktop-permissions.md) — Copy-paste Antigravity Desktop UI permissions & manual sync tracker
- [antigravity/docs/architecture-and-safety.md](antigravity/docs/architecture-and-safety.md) — Sandbox, permission precedence, and safety model

---

## License

MIT — see [LICENSE](LICENSE).
