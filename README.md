# Antigravity CLI Standalone Configuration Harness

A production-grade, modular configuration harness for [Google Antigravity CLI](https://antigravity.google) (`agy`). This standalone project configures Antigravity CLI as an intelligent, high-throughput secondary AI agent engine paired with **Kiro CLI Pro+** (Claude Sonnet 5.5 / Opus) for zero-pollution task offloading.

By offloading mechanical implementation, parameterized unit tests, recursive AST sweeps, documentation drafting, and linter-fix loops to Antigravity CLI (powered by Gemini 3.8 Flash and Gemini 4 Argon), engineering teams preserve high-reasoning tokens on their primary strategic agent and reduce overall token costs by **60% to 80%**.

---

## Architectural Overview

This configuration harness establishes a decoupled **Dual-Agent Architecture**:
- **Primary Strategic CLI (Kiro CLI Pro+)**: Strategic reasoning, high-level system architecture, security invariants, ADR sign-offs, and final Git branch commits.
- **Secondary Autonomous Workhorse (Antigravity CLI)**: High-throughput mechanical execution, unit test suites, AST symbol indexing, technical documentation, and static code audits.

### Dual-Agent Interaction Diagram

```
┌─────────────────────────────────┐           ┌─────────────────────────────────┐
│     Primary Strategic CLI       │           │      Antigravity CLI (agy)      │
│  • Lead Architect: Claude       │  Offload  │  • Workhorse: Gemini 3.8 Flash  │
│  • High-Level Architecture      │ ────────> │  • Mechanical Coding & Tests    │
│  • Security Invariants & ADRs   │ <──────── │  • Codebase AST Sweeps          │
│  • PR Approvals & Git Commits   │  Report   │  • Static Audits & Lint Loops   │
└─────────────────────────────────┘           └─────────────────────────────────┘
```

```mermaid
flowchart LR
    subgraph Primary ["Primary CLI (Kiro Pro+)"]
        A["Architectural Planning"] --> B["Generate Work Order"]
        F["Review & Commit Diff"]
    end

    subgraph Secondary ["Antigravity CLI Engine"]
        C["bin/agy-offload Execution"] --> D["Autonomous Tooling & Test Runner"]
        D --> E["Validate 5-Component Handoff"]
    end

    B -->|Offload Task| C
    E -->|Handoff Report| F
```

For comprehensive architectural specifications, consult:
- [Architecture Guide](docs/architecture-guide.md): 3-tier customization hierarchy, protocols, model tiers, and MCP server bridges.
- [Task Delegation Strategy Guide](docs/task-delegation-guide.md): Routing boundaries, 5-component handoff contract, and escalation gates.
- [Dual-Agent Playbook](docs/dual-agent-playbook.md): Concrete operational patterns for Protocol A (Handoffs), Protocol B (Headless CLI), and Protocol C (Split-Terminal).

---

## Token Conservation Economics

Routing repetitive or high-turn iteration tasks through top-tier frontier models exhausts expensive subscription quotas and introduces significant latency. Antigravity CLI optimizes this balance through model-tier routing:

| Workstream | Traditional Single-Agent (Lead Only) | Dual-Agent Strategy (Lead + Workhorse) | Token & Cost Savings |
|------------|--------------------------------------|-----------------------------------------|----------------------|
| **100-Test Pytest Suite Scaffolding** | ~85,000 Claude tokens ($1.28) | ~1,200 Claude tokens + ~95,000 Flash tokens ($0.038) | **~97% cost savings** |
| **Repo-Wide Linter & Ruff Convergence** | ~60,000 Claude tokens (5 turns) | ~800 Claude tokens + ~65,000 Flash tokens ($0.026) | **~96% cost savings** |
| **AST Symbol & Call-Site Graph** | ~45,000 Claude tokens | ~600 Claude tokens + ~50,000 Argon tokens ($0.050) | **~92% cost savings** |
| **Full Feature Implementation Loop** | ~180,000 Claude tokens ($2.70) | ~35,000 Claude tokens + ~140,000 Gemini tokens ($0.58) | **~78% cost savings** |

Overall, delegating mechanical tasks saves **60% to 80%** of primary agent token expenditure.

---

## Quickstart & Onboarding Workflow

Get started in under 5 minutes:

### 1. Clone the Repository
```bash
git clone https://github.com/your-username/antigravity-config.git ~/personal/antigravity-config
cd ~/personal/antigravity-config
```

### 2. Configure Your Target Workspace
Run `setup.sh` with `--work-dir` to register your local project workspace automatically into `.env.local` and runtime configurations:

```bash
# Register target workspace and link configurations idempotently
./setup.sh --work-dir ~/work/my-project
```

Alternatively, copy the provided environment template manually:
```bash
cp .env.example .env.local
# Edit .env.local with AGY_PRIMARY_WORKSPACE="$HOME/work/my-project"
./setup.sh
```

### 3. Validate Configuration Integrity
Verify runtime links, schema compliance, and zero-pollution isolation:

```bash
# Run validation check
./setup.sh --validate

# Or test with a non-mutating dry run
./setup.sh --dry-run
```

For step-by-step onboarding details, see the [Quickstart Guide](docs/quickstart.md).

---

## Delegating Tasks via `bin/agy-offload`

The configuration harness includes unified CLI automation in `bin/` to manage task delegation, sandboxed execution, and handoff verification.

```bash
# 1. Simulate execution with a dry-run
bin/agy-offload --dry-run

# 2. Offload a coding task with automated test verification
bin/agy-offload \
  --domain coding \
  --tier flash \
  --prompt "Implement slugification function in src/utils.py with unit tests" \
  --verify-cmd "pytest tests/test_utils.py -v"

# 3. Offload static analysis & linting loop
bin/agy-offload \
  --domain audit \
  --tier flash \
  --prompt "Fix ruff formatting errors across src/" \
  --verify-cmd "ruff check ."

# 4. Offload deep architectural research
bin/agy-offload \
  --target-dir ~/work/my-project \
  --domain research \
  --tier argon \
  --prompt "Map all database models and relationships in src/db/"
```

### Auxiliary Offload Utilities
- `bin/work-order-gen.py`: Generates validated JSON or Markdown work orders.
- `bin/validate-handoff.py`: Asserts that a handoff contains all 5 mandatory sections (Observation, Logic Chain, Caveats, Conclusion, Verification Method) and zero leaked secrets.

```bash
# Validate handoff report
bin/validate-handoff.py tasks/examples/sample-handoff.md --verbose
```

---

## Interactive & Headless CLI Usage

### 1. Interactive CLI Mode
Launch the interactive terminal user interface directly from the workspace:

```bash
# Launch interactive session with current workspace configuration
agy

# Launch in sandboxed mode for safe execution
agy --sandbox

# List all active subagents registered in the workspace
agy agents

# List available model endpoints
agy models
```

### 2. Delegating to Specialized Subagents
Invoke dedicated subagents configured with tailored tool allowances and model tiers:

```bash
# Implementation workhorse
agy --agent offload-worker -p "Implement API pagination in src/routes/items.py"

# Read-only symbol & AST investigator
agy --agent researcher -p "Map all handlers referencing UserService.get_user()"

# Static code & security auditor
agy --agent code-auditor -p "Scan repository for oversized rules (>24KB) and lint issues"
```

### 3. Headless Programmatic Mode (`-p` / `--print`)
Execute non-interactive automated workflows with schema validation:

```bash
# Stream headless prompt response
agy -p "Summarize project dependencies and exports"

# Structured machine-to-machine handoff with RFC 7159 JSON schema enforcement
agy -p "Audit src/auth/ and return structured vulnerability report" \
    --output-format json \
    --json-schema schemas/handoff-result.schema.json \
    --sandbox
```

---

## Subagents Catalog

Antigravity CLI provides three tailored subagents residing in `.agents/agents/`:

| Subagent | Default Model | Tools & Execution Policy | Primary Responsibilities |
|----------|---------------|--------------------------|--------------------------|
| `offload-worker` | `gemini-3.8-flash` | `read`, `write`, `shell`, `grep`, `glob` (`unrestricted`) | Repetitive boilerplate, parameterized unit tests, REST endpoints, iterative linter fixes (`[ponytail: full]`). |
| `researcher` | `gemini-3.8-flash` | `read`, `shell`, `grep`, `glob` (`read_only`) | Symbol search, AST indexing, dependency call-graph mapping, documentation discovery. |
| `code-auditor` | `gemini-4-argon` | `read`, `shell`, `grep`, `glob` (`test_execution`) | Static analysis, test execution, security scans, rule budget verification. |

For authoring and customizing subagents, see the [Subagents Guide](docs/subagents-guide.md).

---

## Modular Skills Catalog & Ponytail

### Built-in Skills (`skills/`)
Configurations adhere to progressive disclosure (`SKILL.md` <= 15KB with reference material in `references/`):
- `task-offload`: Ingests work orders, executes tasks in sandbox, and produces 5-component handoffs.
- `codebase-research`: AST exploration, dependency call graphs, symbol resolution.
- `doc-synthesizer`: Technical documentation, Google/Sphinx docstrings, OpenAPI specs, changelogs.
- `code-audit`: Static analysis, security scanning, linting loops, test execution.

For creating and extending skills, see the [Skills Guide](docs/skills-guide.md).

### Ponytail: Lazy Senior Dev Mode
[Ponytail](docs/ponytail-guide.md) provides a high-efficiency engineering persona: **the smallest change that fully solves the task**, with zero unnecessary bloat or over-engineering.

- `/ponytail`: Activates lazy senior dev mode (`lite`, `full`, `ultra`).
- `/ponytail-review`: Quality code review of a diff or commit.
- `/ponytail-audit`: Whole-repository audit for dead code, security holes, and structural debt.
- `/ponytail-debt`: Ledger of deferred shortcuts and `shortcut:` comments.
- `/ponytail-gain`: Measured token, cost, and LOC savings display.
- `/ponytail-help`: Reference of ponytail levels and commands.

For full details, see the [Ponytail Guide](docs/ponytail-guide.md).

---

## Complete Documentation Index

| Guide | Description |
|-------|-------------|
| [Quickstart Guide](docs/quickstart.md) | 5-minute onboarding, workspace setup, and first task offload. |
| [Architecture Guide](docs/architecture-guide.md) | Comprehensive 3-tier customization hierarchy, execution modes, and MCP bridges. |
| [Task Delegation Guide](docs/task-delegation-guide.md) | Delegation matrix, 5-component handoff contract, and escalation boundaries. |
| [Dual-Agent Playbook](docs/dual-agent-playbook.md) | Practical recipes for Protocols A, B, and C cutting token burn by 60–80%. |
| [Cheatsheet](docs/cheatsheet.md) | One-page reference for CLI flags, slash commands, and test runners. |
| [Subagents Guide](docs/subagents-guide.md) | Authoring subagents, model tiers, and tool policies. |
| [Skills Guide](docs/skills-guide.md) | Progressive disclosure rules, frontmatter schema, and skill development. |
| [Hooks & Safety Guide](docs/hooks-and-safety.md) | Lifecycle hooks (`hooks.json`), protojson camelCase contracts, and sandbox isolation. |
| [Ponytail Guide](docs/ponytail-guide.md) | Lazy senior dev mode, YAGNI enforcement, and ponytail slash commands. |
| [Testing Guide](docs/testing-guide.md) | Architecture of the 5-tier 171-test E2E verification harness. |
| [Test Infrastructure](docs/TEST_INFRA.md) | Test environment layout, mock boundaries, and isolation guarantees. |
| [Test Readiness Checklist](docs/TEST_READY.md) | Verification checklist and test suite execution requirements. |

---

## Directory Structure Blueprint

```text
antigravity-config/
├── .agents/
│   ├── agents/                   # Specialized subagents (offload-worker, researcher, code-auditor)
│   ├── rules/                    # Scoped rules <=24KB (delegation-rules, security-sandbox)
│   ├── hooks.json                # Project lifecycle hook interceptors
│   └── mcp_config.json           # Project MCP server definitions
├── bin/
│   ├── agy-offload               # Unified offload CLI wrapper
│   ├── work-order-gen.py         # Work order generator script
│   └── validate-handoff.py       # 5-component handoff validator
├── docs/                         # Comprehensive architectural and operational guides
│   ├── quickstart.md             # 5-minute onboarding guide
│   ├── architecture-guide.md     # Architectural survey and hierarchy
│   ├── task-delegation-guide.md  # Delegation matrix & handoff contract
│   ├── dual-agent-playbook.md    # Real-world dual-agent recipes
│   ├── cheatsheet.md             # One-page command reference
│   ├── subagents-guide.md        # Custom subagent authoring
│   ├── skills-guide.md           # Modular skills & progressive disclosure
│   ├── hooks-and-safety.md       # Lifecycle hooks & security guardrails
│   ├── ponytail-guide.md         # Lazy senior dev mode
│   ├── testing-guide.md          # 5-tier E2E testing framework
│   ├── TEST_INFRA.md             # Test infrastructure documentation
│   └── TEST_READY.md             # Test readiness checklist
├── hooks/
│   ├── hooks.json                # Starter lifecycle hooks template
│   └── scripts/                  # Executable validation & logging hooks
├── mcp/
│   └── mcp_config.json           # Starter MCP configuration template
├── schemas/
│   ├── work-order.schema.json     # JSON schema for work orders
│   └── handoff-result.schema.json # JSON schema for handoff results
├── settings/
│   └── settings.json             # Starter machine settings template
├── skills/
│   ├── task-offload/             # Work order parsing, staging & execution
│   ├── codebase-research/        # AST search & symbol mapping
│   ├── doc-synthesizer/          # Technical documentation & docstrings
│   └── code-audit/               # Static analysis & test verification
├── statusline/
│   └── statusline.sh             # Custom terminal statusline telemetry
├── tasks/
│   └── examples/                 # Sample work orders and handoff reports
├── tests/
│   ├── run_e2e_tests.sh          # 5-tier test harness runner
│   └── e2e/                      # 171 automated unit & boundary test suites
├── AGENTS.md                     # Universal repository steering guidelines (<=24KB)
├── GEMINI.md                     # Gemini workhorse behavioral directives (<=24KB)
├── .env.example                  # Environment configuration template
├── setup.sh                      # Dynamic installer and validator
├── .gitignore                    # Git ignore patterns protecting vital configs
└── README.md                     # Project documentation and quickstart
```

---

## Verification & Testing Harness

This repository includes a comprehensive 5-tier automated test harness (171 tests) validating features, boundaries, interactions, and security:

```bash
# Execute the full 171-test E2E suite
./tests/run_e2e_tests.sh

# Run specific tiers
./tests/run_e2e_tests.sh --tier 1   # Feature Coverage (75 tests)
./tests/run_e2e_tests.sh --tier 2   # Boundary & Corner Cases (75 tests)
./tests/run_e2e_tests.sh --tier 3   # Interactions (10 tests)
./tests/run_e2e_tests.sh --tier 4   # Real-World Workloads (4 tests)
./tests/run_e2e_tests.sh --tier 5   # Adversarial Hardening (7 tests)
```

---

## Security, Privacy & Zero-Pollution Invariants

- **Zero-Pollution Guarantee**: Never contaminates `$KIRO_CONFIG_ROOT` or `$PRIMARY_CLI_CONFIG`.
- **Zero Secrets**: Scanned to guarantee no API keys, private tokens, or credentials exist in tracked files.
- **Rule Cap Compliance**: All rule files strictly observe the 24,000-byte per-file limit and the 20,000-token shared budget.
- **Fail-Closed Permissions**: Evaluates bash commands via `Deny > Ask > Allow` with unconditional denial of destructive operations.

---

## License

MIT License. Free for open-source and individual usage.
