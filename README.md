# Antigravity CLI Configuration Harness

An **Orchestrator-first**, path-agnostic configuration harness for [Google Antigravity CLI](https://antigravity.google) (`agy` v1.5.12+). Built around **`Orchestrator (Neon)`** and **`Orchestrator (Argon)`**, it enforces engineering standards, read-only cloud/IaC guardrails, and OS-sandbox safety globally via `~/.gemini/`—with zero pollution inside external projects.

---

## Prerequisites

- **Required**: `bash`, `python3` (3.12+ recommended), `jq`, and [Antigravity CLI (`agy`)](https://antigravity.google) v1.5.12+.
- **Optional**:
  - `git` (for repo inspection and commits)
  - Node.js / `npx` (for the `@modelcontextprotocol/server-filesystem` MCP server)
  - Python `jsonschema` and `pyyaml` (for running `./tests/run_tests.sh`)
  - Optional third-party `ponytail` plugin or sibling Kiro CLI steering (`$KIRO_CONFIG_ROOT` / `.kiro/steering/*.md`)

---

## Quickstart

```bash
# 1. Register your primary workspace and link ~/.gemini/ configs idempotently
./setup.sh --work-dir ~/work/my-project

# 2. Validate JSON syntax, command(...) permission patterns, and script integrity
./setup.sh --validate

# 3. Verify custom agent discovery and run the behavioral test suite
agy agents
./tests/run_tests.sh
```

Alternatively, copy `.env.example` to `.env.local`, set `AGY_PRIMARY_WORKSPACE` (and colon-separated `AGY_EXTRA_TRUSTED_WORKSPACES` if needed), and run `./setup.sh`.

---

## Daily Workflow in External Repositories

1. **Launch plain `agy`** inside any repository: defaults to **`Orchestrator (Neon)`**, **`agentMode: auto`**, and **`enableTerminalSandbox: true`**, so safe in-sandbox reads and tests run automatically without `--dangerously-skip-permissions` while `ask` gates still guard commits, pushes, and package installs (see [Architecture & Safety](docs/architecture-and-safety.md)).
2. **Read-only convention discovery & repo map**: Global `SessionStart` (`hooks/global-hooks.json`) surfaces local `docs/context/Conventions.md` and optional `.kiro/steering/*.md` paths alongside a compact public symbol map (`AGY_REPO_MAP=0` disables) without writing AGY files into external repos.
3. **Flip planner or spec first**: Use `/model` to switch Planner between **`Neon`** and **`Argon`** (see [Orchestration & Models](docs/orchestration-and-models.md)), `/grill-me` for quick alignment interviews, or the [design-spec](skills/design-spec/SKILL.md) skill for saved specs.
4. **Review & improve**: Run `code-auditor` (`pro`, read-only) or optional `/ponytail-review` before concluding non-trivial work; use `/learn` or the propose-only [retro](skills/retro/SKILL.md) skill (backed by `skills/retro/scripts/analyze_usage.py`) after friction.
5. **Commit safely**: Run the [commit](skills/commit/SKILL.md) skill (matches repo commit conventions, guards `main`/`master`, scans secrets/attribution, enforces verification gates, and never auto-pushes).

---

## Repository Blueprint

```text
antigravity-config/
├── .agents/
│   ├── agents/code-auditor.md           # Independent read-only pro reviewer & spec auditor
│   ├── rules/
│   │   ├── engineering-standards.md     # Global engineering quality bar & convention discovery
│   │   └── security-sandbox.md          # Global secrets, zero-pollution & read-only cloud guardrails
│   └── mcp_config.json -> .local/mcp_config.json  # Generated locally by setup.sh (gitignored)
├── docs/
│   ├── TODO.md                          # Active session handoff & improvement backlog
│   ├── architecture-and-safety.md       # Precedence, symlinks, sandbox, deny matrix & test suite
│   ├── cheatsheet.md                    # Daily CLI flags, skills, verification & setup commands
│   ├── desktop-app.md                   # Antigravity 2.0 desktop/WSL setup, regex rules & sandbox gotchas
│   └── orchestration-and-models.md      # Model roster, 4-tier orchestration & quota failover
├── hooks/
│   ├── global-hooks.json                # Global SessionStart hook (zero-copy convention discovery)
│   └── scripts/
│       ├── repo_map.py                  # Compact public symbol map for SessionStart (AGY_REPO_MAP=0 disables)
│       └── session_start.sh             # Emits startup status, detected convention paths & repo map
├── mcp/mcp_config.json                  # Path-agnostic filesystem MCP server template
├── settings/settings.json               # Orchestrator (Neon), auto mode, sandbox, Deny > Ask > Allow
├── skills/
│   ├── commit/SKILL.md                  # Repo-convention-first commit, secret/test gate & body rules
│   ├── design-spec/SKILL.md             # Brainstorming, 3-assumption stress test & spec verification
│   └── retro/
│       ├── SKILL.md                     # Propose-only transcript & harness audit skill
│       └── scripts/analyze_usage.py     # Offline transcript, cache-hit & waste-detector analyzer
├── statusline/statusline.sh             # ANSI statusline (model, cwd, git, ctx, cache, quota, subagents)
├── tests/
│   ├── run_tests.sh                     # Test suite entry point
│   └── test_suite.py                    # Schema, live agy CLI, hook, statusline, setup & privacy tests
├── AGENTS.md                            # Repo-local governance & verification gates
├── .env.example                         # Local workspace & optional Kiro env template
├── .gitignore                           # Ignores .env.local, .local/, and generated symlinks
└── setup.sh                             # Idempotent config materializer & symlink installer
```

---

## Documentation Index

| Document | Focus |
|---|---|
| [Cheatsheet](docs/cheatsheet.md) | CLI flags, skills, verification loops, and `setup.sh` maintenance commands. |
| [Orchestration & Models](docs/orchestration-and-models.md) | AGY v1.5.12+ model roster, task routing, 4-tier orchestration, and quota failover. |
| [Architecture & Safety](docs/architecture-and-safety.md) | Customization precedence, symlinks, sandbox vs. skip-permissions, deny matrix, and tests. |
| [Desktop App (Antigravity 2.0)](docs/desktop-app.md) | CLI vs. Desktop coexistence, WSL presets, condensed regex rules, and File Permissions gotchas. |
| [TODO & Session Handoff](docs/TODO.md) | Active pause/resume handoff notes and repository improvement backlog. |

---

## Uninstall / Rollback

To unlink global configurations (restoring any `.bak` backups created by `setup.sh` manually if desired):

```bash
rm -f ~/.gemini/antigravity-cli/settings.json \
      ~/.gemini/config/mcp_config.json \
      ~/.gemini/config/hooks.json \
      ~/.gemini/config/skills \
      ~/.gemini/config/rules \
      ~/.gemini/config/agents
```

---

## Verification

```bash
./setup.sh --validate     # JSON syntax, command(...) rules, executable scripts & bash -n
./tests/run_tests.sh      # Full behavioral suite (configs, live agy CLI, hooks, setup, privacy)
```
