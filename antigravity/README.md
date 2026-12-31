# Antigravity CLI Configuration Harness

An **Orchestrator-first**, path-agnostic configuration harness for [Google Antigravity CLI](https://antigravity.google) (`agy` v1.5.12+). Built around **`Orchestrator (Neon)`** (default) with standalone **`Gemini Neon (Medium)`** / **`Gemini Neon (High)`** options, it enforces engineering standards, read-only cloud/IaC guardrails, and OS-sandbox safety globally via `~/.gemini/`—with zero pollution inside external projects.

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
# 1. Materialize .local/ configs for your workspace, then link active harnesses via root ../setup.sh
#    (../setup.sh defaults to antigravity-only unless .local/harnesses.env or --harnesses enables codex/claude)
./setup.sh --materialize-only --work-dir ~/work/my-project
../setup.sh
# Or enable sibling harnesses explicitly for one run:
../setup.sh --harnesses antigravity,codex

# (Optional) Also install or update third-party plugins (ponytail, ui-ux-pro-max) into ~/.gemini/config/plugins/
./setup.sh --plugins

# 2. Validate JSON syntax, command(...) permission patterns, and script integrity
./setup.sh --validate

# 3. Verify custom agent discovery (offline validation subcommand) and run tests
agy agents
./tests/run_tests.sh
```

Alternatively, copy `.env.example` to `.env.local`, set `AGY_PRIMARY_WORKSPACE` (and colon-separated `AGY_EXTRA_TRUSTED_WORKSPACES` if needed), and run `./setup.sh --materialize-only && ../setup.sh`.

---

## Daily Workflow in External Repositories

1. **Launch plain `agy`** inside any repository: defaults to **`Orchestrator (Neon)`**, **`agentMode: auto`**, and **`enableTerminalSandbox: true`**, so safe in-sandbox reads and tests run automatically without `--dangerously-skip-permissions` while `ask` gates still guard commits, pushes, and package installs (see [Architecture & Safety](docs/architecture-and-safety.md)).
2. **Read-only convention & active-harness discovery**: Global `SessionStart` (`hooks/global-hooks.json`) emits fixed presence labels (`AGENTS.md`, `docs/context/Conventions.md`, `.kiro/steering/*.md`) and the resolved active harness mode (`AGY-only`, `AGY+Codex`, `AGY+Claude`, or `AGY+Codex+Claude` from `../.local/harnesses.env`) without injecting raw filenames or writing AGY files into external repos (`hooks/scripts/repo_map.py` remains an optional standalone CLI helper; `AGY_REPO_MAP=0` disables).
3. **Select model or spec first**: Keep **`Orchestrator (Neon)`** (default) or use `/model` for standalone **`Gemini Neon (Medium)`** / **`Gemini Neon (High)`** (higher reasoning/security/shared-base work; see [Orchestration & Models](docs/orchestration-and-models.md)), `/grill-me` for quick alignment interviews, or the [design-spec](skills/design-spec/SKILL.md) skill for saved specs.
4. **Review & improve**: Apply domain skills (`go-systems-security`, `python-systems-sre`, `react-vite-ts`) when working in Go/Python/React repos, run `code-auditor` (`pro`, read-only), `/diff-review`, or `/blast-radius` before concluding non-trivial work, delegate risk-specific checks to specialist reviewers (`upgrade-provenance-reviewer`, `state-transition-reviewer`, `delivery-boundary-reviewer`), run `/milestone-signoff` (`skills/milestone-signoff/SKILL.md`) for mode-aware pinned handoffs, and use `/learn`, [retro](skills/retro/SKILL.md) (`skills/retro/scripts/analyze_usage.py`), `/correct`, or repo-local `/learn-brain-sweep` (`../.agents/skills/learn-brain-sweep/SKILL.md`, explicit-only local `0600` digest default) after friction.
5. **Commit safely**: Run the [commit](skills/commit/SKILL.md) skill (matches repo commit conventions, guards `main`/`master`, scans secrets/attribution, enforces verification gates, and never auto-pushes).

For multi-session work, explicitly invoke `/checkpointed-code-audit` to write a read-only audit spec, then `/checkpointed-slice-executor` to plan and execute approved slices. [Code audit skill](../shared/skills/checkpointed-code-audit/SKILL.md) · [Slice executor skill](../shared/skills/checkpointed-slice-executor/SKILL.md)

---

## Repository Blueprint

```text
tethys/antigravity/
├── .agents/
│   ├── agents/
│   │   ├── code-auditor.md              # Independent read-only pro reviewer & spec auditor
│   │   ├── delivery-boundary-reviewer.md # CLI/HTTP/browser/file/export byte & side-effect reviewer
│   │   ├── state-transition-reviewer.md # Lock/auth/revision/limit/async interleaving reviewer
│   │   └── upgrade-provenance-reviewer.md # Earlier-writer/new-reader persisted-state reviewer
│   ├── rules/
│   │   ├── antigravity-workflow.md      # Antigravity orchestrator, subagent & sandbox rules
│   │   └── shared-standards.md          # Generated from ../shared/AGENTS.md by ../setup.sh (gitignored)
│   └── mcp_config.json -> .local/mcp_config.json  # Standalone setup.sh only (gitignored; not created in tethys)
├── docs/
│   ├── TODO.md                          # Active session handoff & improvement backlog
│   ├── architecture-and-safety.md       # Precedence, symlinks, sandbox, deny matrix & test suite
│   ├── cheatsheet.md                    # Daily CLI flags, skills, verification & setup commands
│   ├── desktop-app.md                   # Antigravity 2.0 desktop/WSL coexistence & presets
│   ├── desktop-permissions.md           # Copy-paste Desktop UI regex/file rules & sync tracker
│   ├── orchestration-and-models.md      # Model roster, 4-tier orchestration & quota failover
│   └── skills-guide.md                  # Lifecycle guide, tie-breakers & copy-paste skill prompts
├── hooks/
│   ├── global-hooks.json                # Global SessionStart hook (zero-copy convention discovery)
│   └── scripts/
│       ├── repo_map.py                  # Optional standalone public symbol map CLI (AGY_REPO_MAP=0 disables)
│       └── session_start.sh             # Emits startup status, convention-presence labels & active harness mode
├── mcp/
│   ├── mcp_config.json                  # Path-agnostic filesystem MCP server template
│   └── mcp_config.example.json          # Pinned MCP server example for root ../setup.sh
├── settings/settings.json               # Orchestrator (Neon), auto mode, sandbox, Deny > Ask > Allow
├── skills/                              # 6 dedicated AGY skills + 15 from ../shared/skills/ (21 installed links)
│   ├── commit/SKILL.md                  # Repo-convention-first commit, secret/test gate & body rules
│   ├── design-spec/SKILL.md             # Brainstorming, 3-assumption stress test & spec verification
│   ├── in-your-own-words/SKILL.md       # Explicit /in-your-own-words goal restatement skill
│   ├── milestone-signoff/SKILL.md       # Candidate-pinned baseline + invariant signoff & handoff
│   ├── react-vite-ts/SKILL.md           # React/Vite/TS untrusted UI, runtime API guards & a11y
│   └── retro/
│       ├── SKILL.md                     # Propose-only transcript & harness audit skill
│       ├── references/prose-ablation.md # Optional multi-file prose audit & blinded ablation guide
│       └── scripts/
│           ├── analyze_usage.py         # Thin CLI shim for usage_analyzer
│           └── usage_analyzer/          # Modular transcript, cache-hit & waste-detector package
├── scripts/setup_helpers.sh             # Prerequisite, env, validation & materialize helpers for setup.sh
├── statusline/statusline.sh             # ANSI statusline (model, cwd, git, ctx, cache, quota, subagents)
├── tests/
│   ├── run_tests.sh                     # Test suite entry point
│   ├── schemas.py                       # Shared paths, budget constants & JSON schemas
│   ├── hygiene_helpers.py               # Rule-budget, frontmatter, link & privacy helpers
│   ├── test_agy_validation.py           # Live agy CLI validation (opt-in) & policy/regex tests
│   └── test_*.py                        # Modular schema, hook, statusline, budget, setup & analyzer tests
├── AGENTS.md                            # Repo-local governance & verification gates
├── .env.example                         # Local workspace & optional Kiro env template
└── setup.sh                             # Idempotent config materializer & symlink installer
```

---

## Documentation Index

| Document | Focus |
|---|---|
| [Skills & Workflows Guide](docs/skills-guide.md) | Lifecycle map, invocation modes, "use X not Y" tie-breakers, and copy-paste prompts. |
| [Cheatsheet](docs/cheatsheet.md) | CLI flags, skills, verification loops, and `setup.sh` maintenance commands. |
| [Orchestration & Models](docs/orchestration-and-models.md) | AGY v1.5.12+ model roster, task routing, 4-tier orchestration, and quota failover. |
| [Architecture & Safety](docs/architecture-and-safety.md) | Customization precedence, symlinks, sandbox vs. skip-permissions, deny matrix, and tests. |
| [Desktop App (Antigravity 2.0)](docs/desktop-app.md) | CLI vs. Desktop coexistence and WSL permission presets. |
| [Desktop Permissions](docs/desktop-permissions.md) | Copy-paste Desktop UI regex/file rules and manual sync tracker. |
| [TODO & Session Handoff](docs/TODO.md) | Active pause/resume handoff notes and repository improvement backlog. |

---

## Uninstall / Rollback

When installed via root `../setup.sh`, roll back a specific run using its printed backup directory:

```bash
../setup.sh --rollback "$backup_dir"
```

To manually remove global Antigravity symlinks (prefer `../setup.sh --rollback` above because `~/.gemini/antigravity-cli/settings.json` is a `0600` key-merged regular file preserving runtime keys, not a symlink):

```bash
rm -f ~/.gemini/config/mcp_config.json \
      ~/.gemini/config/hooks.json \
      ~/.gemini/config/rules \
      ~/.gemini/config/agents
for link in ~/.gemini/config/skills/*; do [ -L "$link" ] && rm -f "$link"; done
rmdir ~/.gemini/config/skills 2>/dev/null || true
```

---

## Verification

```bash
./setup.sh --validate     # JSON syntax, command(...) rules, executable scripts & bash -n
./tests/run_tests.sh      # Full suite (configs, dual rule budget, .agents/skills + docs hygiene, hooks, setup, privacy)
```
