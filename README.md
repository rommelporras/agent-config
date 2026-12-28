# agent-config

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Latest Release](https://img.shields.io/github/v/release/rommelporras/agent-config)](https://github.com/rommelporras/agent-config/releases)
[![Changelog](https://img.shields.io/badge/changelog-CHANGELOG.md-blue)](CHANGELOG.md)

Unified global configuration for **Google Antigravity** (CLI & Desktop), **OpenAI Codex** (CLI & Desktop), and opt-in **Claude Code** — one repo, every project protected.

- **Single source of truth**: [shared/AGENTS.md](shared/AGENTS.md) feeds Antigravity's generated `shared-standards.md`, Codex (`$CODEX_HOME/AGENTS.md`, default `~/.codex/AGENTS.md`), and opt-in Claude Code (`~/.claude/rules/shared-standards.md`).
- **Active-harness lifecycle**: [harnesses.env.example](harnesses.env.example) defaults to `antigravity`-only when `.local/harnesses.env` is absent. Copy it to gitignored `.local/harnesses.env` or pass `--harnesses` to enable `codex` and/or opt-in `claude`; inactive harnesses are skipped cleanly without touching existing links or deleting repo source files.
- **Lean context footprint**: Short always-on rules; language references (`shared/references/`) load on demand, while per-skill symlinks (`19` Antigravity, `13` Codex, `16` Claude) expose metadata for discovery without shadowing project-local skills and load full `SKILL.md` bodies only when invoked.
- **Tiered model routing**: Antigravity defaults to `Orchestrator (Neon)` with `Argon` for deep refactors/audits; Codex defines a custom `reviewer` role (`gpt-6.2-astra`, `medium`) alongside built-in `explorer` and `worker`; Claude defines `planner`, `architect`, `code-reviewer`, and `doc-updater` subagents.
- **Zero workspace pollution & sibling isolation**: External repositories inherit global settings without adding tool-specific config files. `~/.kiro` is always protected, and `~/.claude` stays protected unless `claude` is explicitly enabled.
- **Safe & reversible install**: `./setup.sh` validates canonical paths upfront, supports `--dry-run`, `--check` (exit `2` on drift), and `--harnesses`, records backups in `~/.agent-config-backup/`, and rolls back on failure or via `--rollback`.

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
├── setup.sh                        ← cross-tool preflight, lifecycle, link/copy & rollback installer
├── harnesses.env.example           ← template for gitignored .local/harnesses.env (default: antigravity)
├── shared/
│   ├── AGENTS.md                   ← concise global engineering, naming, comment & security rules
│   ├── references/                 ← on-demand naming/layout & per-language verification gates
│   └── skills/                     ← 13 shared skills linked per-skill into active harnesses
├── antigravity/                    ← Antigravity rules, agents, hooks, MCP templates & 6 dedicated skills
├── codex/                          ← Codex AGENTS.md symlink & reviewer role (uses shared/skills/)
├── claude/                         ← opt-in Claude Code config, rules, fail-closed hooks, agents & 3 skills
├── tests/                          ← root installer, lifecycle & Claude config test suite
└── kiro/                           ← reserved for future Kiro CLI consolidation

Live wiring in $HOME (managed per active harness by ./setup.sh; Linux default home):
├── ~/.gemini/antigravity-cli/      (when antigravity active; default)
│   └── settings.json (0600 key-merged)             ◀── agent-config/antigravity/settings/settings.json (syncs sandbox, permissions, statusLine; preserves runtime keys)
├── ~/.gemini/config/               (when antigravity active; default)
│   ├── {agents,rules,hooks.json,mcp_config.json} ──→ agent-config/antigravity/...
│   └── skills/<name> (19 symlinks)                ──→ antigravity/skills/* (6) + shared/skills/* (13)
├── $CODEX_HOME/ (default ~/.codex/; when codex active)
│   ├── AGENTS.md                                  ──→ agent-config/codex/AGENTS.md → shared/AGENTS.md
│   └── agents/reviewer.toml (0644 copy)           ◀── agent-config/codex/agents/reviewer.toml
├── ~/.agents/skills/<name> (13 symlinks; when codex active)
│                                                  ──→ shared/skills/* (13)
└── ~/.claude/                      (only when claude explicitly opted in; runtime files preserved)
    ├── {CLAUDE.md,settings.json,statusline-command.sh,hooks,agents,output-styles}
    │                                              ──→ agent-config/claude/...
    ├── rules/shared-standards.md + *.md           ──→ shared/AGENTS.md + claude/rules/*.md
    └── skills/<name> (16 symlinks)                ──→ claude/skills/* (3) + shared/skills/* (13)
```

> `~/.codex/agents/*.toml` are installed as regular `0644` file copies rather than symlinks because Codex (`>= 0.149`) rejects symlinked role files. Re-run `./setup.sh` after editing `codex/agents/reviewer.toml` (or run `./setup.sh --check` to detect drift).
>
> Active harnesses resolve in precedence order: `--harnesses <list>` > `ACTIVE_HARNESSES` env var > `.local/harnesses.env` (`ACTIVE_HARNESSES`) > default `"antigravity"`. Valid tokens are `antigravity`, `codex`, and `claude`.

---

## Quick Start

### 1. Prerequisites (Linux)
- **Required for `./setup.sh`**: `bash`, GNU coreutils, `flock` (`util-linux`), and `python3` (for `.local/harnesses.env` parsing and key-level `settings.json` sync; `git` to clone). No Node.js runtime is required to link configs.
- **Recommended tooling**:
  ```bash
  sudo apt update && sudo apt install -y git curl jq python3 shellcheck
  ```
  - `jq` is required for Antigravity `SessionStart` repo-convention detection and Claude Code fail-closed `PreToolUse` hooks.
  - Optional for `antigravity/tests/run_tests.sh`: `python3-yaml` and `python3-jsonschema`.
  - Optional for the `filesystem` MCP server: Node.js + `npx` (system package or NVM).

### 2. Clone, Choose Active Harnesses, Preview & Install
```bash
git clone https://github.com/rommelporras/agent-config.git ~/personal/agent-config
cd ~/personal/agent-config

# Optional: configure active harnesses locally (defaults to antigravity-only if omitted)
mkdir -p .local
cp harnesses.env.example .local/harnesses.env
# Edit .local/harnesses.env to set ACTIVE_HARNESSES="antigravity,codex" or "antigravity,codex,claude"

# Optional: generate gitignored antigravity/.local/{settings.json,global-hooks.json,mcp_config.json}
./antigravity/setup.sh --materialize-only

# Preview all planned symlinks and file copies without modifying disk
./setup.sh --dry-run

# Apply idempotently (records manifest + active_harnesses under ~/.agent-config-backup/)
./setup.sh

# Or override active harnesses for a single run (e.g., opt in to Claude Code)
./setup.sh --harnesses antigravity,claude
```

### 3. Machine-Local Post-Install Steps
- **Filesystem MCP server (optional)**: Copy [antigravity/mcp/mcp_config.example.json](antigravity/mcp/mcp_config.example.json) to `antigravity/.local/mcp_config.json` (gitignored), set your absolute `npx` path and `env.PATH` (needed with NVM so Desktop apps resolve `node`), and scope `args` to only the directories you want exposed.
- **Antigravity plugins (optional)**: `./antigravity/setup.sh --plugins` installs third-party plugins into `~/.gemini/config/plugins/`.
- **Codex trust & defaults**: `./setup.sh` never modifies `~/.codex/config.toml`; manage project trust and optional `[agents]` defaults directly in Codex.
- **Local machine/renewal notes**: Store private machine, host, or plan notes only in gitignored `.local/` (for example, commented variables in `.local/harnesses.env`).

---

## What's Included

| Harness | Managed Skills | Agents / Model Tiering |
|---|---|---|
| **Antigravity** (`~/.gemini/config/skills/`, `19` links: `6` dedicated + `13` shared) | `checkpointed-code-audit`, `checkpointed-slice-executor`, `commit`, `design-spec`, `go-systems-security`, `handoff`, `in-your-own-words`, `investigate-first`, `migration`, `milestone-signoff`, `no-comments`, `python-systems-sre`, `react-vite-ts`, `retro`, `safe-refactor`, `semantic-review-refactor`, `ship`, `spec-plan-critic`, `surgical-patch` | `Orchestrator (Neon)` default, `Argon` for deep refactors/audits; read-only `code-auditor` & specialist reviewers; `SessionStart` surfaces active harness mode (`AGY-only`, `AGY+Codex`, `AGY+Claude`, `AGY+Codex+Claude`) |
| **Codex** (`~/.agents/skills/` & `$CODEX_HOME/agents/`, `13` shared links when `codex` active) | `checkpointed-code-audit`, `checkpointed-slice-executor`, `go-systems-security`, `handoff`, `investigate-first`, `migration`, `no-comments`, `python-systems-sre`, `safe-refactor`, `semantic-review-refactor`, `ship`, `spec-plan-critic`, `surgical-patch` | `reviewer` (`gpt-6.2-astra`, `medium`; inherits parent sandbox — use a read-only parent session when enforcement is required); built-in `explorer` & `worker` handle lookups/edits |
| **Claude Code** (opt-in `~/.claude/skills/`, `16` links: `3` dedicated + `13` shared when `claude` active) | `checkpointed-code-audit`, `checkpointed-slice-executor`, `commit`, `explain-code`, `go-systems-security`, `handoff`, `investigate-first`, `migration`, `no-comments`, `push`, `python-systems-sre`, `safe-refactor`, `semantic-review-refactor`, `ship`, `spec-plan-critic`, `surgical-patch` | `planner`, `architect`, `code-reviewer`, and `doc-updater` subagents; `aware` / `aware-deep` output styles; fail-closed `PreToolUse` hooks & native `sandbox` |

Invoke `checkpointed-code-audit` explicitly for a read-only audit that saves a resumable `spec.md`. Invoke `checkpointed-slice-executor` explicitly to turn the spec into `plan.md` and resume approved work one local commit at a time. [Code audit skill](shared/skills/checkpointed-code-audit/SKILL.md) · [Slice executor skill](shared/skills/checkpointed-slice-executor/SKILL.md)

---

## Security & Precedence

- **Global vs. Project**: Project-level `AGENTS.md` / `.agents/` / `CLAUDE.md` files layer on top of global rules without overwriting them. Per-skill and per-rule links ensure project-local skills and rules remain discoverable alongside global ones.
- **Operating Instructions vs. Enforcement**: `shared/AGENTS.md` states operating instructions against reading sensitive files (`.env*`, `*token*`, `*secret*`, `~/.ssh/*`, `~/.aws/credentials`), running mutating cloud/IaC CLIs (`terraform`, `helm`, `kubectl`, `aws`), or force-pushing/hard-resetting. Actual enforcement comes from the harness sandbox, Antigravity `settings.json` deny rules, Claude `settings.json` native `sandbox` + `permissions.deny` + fail-closed `PreToolUse` hooks, and cloud/account IAM policies.
- **Sibling & `~/.claude` isolation**: `./setup.sh` refuses to write through symlinks resolving into `~/.kiro`, any colon-separated path in `AGENT_CONFIG_FORBIDDEN_PATHS`, or `~/.claude` when `claude` is inactive. When `claude` is explicitly enabled, `./setup.sh` verifies `~/.claude` is not a symlink, isolates `CODEX_HOME` and Antigravity destinations from `~/.claude`, preserves Claude runtime files, and records a full backup manifest for `--rollback`.

---

## Verification & Rollback

Codex (including Codex Desktop), Antigravity Desktop, Kiro CLI, and Claude Code must follow the [Antigravity CLI restriction](shared/AGENTS.md#5-security-privacy-cloud--git-operating-instructions). Agents must run verification with a `PATH` excluding `agy` and report live `agy` and `claude` CLI checks as pending for the maintainer.

```bash
SAFE_PATH="$(python3 -c 'import os; print(":".join(p for p in os.environ.get("PATH","").split(":") if p and not os.path.exists(os.path.join(p, "agy"))))')"

PATH="$SAFE_PATH" bash -n setup.sh && PATH="$SAFE_PATH" bash -n antigravity/setup.sh
PATH="$SAFE_PATH" bash -n claude/hooks/*.sh claude/statusline-command.sh antigravity/hooks/scripts/*.sh antigravity/statusline/statusline.sh
PATH="$SAFE_PATH" shellcheck -S warning setup.sh antigravity/setup.sh claude/hooks/*.sh claude/statusline-command.sh
PATH="$SAFE_PATH" ./setup.sh --check   # exits 0 if converged, 2 on drift
PATH="$SAFE_PATH" python3 -m unittest discover -s tests -v
PATH="$SAFE_PATH" ./antigravity/tests/run_tests.sh
(cd antigravity && PATH="$SAFE_PATH" ./setup.sh --validate)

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
- [harnesses.env.example](harnesses.env.example) — Active-harness configuration template for `.local/harnesses.env`
- [antigravity/README.md](antigravity/README.md) — Antigravity-specific harness blueprint and commands
- [claude/README.md](claude/README.md) — Opt-in Claude Code harness architecture, security layers, and skills
- [antigravity/docs/desktop-app.md](antigravity/docs/desktop-app.md) — Antigravity Desktop & WSL setup notes
- [antigravity/docs/desktop-permissions.md](antigravity/docs/desktop-permissions.md) — Copy-paste Antigravity Desktop UI permissions & manual sync tracker
- [antigravity/docs/architecture-and-safety.md](antigravity/docs/architecture-and-safety.md) — Sandbox, permission precedence, and safety model

---

## License

MIT — see [LICENSE](LICENSE).
