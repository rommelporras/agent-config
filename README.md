# Antigravity CLI Configuration Harness

A lean, **Orchestrator-first** configuration harness for [Google Antigravity CLI](https://antigravity.google) (`agy` v1.5.12+). Built around **`Orchestrator (Neon)`** (`gemini-pro-orchestrator-neon` — Gemini 4 Neon planner + Gemini 4 Hydrogen executor) and **`Orchestrator (Argon)`** (`gemini-pro-orchestrator-g1-pro`), it enforces engineering standards, read-only cloud/IaC guardrails, and OS-sandbox safety across any repository you open—with zero pollution inside external projects.

---

## Quickstart (Under 5 Minutes)

```bash
# 1. Register your target workspace and link ~/.gemini/ configs idempotently
./setup.sh --work-dir ~/work/my-project

# 2. Validate JSON configs, permissions syntax, and script permissions
./setup.sh --validate

# 3. Verify custom agent discovery and run the behavioral test suite
agy agents
./tests/run_tests.sh
```

Alternatively, copy `.env.example` to `.env.local`, set `AGY_PRIMARY_WORKSPACE`, and run `./setup.sh`.

---

## Daily Workflow in External Repositories

Once installed via `./setup.sh`, Antigravity CLI automatically applies your global `settings.json`, `mcp_config.json`, `rules/`, `agents/`, and `skills/` in any external project without writing config files into that project:

1. **Launch `agy`** inside your target repository (defaults to **`Orchestrator (Neon)`**, **`agentMode: auto`**, and **`enableTerminalSandbox: true`**).
2. **Conventions auto-discovered read-only**: Global `SessionStart` hook (`hooks/global-hooks.json`) + [engineering-standards.md](.agents/rules/engineering-standards.md) surface local `docs/context/Conventions.md` and `.kiro/steering/*.md` paths automatically without copying files into external repos.
3. **Flip planner or brainstorm first**: Run `/model` (`←`/`→` or `Tab`) to switch Planner between **`Neon`** (default) and **`Argon`** (base-layer refactors, concurrency, audits); use `/grill-me` or the [design-spec](skills/design-spec/SKILL.md) skill to stress-test ideas and draft `docs/specs/` specs before coding. Never pass `--effort` with Orchestrator.
4. **Independent review & retrospective**: Invoke `code-auditor` (`pro`, read-only `sandbox`) or `/ponytail-review` before committing; use `/learn` after single corrections or the propose-only [retro](skills/retro/SKILL.md) skill for full session audits.
5. **Commit safely**: Run the [commit](skills/commit/SKILL.md) skill (`main`/`master` branch guard, secret & attribution scan, test gate, repo commit convention matching, never auto-pushes).

---

## Repository Blueprint

```text
antigravity-config/
├── .agents/
│   ├── agents/code-auditor.md           # Independent read-only pro reviewer (mainAgent + subagent)
│   ├── rules/
│   │   ├── engineering-standards.md     # Global engineering quality bar & convention discovery
│   │   └── security-sandbox.md          # Global secrets, zero-pollution & read-only cloud guardrails
│   ├── hooks.json -> .local/hooks.json
│   └── mcp_config.json -> .local/mcp_config.json
├── docs/
│   ├── cheatsheet.md                    # Daily CLI, /model, workflow, swarm & check commands
│   ├── orchestration-and-models.md      # AGY v1.5.12 models, 4-tier orchestration & quota failover
│   └── architecture-and-safety.md       # 3-tier hierarchy, hooks, sandbox, deny rules & test suite
├── hooks/
│   ├── global-hooks.json                # Global SessionStart hook (zero-copy convention discovery)
│   ├── hooks.json                       # Workspace-scoped PreToolUse & PostToolUse hooks
│   └── scripts/                         # session_start.sh, pre_tool_safety.sh, post_tool_audit.sh
├── mcp/mcp_config.json                  # Filesystem MCP server template
├── settings/settings.json               # Orchestrator (Neon), auto mode, sandbox, Deny > Ask > Allow
├── skills/
│   ├── commit/SKILL.md                  # Conventional commit + branch/secret/test gate
│   ├── design-spec/SKILL.md             # Brainstorming, 3-assumption stress test & spec gate
│   └── retro/SKILL.md                   # Propose-only transcript & harness audit skill
├── statusline/statusline.sh             # ANSI statusline with active model + subagent count
├── tests/
│   ├── run_tests.sh                     # Test suite entry point
│   ├── run_e2e_tests.sh                 # Compatibility wrapper delegating to run_tests.sh
│   └── test_suite.py                    # Schema, live agy CLI, hook, statusline & privacy tests
├── AGENTS.md                            # Repo-local governance & verification gates
├── GEMINI.md                            # Repo-local Orchestrator-first persona
├── .env.example                         # Local workspace environment template
└── setup.sh                             # Idempotent config materializer & symlink installer
```

---

## Documentation Index

| Document | Focus |
|---|---|
| [Cheatsheet](docs/cheatsheet.md) | Daily CLI flags, `/model` planner toggle, `/grill-me`, `/boost`, `design-spec`, `code-auditor`, `commit`, `retro`, `/learn`, Ponytail, `run_workflow`, `/swarm`, and check commands. |
| [Orchestration & Models Guide](docs/orchestration-and-models.md) | AGY v1.5.12 model roster (`Orchestrator`, Gemini 4, 3.8 Flash, Claude 5.5), 4-tier orchestration spectrum, and quota failover. |
| [Architecture & Safety Guide](docs/architecture-and-safety.md) | 3-tier config hierarchy, global vs. workspace scope, hook protojson contracts, OS sandbox, SRE deny matrix, and test suite. |

---

## Verification

```bash
./tests/run_tests.sh      # Full behavioral test suite (configs, live agy validation, hooks, privacy)
./setup.sh --validate     # Validate JSON syntax, permission patterns, and executable scripts
```
