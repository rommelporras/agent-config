# Custom Subagents Architecture & Authoring Guide (`docs/subagents-guide.md`)

This guide provides an exhaustive technical reference for defining, scoping, configuring, and authoring specialized autonomous subagents within the Standalone Antigravity CLI system.

---

## 1. Multi-Agent Architecture Overview

Antigravity CLI employs a decoupled multi-agent topology designed to separate high-level strategic reasoning from repetitive, high-throughput implementation work. When paired with a lead architect such as Kiro CLI Pro+ or run independently via the coordinator harness, Antigravity CLI delegates targeted subtasks to specialized worker personas.

```text
┌────────────────────────────────────────────────────────┐
│             Lead Orchestrator / Coordinator            │
│       (Strategic Planning, ADRs, PR Verification)      │
└───────────┬────────────────────────────────┬───────────┘
            │                                │
            ▼                                ▼
┌─────────────────────────┐      ┌─────────────────────────┐
│     offload-worker      │      │       code-auditor      │
│  (Implementation, TDD,  │      │   (Static Analysis,     │
│   Refactoring, Fixes)   │      │    Security & Tests)    │
└─────────────────────────┘      └─────────────────────────┘
            │
            ▼
┌─────────────────────────┐
│       researcher        │
│   (AST Search, Grep,    │
│    Symbol Exploration)  │
└─────────────────────────┘
```

Subagent definitions reside under `.agents/agents/*.md`. Each definition is a self-contained markdown document containing:
1. **YAML Frontmatter**: Defines agent metadata, model tier, tool access policies, and execution permissions.
2. **System Persona Prompt**: Specifies operational directives, domain boundaries, error handling protocols, and handoff standards.

---

## 2. Frontmatter Schema Specification

Every subagent file under `.agents/agents/*.md` must begin with a valid YAML frontmatter block enclosed by triple-dashed delimiters (`---`). The schema is strictly verified by the test harness (`tests/e2e/common.py`):

```yaml
---
name: custom-worker
description: Declarative summary of specialized capabilities and intent matching triggers.
subagent: true
tools:
  - read_file
  - write_file
  - edit_file
  - run_command
model: gemini-3.8-flash
commandExecutionPolicy: unrestricted
---
```

### Field Definitions

| Field | Type | Required | Description & Constraints |
|---|---|---|---|
| `name` | `string` | **Yes** | Unique identifier matching regex `^[a-z0-9-]+$`. Must be lowercase alphanumeric with hyphens. Matches filename without `.md`. |
| `description` | `string` | **Yes** | Detailed description of capabilities. Used by the coordinator for automatic intent routing and dynamic agent dispatch. |
| `subagent` | `boolean` | **Yes** | Must be explicitly `true` to register the file as an autonomous subagent. |
| `tools` | `list[string]` | **Yes** | Permitted tool list. Non-empty. Enforces least-privilege access boundaries. |
| `model` | `string` | **Yes** | Model identifier selecting execution engine (`gemini-3.8-flash`, `gemini-2.5-flash`, `gemini-4-argon`, `gemini-2.5-pro`). |
| `commandExecutionPolicy` | `string` | Optional | Shell permission policy: `read_only`, `test_execution`, `safe_only`, or `unrestricted`. |

---

## 3. Tool Policies & Least-Privilege Scoping

To ensure host security and prevent unintended modifications, subagents operate under strict tool access controls. Never grant more tools than required for the agent's specific domain:

```text
┌─────────────────┬─────────────┬──────────────┬─────────────┬──────────────────────────┐
│ Subagent        │ read_file   │ write_file   │ edit_file   │ run_command (shell)      │
├─────────────────┼─────────────┼──────────────┼─────────────┼──────────────────────────┤
│ researcher      │ ALLOW       │ DENIED       │ DENIED      │ ALLOW (safe/read-only)   │
│ code-auditor    │ ALLOW       │ DENIED       │ DENIED      │ ALLOW (test-runner only) │
│ offload-worker  │ ALLOW       │ ALLOW        │ ALLOW       │ ALLOW (unrestricted)     │
└─────────────────┴─────────────┴──────────────┴─────────────┴──────────────────────────┘
```

### Policy Enforcement Mechanics
- **Tool-Level Isolation**: Read-only agents (`researcher`, `code-auditor`) omit `write_file` and `edit_file` from their `tools:` declarations, preventing file writes by agent capabilities.
- **Terminal Sandbox & Safety Interception**: All shell commands invoked via `run_command` execute within the OS namespace sandbox (`--sandbox`). Destructive host commands (`sudo`, `mkfs`, `rm -rf /`, `git push --force`, cloud mutating commands) are unconditionally denied by the OS sandbox and `hooks/scripts/pre_tool_safety.sh`.
- **Worker Autonomy**: `offload-worker` possesses `write_file`, `edit_file`, and `run_command` to implement code edits, scaffold unit tests, and run local linters to convergence.

---

## 4. Model Tiers: Flash vs. Argon Economics

Antigravity CLI leverages two complementary Gemini frontier model tiers to balance execution throughput and token expenditure:

### 1. High-Throughput Worker Tier (`gemini-3.8-flash` / `gemini-2.5-flash`)
- **Primary Use Cases**: Mechanical code generation, REST API stubs, parameterized unit tests, AST symbol scans, markdown documentation drafting, and linter-fix iterations.
- **Performance Characteristics**: Sub-second TTFT (Time To First Token), high token generation rate (150+ tokens/sec), significantly lower cost per million tokens.
- **Assigned Agents**: `offload-worker`, `researcher`.

### 2. Deep Reasoning & Audit Tier (`gemini-4-argon` / `gemini-2.5-pro`)
- **Primary Use Cases**: Multi-repository architectural analysis, subtle concurrency bug investigation, adversarial security scanning, cryptographic invariant audits, and complex refactoring plans.
- **Performance Characteristics**: Advanced contextual reasoning, exhaustive chain-of-thought verification, higher per-token investment.
- **Assigned Agents**: `code-auditor`, strategic coordinators.

---

## 5. Built-in Subagent Catalog

The repository ships with three battle-tested subagents under `.agents/agents/`:

### 5.1 `offload-worker` (`.agents/agents/offload-worker.md`)
- **Role**: High-throughput coding and refactoring engine.
- **Tool Scoping**: `read`, `write`, `shell`, `grep`, `glob`.
- **Command Policy**: `unrestricted` (scoped to workspace).
- **Core Directives**:
  - Implements features, bug fixes, and unit tests adhering to Test-Driven Development (TDD).
  - Inspects existing codebase conventions before modifying code.
  - Runs local verification commands to verify clean exit codes.
  - Returns standardized 5-component handoff reports (`Observation`, `Logic Chain`, `Caveats`, `Conclusion`, `Verification Method`).

### 5.2 `researcher` (`.agents/agents/researcher.md`)
- **Role**: Read-only codebase explorer and symbol surveyor.
- **Tool Scoping**: `read`, `shell`, `grep`, `glob`.
- **Command Policy**: `read_only`.
- **Core Directives**:
  - Traverses directory trees, traces symbol definitions, and extracts import dependency graphs.
  - Produces structured evidence citations with exact file paths and line numbers.
  - Strictly forbidden from creating, editing, or deleting files.

### 5.3 `code-auditor` (`.agents/agents/code-auditor.md`)
- **Role**: Quality assurance, security scanning, and verification gate.
- **Tool Scoping**: `read`, `shell`, `grep`, `glob`.
- **Command Policy**: `test_execution`.
- **Core Directives**:
  - Executes linters (`ruff`, `eslint`, `shellcheck`), formatters, and type checkers (`mypy`, `tsc`).
  - Scans diffs for credential leaks, path traversal hazards, and shell injection vulnerabilities.
  - Emits clear verdicts: `PASS`, `PASS_WITH_WARNINGS`, or `BLOCK` with actionable remediation steps.

---

## 6. How to Author a Custom Subagent

Follow these steps to create and register a new domain-specific subagent:

### Step 1: Create the Subagent Markdown File
Create a new file under `.agents/agents/<name>.md`. The filename must match the `name` field in the frontmatter:

```bash
touch .agents/agents/database-migrator.md
```

### Step 2: Write the Frontmatter
Specify metadata, least-privilege tool list, model tier, and execution policy:

```yaml
---
name: database-migrator
description: Schema migration specialist for PostgreSQL, Alembic, and Prisma ORM migrations.
subagent: true
tools:
  - read
  - write
  - shell
  - grep
model: gemini-3.8-flash
commandExecutionPolicy: unrestricted
---
```

### Step 3: Write the Agent Persona Prompt
Below the frontmatter, write explicit, imperative instructions defining identity, responsibilities, safety boundaries, and output formats:

```markdown
# Database Migrator Persona

You are the Database Migrator, an autonomous specialist subagent in the Antigravity CLI system. Your purpose is to generate, inspect, and validate database migration scripts and ORM schemas.

## Operational Responsibilities
1. Inspect existing migration history and models before drafting schema changes.
2. Generate idempotent, backward-compatible migration files (e.g., nullable column additions, reversible migrations).
3. Validate syntax and run migration dry-runs using local CLI tools (`alembic check`, `prisma validate`).
4. Never execute irreversible destructive migrations (`DROP TABLE`, `DROP DATABASE`) without explicit user sign-off.
5. Report all generated files and rollback steps in a standardized handoff report.
```

### Step 4: Verify Subagent Registration
Run the E2E verification suite to confirm that the new subagent conforms to frontmatter schemas and boundary checks:

```bash
./tests/run_e2e_tests.sh --tier 1
```

---

## 7. Related Guides & Documentation

- [Architecture Guide](architecture-guide.md) — 3-Tier customization hierarchy and system execution modes.
- [Task Delegation Guide](task-delegation-guide.md) — Multi-agent offload protocols and token conservation.
- [Skills Guide](skills-guide.md) — Progressive disclosure and modular skill authoring.
- [Hooks & Safety Guide](hooks-and-safety.md) — OS-level sandboxing, tool interceptors, and safety policies.
- [Testing Guide](testing-guide.md) — 5-tier E2E testing framework and boundary validation.
- [Root Steering Rules](../AGENTS.md) — Authoritative governance and zero-pollution invariants.
