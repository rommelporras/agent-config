# Antigravity CLI Repository Steering Rules (AGENTS.md)

Authoritative repository-level steering directives, multi-agent coordination protocols, and engineering governance for `~/personal/antigravity-config`.

---

## 1. Zero-Pollution & Repository Boundary Invariants

This repository (`~/personal/antigravity-config`) is an independent, standalone AI configuration workspace designed to operate as a high-throughput secondary agent engine.

### Strict Isolation Guardrails
1. **Zero Pollution in Primary CLI**: Under no circumstances shall any Antigravity configuration files, rules, subagents, skills, lifecycle hooks, or settings (`AGENTS.md`, `GEMINI.md`, `.agents/`, `hooks.json`, `mcp_config.json`, `settings.json`) be created in or copied to the primary CLI configuration repository (`$PRIMARY_CLI_CONFIG` / `$KIRO_CONFIG_ROOT`).
2. **Filesystem Confinement**: All Antigravity CLI operational artifacts, temporary files, test scratchpads, and custom configs must reside strictly within `~/personal/antigravity-config` (or linked user paths under `~/.gemini/`).
3. **Decoupled Inter-Agent Communication**: Coordination between Kiro CLI Pro+ and Antigravity CLI occurs strictly through decoupled mechanisms: asynchronous file handoffs, programmatic headless CLI calls (`agy -p`), or operator-supervised split-terminal sessions.

---

## 2. Dual-Agent Task Offloading Protocol

Antigravity CLI functions as the high-throughput, cost-efficient secondary workhorse paired with Kiro CLI Pro+ (Claude Sonnet 5.5 / Opus Lead Architect).

### 2.1 The Three Coordination Protocols
- **Protocol A (Standardized File Handoff)**: Asynchronous task execution coordinated via work orders (`tasks/work-orders/WO-*.md`) and completed via standardized 5-component handoff reports (`WO-*-handoff.md`).
- **Protocol B (Headless CLI Programmatic Execution)**: Automated single-turn execution invoked via `agy -p "<prompt>" --model <model> --output-format json --json-schema <schema> --sandbox` returning RFC 7159 compliant structured JSON.
- **Protocol C (Interactive Dual-Harness)**: Real-time side-by-side terminal sessions (tmux / split panes) where Kiro plans architecture and Antigravity executes mechanical implementation.

### 2.2 Task Delegation Matrix & Routing Boundaries
- **Offload to Antigravity CLI**:
  - Boilerplate generation, REST CRUD stubs, database models, and DTOs.
  - Parameterized unit test suite authoring (pytest, Vitest, Jest) and mock fixture creation.
  - Repository-wide AST sweeps, recursive grep searches, and symbol mapping.
  - Markdown documentation drafting, OpenAPI/Swagger specifications, and changelogs.
  - Iterative linter-fix and typecheck loops (`ruff`, `mypy`, `eslint`) executed to exit code 0.
- **Retain Exclusively in Kiro CLI Pro+**:
  - High-ambiguity strategic architecture, domain boundaries, and ADR sign-offs.
  - Critical security invariants, IAM policies, and credential rotations.
  - Mutating cloud infrastructure commands (`terraform apply`, `kubectl apply`).
  - Final pull request reviews and Git branch commits to shared repositories.

---

## 3. Directory Layout & Configuration Architecture

Configurations adhere to a strict 3-tier hierarchy:
- **Tier 1 (Machine Runtime)**: `~/.gemini/antigravity-cli/settings.json` governing host permissions and statusline.
- **Tier 2 (Global Customizations)**: `~/.gemini/config/` containing global skills, rules, and agents.
- **Tier 3 (Workspace Project)**: `~/personal/antigravity-config/` containing repository-specific assets.

### Workspace Structure
```text
~/personal/antigravity-config/
├── .agents/
│   ├── agents/          # Custom subagents (offload-worker, researcher, code-auditor)
│   ├── rules/           # Scoped rules (delegation-rules.md, security-sandbox.md)
│   ├── hooks.json       # Workspace lifecycle hooks
│   └── mcp_config.json  # Workspace MCP servers
├── AGENTS.md            # Root repository steering rules (this file)
├── GEMINI.md            # Root Gemini agent persona directives
├── README.md            # Project quickstart and maintenance manual
├── .gitignore           # Git ignore patterns (protects vital configs)
├── setup.sh             # Idempotent POSIX setup and symlink installer
├── docs/                # Architecture and task delegation guides
├── settings/            # Starter settings.json template
├── hooks/               # Starter hooks.json template
├── mcp/                 # Starter mcp_config.json template
└── skills/              # Starter skills (task-offload, codebase-research, etc.)
```

---

## 4. Safety Guardrails & Subagent Command Policies

Autonomous execution requires strict adherence to operating system boundaries and command execution policies.

### 4.1 Subagent Command Execution Policies
Subagents (`offload-worker`, `researcher`, `code-auditor`) utilizing the `run_command` tool must observe these constraints:
1. **Terminal Sandbox Enforcement**: All terminal bash commands must execute within the OS-level sandbox (`--sandbox`) utilizing Linux kernel namespaces and cgroups to prevent unauthorized root modifications or raw network sockets.
2. **Permission Evaluation Precedence**: The engine evaluates commands using strict precedence: `Deny > Ask > Allow`.
3. **Unconditionally Denied Commands**:
   - Destructive filesystem commands: `rm -rf /`, `mkfs *`, `dd *`, `shutdown *`.
   - Mutating cloud / cluster commands: `*terraform apply*`, `*kubectl apply*`, `*helm install*`.
   - Destructive VCS commands: `git push --force *`, `git clean -fdx /`.
4. **Read-Only Infrastructure Policy**: Agents must never mutate cloud infrastructure or modify production secrets.
5. **Pre-Execution Validation**: Hook interceptors (`PreToolUse` in `hooks.json`) validate bash command strings prior to execution.

---

## 5. Engineering Standards & Quality Assurance Gates

All contributions within this repository must conform to professional engineering standards:

### 5.1 Standards
- **Python Code**: Adhere to PEP-8, enforce strict type annotations, verify using `ruff check` and `mypy`.
- **Bash Scripts**: Write POSIX-compliant scripts starting with `#!/usr/bin/env bash` or `#!/bin/sh` with `set -euo pipefail`.
- **JSON Configurations**: All JSON files must be syntactically valid JSON (validated via `jq empty <file>`).
- **Markdown Documentation**: Clear headings, valid relative links, and zero broken references.

### 5.2 Mandatory 5-Component Handoff Protocol
Every completed offload task must produce a structured handoff containing:
1. **Observation**: Verbatim file paths, line numbers, compiler/linter error traces, tool commands executed.
2. **Logic Chain**: Step-by-step reasoning linking observations directly to the applied code modifications.
3. **Caveats**: Uninvestigated edge cases, simulated dependencies, or environmental prerequisites (or "No caveats").
4. **Conclusion**: Task outcome (`DONE`, `DONE_WITH_CONCERNS`, or `BLOCKED`) and list of modified files.
5. **Verification Method**: Concrete, independent test commands (`pytest`, `ruff`) to re-verify results.

---

## 6. Context Budgeting & Rule Invariants

To guarantee deterministic model execution and avoid system prompt truncation:
1. **Per-File Cap (24,000 Bytes)**: This file and all scoped rule files (`.agents/rules/*.md`) must strictly remain <= 24,000 bytes.
2. **Aggregate Token Budget (20,000 Tokens)**: Cumulative always-on steering rules must not exceed the shared 20,000 token limit (`defaultRulesBudget`). Root rules (`AGENTS.md` + `GEMINI.md`) must consume < 10,000 tokens combined.
3. **Progressive Disclosure**: Detailed domain reference material must be placed in `references/` subdirectories rather than inlined into always-on rule files.
