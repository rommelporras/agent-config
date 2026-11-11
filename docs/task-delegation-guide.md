# Task Delegation & Offloading Strategy Guide

Operational task delegation, token economics optimization, domain routing matrices, and multi-agent interaction protocols between Kiro CLI Pro+ and Antigravity CLI.

---

## 1. Executive Summary & Dual-Agent Topology

### 1.1 The Dual-Agent Architectural Vision
Engineering with autonomous AI agents requires optimizing both cognitive reasoning power and operational token economics. In complex production repositories, routing every task—regardless of complexity—through top-tier models with deep internal deliberation loops leads to rapid subscription quota exhaustion, throttling, and unnecessary latency.

This guide establishes the operational contract for a **Dual-Agent Architecture**:
- **Kiro CLI Pro+ (Lead Architect & Incident Commander)**: Driven by Claude Sonnet 5.5 and Claude Opus with high-effort reasoning enabled. Serves as the primary orchestrator governing high-ambiguity planning, core algorithmic invariants, infrastructure architecture, production SRE incident triage, and pull request sign-offs.
- **Antigravity CLI (High-Throughput Autonomous Workhorse)**: Driven by Gemini 3.8 Flash (rapid, low-cost iterations) and Gemini 4 Argon (deep code comprehension) running under `~/personal/antigravity-config`. Serves as the secondary workhorse executing high-volume code scaffolding, unit test generation, AST codebase sweeps, documentation drafting, and iterative linter-fix loops.

```text
+-----------------------------------------------------------------------------------+
|                           Kiro CLI Pro+ (Lead Architect)                          |
|  - Engine: Claude Sonnet 5.5 / Opus                                               |
|  - Mode: High-effort internal reasoning (enableThinking: true)                    |
|  - Scope: Architectural design, security invariants, ADRs, final Git commits      |
+-----------------------------------------------------------------------------------+
                                         │
                   Delegation /          │          Asynchronous Handoff /
                   Offloading Invocations│          Structured JSON Results
                                         ▼
+-----------------------------------------------------------------------------------+
|                        Antigravity CLI (Secondary Workhorse)                      |
|  - Location: ~/personal/antigravity-config                                        |
|  - Engine: Gemini 3.8 Flash (high speed) & Gemini 4 Argon (code intelligence)    |
|  - Mode: Autonomous OS-sandboxed execution (--sandbox --mode auto)                |
|  - Scope: Scaffolding, DTOs, unit tests, grep/AST sweeps, docs, lint-fix loops     |
+-----------------------------------------------------------------------------------+
```

### 1.2 Core Objectives & Cost Conservation Goals
By delegating mechanical and high-turn iterative tasks from Kiro CLI Pro+ to Antigravity CLI, engineering teams achieve:
1. **60%–80% Reduction in Claude Pro+ Token Burn**: Prevents quota exhaustion on expensive Claude tokens by offloading high-volume text generation.
2. **3x Faster Turnaround on Mechanical Tasks**: Gemini 3.8 Flash processes multi-file generation and repository indexing in seconds.
3. **Context Window Hygiene**: Keeps Kiro CLI Pro+'s conversation context clean, focused exclusively on architectural contracts and review gates rather than thousands of lines of compiler error logs or raw AST dumps.
4. **Zero-Pollution Boundary**: Full repository isolation—Antigravity CLI configurations exist strictly in `~/personal/antigravity-config`, leaving the primary project repository untouched.

For technical details on the underlying runtime engine, refer to the [Architecture Guide](architecture-guide.md).

---

## 2. Kiro CLI Pro+ Token Depletion Analysis

Understanding the mechanics of token depletion in Kiro CLI Pro+ is essential for identifying which tasks must be delegated.

### 2.1 Thinking Effort & Context Multiplication
In Kiro CLI Pro+, Claude Sonnet 5.5 is configured with deep reasoning:
- Configuration: `chat.enableThinking = true` and `chat.modelDefaults.claude-sonnet-5.5.output_config.effort = "high"`.
- Token Footprint: For every turn, Claude generates between **2,000 and 8,000 uncompressed internal thinking tokens** before emitting the first user-visible character.
- The Multiplication Effect: These thinking tokens are essential for solving ambiguous architectural problems, but when applied to routine boilerplate (e.g. implementing 10 standard getters/setters or repetitive mock fixtures), they burn expensive quota on deterministic logic.

### 2.2 The Multi-Turn Orchestration Tax (Tier 0–3 Pipelines)
Kiro CLI enforces a tiered multi-agent orchestration workflow. For a standard Tier 2 code change, the execution flow incurs substantial token overhead:

```text
[User Prompt]
     │
     ▼
[sre-orchestrator / devops-orchestrator (Claude Sonnet 5.5 - High Effort)]
  - Evaluates request, formulates plan, dispatches specialist
  - Turn consumption: ~6,000 tokens (prompt + thinking + output)
     │
     ▼
[Specialist Subagent (e.g. devops-python)]
  - Boots with full specialist prompt + complete tool definitions
  - Turn 1: Invokes run_command (pytest) -> 8,000 tokens
  - Turn 2: Inspects failures, edits files -> 9,000 tokens
  - Turn 3: Re-runs tests, verifies pass -> 8,000 tokens
  - Turn 4: Formulates handoff report -> 6,000 tokens
     │
     ▼
[devops-reviewer (Claude Sonnet 5.5 - High Effort)]
  - Re-reads diffs, verifies style & security guidelines -> 8,000 tokens
     │
     ▼
[Orchestrator Synthesis]
  - Summarizes response and verification evidence to user -> 5,000 tokens
```

**Total Pipeline Cost**: A routine task requiring 6 to 8 turns consumes between **50,000 and 100,000 Claude tokens**. If the task involves iterative test debugging or linting, consumption easily exceeds 150,000 tokens for a single feature branch.

### 2.3 High-Cost Anti-Patterns in Kiro Pro+

1. **The Lint-Fix Loop**: Running `ruff`, `eslint`, or `mypy` inside Kiro CLI. If 12 syntax or type violations exist, fixing them iteratively consumes 4,000 to 7,000 thinking tokens per turn across 5 to 10 turns—burning over 50,000 tokens just to adjust whitespace, import sorting, or type annotations.
2. **The Monolithic Repository Sweep**: Executing recursive grep commands or symbol lookups that read 30 files into Kiro's conversation context. This permanently inflates the prompt token count for every subsequent turn in the session.
3. **Mass Documentation & Boilerplate Generation**: Generating exhaustive OpenAPI YAML schemas, protobuf stubs, or comprehensive markdown API manuals. Claude's output generation is billed at premium pricing, consuming output token ceilings.

### 2.4 Economic & Latency Cost Comparison

| Dimension | Kiro CLI Pro+ (Lead Architect) | Antigravity CLI (Offload Workhorse) |
| :--- | :--- | :--- |
| **Primary Model** | Claude Sonnet 5.5 / Claude Opus | Gemini 3.8 Flash / Gemini 4 Argon |
| **Thinking Overhead** | 2,000 – 8,000 internal thinking tokens/turn | Minimal or configurable (`--effort low|medium`) |
| **Token Cost Profile** | Premium Pro+ subscription quota | Ultra-low cost / massive free tier quota |
| **Context Window** | 200,000 tokens | Up to 1,000,000+ tokens (Flash) |
| **Execution Latency** | High deliberation latency (10s – 35s/turn) | Sub-second to rapid streaming (2s – 6s/turn) |
| **Execution Sandbox** | Application-level tool permissions | OS-level kernel namespaces (`--sandbox`) |
| **Ideal Role** | Architecture, Contracts, ADRs, Security Sign-off | Scaffolding, Unit Tests, AST Sweeps, Lint Loops |

---

## 3. Antigravity CLI Offloading Profile

Antigravity CLI provides an optimal environment for absorbing offloaded workloads safely and efficiently.

### 3.1 Model Tiers & Cost Efficiencies
- **Gemini 3.8 Flash (`gemini-3.8-flash-high`)**: Ultra-fast latency with a massive context window. Ideal for broad codebase searches, repository indexing, large boilerplate generation, and verbose markdown documentation.
- **Gemini 4 Argon (`gemini-4-argon-medium`)**: Deep code understanding and multi-step reasoning at a fraction of Claude Pro+ pricing. Ideal for writing unit test suites, diagnosing compiler errors, refactoring modules, and performing static code audits.

### 3.2 Autonomous Sandboxed Execution (`--sandbox` & `--mode auto`)
When offloading tasks, Antigravity CLI runs autonomously without requiring manual user interaction for every file write or command:
- `--mode auto`: Auto-approves file modifications within the workspace and executes shell commands within the terminal sandbox.
- `--sandbox`: Utilizes Linux kernel namespaces and cgroups (or macOS Seatbelt) to restrict filesystem mutations strictly to authorized workspace paths, blocking unauthorized network access and host filesystem tampering.

### 3.3 Structured Non-Interactive Output (`-p`, `--output-format json`, `--json-schema`)
Tasks can be invoked programmatically via headless print mode (`-p`):
- Non-interactive single-turn execution enables Kiro CLI or developer scripts to trigger tasks in the background.
- Schema enforcement via `--json-schema` guarantees that Antigravity emits valid, machine-parseable JSON conforming to RFC 7159, allowing direct programmatic ingestion by upstream tools.

### 3.4 Customization & Progressive Disclosure Architecture
Antigravity CLI loads only skill frontmatter (`name` and `description`) at startup (<100 tokens per skill), loading detailed skill instructions into context only when activated. Reference guides reside in `references/` subdirectories, ensuring minimal baseline prompt overhead.

---

## 4. Comprehensive Domain Delegation Matrices

To ensure consistent operational decision-making, engineering tasks across four core domains are categorized by primary responsibility, offloading target, recommended model and mode, and token impact.

### 4.1 Coding Tasks Delegation Matrix

| Subtask Category | Primary Lead (Kiro CLI Pro+) | Offload Workhorse (Antigravity CLI) | Model & Mode | Rationale & Token Impact |
| :--- | :--- | :--- | :--- | :--- |
| **System Architecture & Domain Models** | **Lead**: Defines domain boundaries, class hierarchies, state machines, and API contracts. | **Support**: Validates syntax, generates JSON/Protobuf schemas from the spec. | Kiro: `claude-sonnet-5.5` (High)<br>AGY: `gemini-4-argon-medium` | Preserves high-effort Claude reasoning for architectural invariants; prevents high token burn on mechanical schemas. |
| **Module & Project Scaffolding** | **Direct**: Outlines folder layout and library versions in work order. | **Lead**: Scaffolds full directory trees, `package.json`, `pyproject.toml`, Dockerfiles, CI workflows, and build configs. | AGY: `gemini-3.8-flash-high`<br>`--mode auto` | Boilerplate generation produces high token volumes. Gemini Flash generates entire multi-file structures in seconds at near-zero token cost. |
| **Repetitive Boilerplate & DTOs** | **Review**: Spot-checks generated code against interfaces during final review. | **Lead**: Generates CRUD handlers, serializers/deserializers, database models, DTOs, and getter/setter boilerplate. | AGY: `gemini-3.8-flash-high`<br>`--mode accept-edits` | Highly formulaic code. Offloading saves 20,000–50,000 Claude tokens per module. |
| **Unit Test Suite Scaffolding** | **Define Invariants**: Specifies critical boundary conditions and security test cases. | **Lead**: Generates parameterized test tables, mock fixtures, edge-case assertions (pytest, Vitest, Jest), and mocks. | AGY: `gemini-4-argon-medium`<br>`--sandbox --mode auto` | Test authoring requires multi-file expansion and iterative execution. Sandboxed TDD in Antigravity prevents polluting Kiro's context. |
| **Algorithmic Core Logic** | **Lead**: Implements core mathematical algorithms, concurrency primitives, cryptographic pipelines. | **Support**: Generates property-based testing suites (Hypothesis, fast-check) to stress-test the core. | Kiro: `claude-sonnet-5.5`<br>AGY: `gemini-4-argon-high` | High-complexity logic demands Claude's superior reasoning; offloading property test generation provides rigorous verification. |
| **Mechanical Refactoring** | **Scope**: Specifies refactoring rule (e.g. migrate from AWS SDK v2 to v3, rename package symbol). | **Lead**: Executes codebase-wide symbol replacement, import updates, deprecated call replacements, and formatting. | AGY: `gemini-3.8-flash-high`<br>`--mode accept-edits` | Multi-file mechanical modifications waste expensive reasoning; Gemini Flash excels at broad pattern replacement across dozens of files. |

### 4.2 Research Tasks Delegation Matrix

| Subtask Category | Primary Lead (Kiro CLI Pro+) | Offload Workhorse (Antigravity CLI) | Model & Mode | Rationale & Token Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Codebase Mapping & AST Sweeps** | **Targeted Queries**: Requests structural overview or call chain analysis from Antigravity report. | **Lead**: Performs recursive grep sweeps, symbol extraction, AST indexing, and dependency graph mapping. | AGY: `gemini-3.8-flash-high`<br>`-p` or interactive | Indexing large codebases loads megabytes of text into context. Antigravity absorbs this context without burning Claude quota. |
| **Web Searching & Documentation** | **Decision**: Chooses between library approaches based on synthesized summaries. | **Lead**: Executes web searches, crawls GitHub issues, reviews release notes, extracts API changes from official docs. | AGY: `gemini-3.8-flash-high`<br>`search_web` enabled | Web search returns raw HTML and verbose pages that contaminate context. Antigravity distills findings into a concise markdown brief. |
| **Exploratory Spikes & POCs** | **Evaluate**: Reviews POC benchmark results against performance criteria. | **Lead**: Writes throwaway prototype scripts, tests third-party SDK quirks, runs experimental benchmarks in kernel sandbox. | AGY: `gemini-4-argon-medium`<br>`--sandbox --mode auto` | Trial-and-error experiments take many turns and test runs. Antigravity's OS-level sandbox ensures safe, isolated exploration. |
| **Dependency & Library Evaluation** | **Strategic Selection**: Signs off on new dependencies based on security/licensing. | **Lead**: Compares 3-4 competing libraries across maintenance velocity, CVE history, bundle size, and license compliance. | AGY: `gemini-3.8-flash-high`<br>`-p --output-format json` | Mechanical comparison tables and release history aggregation are efficiently executed by Gemini Flash. |

### 4.3 Documentation Tasks Delegation Matrix

| Subtask Category | Primary Lead (Kiro CLI Pro+) | Offload Workhorse (Antigravity CLI) | Model & Mode | Rationale & Token Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Architecture Decision Records (ADRs)** | **Lead**: Formulates the core architectural decision, context, rationale, and consequences. | **Support**: Scaffolds standard ADR template, numbers document, links related records, updates ADR index. | Kiro: `claude-sonnet-5.5`<br>AGY: `gemini-3.8-flash-high` | High-impact technical governance stays with Claude; metadata tracking and indexing is delegated. |
| **API & Reference Documentation** | **Approval**: Reviews API contracts and security annotations. | **Lead**: Extracts types and docstrings to write OpenAPI/Swagger YAML specs, Markdown endpoints, and request/response examples. | AGY: `gemini-3.8-flash-high`<br>`--mode accept-edits` | API documentation produces very large text outputs, depleting output token quotas if run on Claude Pro+. |
| **User Guides & Quickstarts** | **Review**: Verifies high-level narrative and conceptual clarity. | **Lead**: Drafts step-by-step setup guides, prerequisites, CLI option reference manuals, troubleshooting FAQs. | AGY: `gemini-3.8-flash-high` | Verbose narrative writing is ideal for high-throughput Gemini models. |
| **Changelogs & Release Notes** | **Release Sign-Off**: Approves final customer-facing release notes. | **Lead**: Analyzes `git log`, groups conventional commits (feat, fix, refactor), links issues, drafts `CHANGELOG.md`. | AGY: `gemini-3.8-flash-high`<br>`-p --mode auto` | Parsing commit logs across a release is purely deterministic summarization. |
| **Doc Drift & Link Consistency** | **Remediate**: Resolves architectural discrepancies flagged by auditor. | **Lead**: Sweeps docs for broken relative links, stale headings, out-of-date command examples, and missing table entries. | AGY: `gemini-3.8-flash-high`<br>`--sandbox` | Iterative markdown validation and link verification are mechanical auditing tasks. |

### 4.4 Auditing & Verification Tasks Delegation Matrix

| Subtask Category | Primary Lead (Kiro CLI Pro+) | Offload Workhorse (Antigravity CLI) | Model & Mode | Rationale & Token Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Static Analysis & Lint-Fix Loops** | **Policy Gate**: Sets linting configuration (`ruff.toml`, `.eslintrc`). | **Lead**: Runs linters, analyzes output traces, fixes syntax and type violations, and iterates until 0 errors remain. | AGY: `gemini-4-argon-medium`<br>`--sandbox --mode auto` | Multi-round "fix one line, run linter again" consumes 5–10 turns. Running this in Antigravity saves tens of thousands of Claude tokens. |
| **Dependency & CVE Security Sweeps** | **Risk Evaluation**: Evaluates high-severity vulnerabilities for operational risk. | **Lead**: Executes `pip-audit`, `npm audit`, `cargo audit`, maps CVE IDs to upstream advisories, drafts upgrade patches. | AGY: `gemini-3.8-flash-high`<br>`--sandbox` | Vulnerability scanning produces large command output dumps that belong in the workhorse sandbox. |
| **Test Coverage Gap Analysis** | **Targeting**: Directs coverage targets for critical business modules. | **Lead**: Executes coverage runners (`pytest --cov`, `c8`), identifies untested branches, and drafts targeted unit tests. | AGY: `gemini-4-argon-medium`<br>`--sandbox --mode auto` | Iterative gap closure requires analyzing line-by-line coverage reports and generating targeted assertions. |
| **Cross-Model Independent Code Review** | **Consolidate & Sign-off**: Reconciles findings between Claude and Gemini/Opus. | **Lead (Independent)**: Acts as an un-biased second-opinion reviewer (`agy -p --json-schema`) checking Claude's diffs for logic bugs. | AGY: `gemini-4-argon-high` or `claude-opus-5-5-high`<br>`--json-schema` | Multi-model review eliminates single-model blind spots. Headless schema output provides structured critique directly to Kiro. |

---

### 4.5 Negative Routing Boundaries (Tasks NOT to Offload)

To maintain architectural integrity and operational safety, certain tasks **must not be offloaded** to Antigravity CLI and must be retained exclusively by Kiro CLI Pro+:

1. **Strategic Architectural Governance**: Defining core domain boundaries, database partitioning strategies, and fundamental system invariants must remain with Kiro CLI Pro+ (`claude-sonnet-5.5` or `claude-opus-5-5` with high-effort thinking).
2. **Critical Security Sign-offs & Credential Management**: Authorizing IAM policy definitions, encryption key management, and secrets rotation must never be delegated to autonomous execution.
3. **Mutating Production Infrastructure**: Executing `terraform apply`, `kubectl apply`, `aws ec2 terminate-instances`, or destructive production operations must not be offloaded.
4. **Final Git Commits & PR Merges**: Final git branch commits, tag releases, and pull request merges remain the exclusive responsibility of Kiro CLI Pro+ following Tier 2/Tier 3 gate verification (`scripts/tier-check.sh`).

---

## 5. Operational Routing Mechanisms & Technical Workflows

Three operational routing mechanisms govern communication between Kiro CLI Pro+ and Antigravity CLI.

### 5.1 Protocol A: Standardized File-Based Handoff Protocol (Decoupled / Asynchronous)

The primary asynchronous interface between agents. No active network connection or inter-process IPC is required; coordination occurs via structured Markdown files in the filesystem.

#### The 5-Component Markdown Specification (`handoff.md`)
Every offloaded task completed by Antigravity CLI must produce a handoff report structured into exactly five mandatory components:

1. **Observation**: What was directly observed in the workspace. Verbatim file paths, line numbers, compiler error messages, tool commands, and test output traces. Direct quotations only—no speculative paraphrasing.
2. **Logic Chain**: Step-by-step reasoning connecting observations to conclusions. Explains why specific changes were implemented, linking each edit to a specific observation.
3. **Caveats**: What was not investigated, assumptions made, unhandled edge cases, or environmental prerequisites. If none, explicitly state "No caveats."
4. **Conclusion**: Final assessment of the task. Must state the status (`DONE`, `DONE_WITH_CONCERNS`, or `BLOCKED`), enumerate all created or modified files, and summarize the outcome.
5. **Verification Method**: Concrete, independent commands that Kiro CLI or a human operator can execute to verify correctness (e.g. `pytest tests/unit/test_auth.py`, `git diff --stat`), inspection targets, and invalidation criteria.

#### Work Order Lifecycle
```text
1. Creation:    Kiro CLI writes work order to tasks/work-orders/WO-20261110-001.md
2. Execution:   Operator / script launches Antigravity CLI targeting the work order
3. Completion:  Antigravity executes work, runs tests, and writes WO-20261110-001-handoff.md
4. Review:      Kiro CLI reads handoff report, executes Verification Method, and signs off
```

#### Concrete Work Order Markdown Template
```markdown
# Work Order: WO-20261110-001
**Task**: Scaffold unit tests for UserAuthenticationService
**Target Files**: `tests/unit/test_auth_service.py`
**Source Reference**: `src/services/auth.py`
**Requirements**:
- Cover successful login with bcrypt password match.
- Cover invalid password (assert 401 Unauthorized exception).
- Cover account lockout after 5 consecutive failed attempts.
- Mock Redis rate-limiter and PostgreSQL user repository.
**Constraints**:
- Use pytest and pytest-mock.
- Maintain 100% branch coverage on auth.py.
- Output handoff report to `tasks/work-orders/WO-20261110-001-handoff.md`.
```

#### Sample 5-Component Handoff Report (`WO-20261110-001-handoff.md`)
```markdown
# Handoff Report: WO-20261110-001

## 1. Observation
- Target source file: `src/services/auth.py` (142 lines).
- Executed `pytest tests/unit/test_auth_service.py` before changes: `file not found`.
- Verified password hashing uses `bcrypt.checkpw` at `src/services/auth.py:45`.
- Verified lockout logic tracks `redis.incr(f"failed_attempts:{user_id}")` at `src/services/auth.py:82`.

## 2. Logic Chain
- Auth service defines 3 branches in `authenticate()`: valid credentials, invalid password, locked account.
- Implemented `test_successful_authentication` providing mock user with matching bcrypt hash; confirmed returns JWT token.
- Implemented `test_invalid_password_raises_unauthorized` injecting mismatched hash; asserted `AuthenticationError(401)`.
- Implemented `test_account_lockout_after_five_failures` mocking Redis counter returning 5; asserted `AccountLockedError(423)`.
- Ran `pytest tests/unit/test_auth_service.py`: 3 passed in 0.24s.

## 3. Caveats
- Redis mocks use standard `unittest.mock.AsyncMock`; real Redis cluster failover behavior was not simulated.
- Token expiration edge cases (>24 hours) were deferred to integration test suite.

## 4. Conclusion
- Status: DONE.
- Created: `tests/unit/test_auth_service.py` (88 lines, 3 test cases).
- Modified: None. All requirements fulfilled with 100% branch coverage.

## 5. Verification Method
- Execute: `pytest tests/unit/test_auth_service.py -v --cov=src.services.auth`
- Verify: 3 passed, 100% branch coverage on `src/services/auth.py`.
- Invalidation Condition: If `bcrypt` algorithm changes or Redis key format is modified.
```

---

### 5.2 Protocol B: Headless CLI Programmatic Execution (`agy -p`)

Enables Kiro CLI, developer scripts, pre-commit hooks, or CI/CD pipelines to programmatically invoke Antigravity CLI non-interactively and receive structured JSON.

#### Headless Execution Command
```bash
agy -p "Review the git diff against main and return structured audit findings" \
  --model "gemini-4-argon-medium" \
  --effort medium \
  --output-format json \
  --json-schema "$HOME/personal/antigravity-config/schemas/handoff-result.schema.json" \
  --sandbox \
  --print-timeout 120s
```

#### Structured JSON Output Schema (`schemas/handoff-result.schema.json`)
```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "AntigravityHandoffResult",
  "type": "object",
  "required": ["taskId", "status", "observation", "logicChain", "caveats", "conclusion", "verificationMethod"],
  "properties": {
    "taskId": { "type": "string" },
    "status": {
      "type": "string",
      "enum": ["DONE", "DONE_WITH_CONCERNS", "BLOCKED"]
    },
    "observation": { "type": "string" },
    "logicChain": {
      "type": ["string", "array"],
      "items": { "type": "string" }
    },
    "caveats": {
      "type": ["string", "array"],
      "items": { "type": "string" }
    },
    "conclusion": { "type": "string" },
    "verificationMethod": { "type": "string" },
    "modifiedFiles": {
      "type": "array",
      "items": { "type": "string" }
    }
  }
}
```

#### Programmatic Bash Wrapper Script (`bin/agy-offload` or custom script)
```bash
#!/usr/bin/env bash
set -euo pipefail

PROMPT="${1:?Error: Prompt is required}"
MODEL="${2:-gemini-3.8-flash-high}"
SCHEMA="${3:-$HOME/personal/antigravity-config/schemas/handoff-result.schema.json}"
TIMEOUT="${4:-180s}"

echo "[INFO] Offloading task to Antigravity CLI ($MODEL, timeout: $TIMEOUT)..." >&2

RAW_OUTPUT=$(agy -p "$PROMPT" \
  --model "$MODEL" \
  --output-format json \
  --json-schema "$SCHEMA" \
  --sandbox \
  --print-timeout "$TIMEOUT" \
  --dangerously-skip-permissions)

# Validate JSON structure using jq
if echo "$RAW_OUTPUT" | jq -e . >/dev/null 2>&1; then
  # Extract status and modifiedFiles from agy structured_output envelope (with fallback)
  STATUS=$(echo "$RAW_OUTPUT" | jq -r '(.structured_output.status // .status)')
  MODIFIED=$(echo "$RAW_OUTPUT" | jq -r '((.structured_output.modifiedFiles // .modifiedFiles) // []) | join(", ")')
  echo "[SUCCESS] Task completed with status: $STATUS (Modified: $MODIFIED)" >&2
  echo "$RAW_OUTPUT"
else
  echo "[ERROR] Antigravity CLI failed to return valid schema JSON" >&2
  echo "$RAW_OUTPUT" >&2
  exit 1
fi
```

---

### 5.3 Protocol C: Dual-Harness Side-by-Side Interactive Workflows

Designed for high-velocity interactive development using tmux or terminal split-panes.

#### Split-Terminal Layout
```text
+--------------------------------------+--------------------------------------+
| Left Pane: Kiro CLI Pro+             | Right Pane: Antigravity CLI Workhorse|
| (Lead Architect)                     | (Fast Autonomous Execution)          |
|                                      |                                      |
| $ kiro-cli                           | $ cd ~/personal/antigravity-config   |
| > Agent: sre-orchestrator            | $ agy --agent offload-worker         |
| > Model: Claude Sonnet 5.5           | > Model: Gemini 3.8 Flash / Argon    |
| > Focus: System design, ADRs, PRs    | > Focus: Scaffolding, tests, linting |
+--------------------------------------+--------------------------------------+
```

#### The 4-Step Operator Playbook

1. **Step 1: Plan in Kiro CLI**:
   Prompt Kiro to design the feature architecture, specify interfaces, and break down required files:
   ```text
   "Design the payment idempotency handler. Specify the Redis schema, the idempotency middleware interface, and the error models. Do not implement the boilerplate yet."
   ```
2. **Step 2: Copy Work Order to Antigravity CLI**:
   Copy the mechanical implementation details to the Antigravity CLI pane:
   ```text
   "Implement the idempotency middleware in src/middleware/idempotency.py matching the interface specification. Scaffold comprehensive unit tests in tests/unit/test_idempotency.py. Run pytest to ensure all pass."
   ```
3. **Step 3: Fast Execution in Antigravity CLI**:
   Antigravity CLI writes the middleware, generates test fixtures, runs `pytest`, fixes mock errors inside its sandbox, and signals completion.
4. **Step 4: Verify & Sign-Off in Kiro CLI**:
   Inform Kiro CLI in the left pane:
   ```text
   "Antigravity has created src/middleware/idempotency.py and tests/unit/test_idempotency.py with 6 passing tests. Run scripts/tier-check.sh, review diffs with devops-reviewer, and commit."
   ```

#### High-Throughput Prompt Templates

- **Boilerplate Scaffolding**:
  ```text
  "Scaffold CRUD REST endpoints for [Entity] following clean architecture. Create schema DTOs, controller handlers, service stubs, and repository interfaces in [Directory]. Do not add business logic yet."
  ```
- **Unit Test Expansion**:
  ```text
  "Generate parameterized pytest suite for [FilePath] targeting 100% branch coverage. Mock all external HTTP and database dependencies. Execute pytest in sandbox until exit code is 0."
  ```
- **Lint-Fix Loop**:
  ```text
  "Execute ruff check and mypy on [Directory]. Fix all syntax, import, and typing violations iteratively in the sandbox until exit code is 0. Do not alter functional logic."
  ```
- **Codebase Indexing Sweep**:
  ```text
  "Search the codebase for all references to [SymbolOrFunction]. Produce a Markdown table showing file path, line number, caller function, and usage context."
  ```

---

## 6. Safety Boundaries, Governance & Guardrails

### 6.1 Zero-Pollution Invariant
Under no circumstances shall Antigravity configuration files (`.agents/`, `AGENTS.md`, `GEMINI.md`, `hooks.json`, `mcp_config.json`) be placed inside the primary CLI configuration repository (`$PRIMARY_CLI_CONFIG` / `$KIRO_CONFIG_ROOT`). The configuration directory `~/personal/antigravity-config` is strictly isolated.

### 6.2 Read-Only Infrastructure Policy
Antigravity CLI must never execute mutating cloud or cluster commands. Mutating commands (`terraform apply`, `kubectl apply`, `helm upgrade`, `aws ec2 terminate-instances`) are unconditionally denied in `settings.json` permissions and blocked by `hooks/hooks.json`.

### 6.3 Context Budgets & Rule Guardrails
- **Per-File Cap**: All Markdown rule files (`rules/*.md`, `AGENTS.md`, `GEMINI.md`) must strictly remain below **24,000 bytes** (24 KB).
- **Shared Budget**: Aggregate active rules must remain within the **20,000 token** rules budget (`defaultRulesBudget`) to prevent automatic demotion to filesystem pointers.

### 6.4 Verification & Quality Gate Reconciliation
Even when Antigravity CLI outputs `status: "DONE"` with all tests passing, Kiro CLI Pro+ never commits code blindly. Kiro CLI must independently execute project verification commands (`scripts/tier-check.sh`, `pytest`, `ruff`) and perform a subagent review via `devops-reviewer` before committing changes to Git.

---

## 7. Quick Reference & Decision Tree

### 7.1 Task Routing Decision Tree

```text
                             [Incoming Engineering Task]
                                          │
                   Is the task ambiguous, architectural, or security-critical?
                                   ├── YES ──► Route to KIRO CLI PRO+
                                   │           (Claude Sonnet 5.5 / Opus, High Effort)
                                   └── NO
                                          │
                         Is it a mutating infrastructure deployment?
                                   ├── YES ──► Route to KIRO CLI PRO+
                                   │           (sre-orchestrator + human sign-off)
                                   └── NO
                                          │
                         Does it require multi-file code generation,
                         unit test expansion, or linter-fix iterations?
                                   ├── YES ──► DELEGATE TO ANTIGRAVITY CLI
                                   │           (Gemini 4 Argon / Gemini 3.8 Flash)
                                   └── NO
                                          │
                         Is it broad AST search, web research, or documentation?
                                   └── YES ──► DELEGATE TO ANTIGRAVITY CLI
                                               (Gemini 3.8 Flash, Massive Context)
```

### 7.2 Cheat Sheet: Model & Flag Selection

| Task Type | Recommended CLI Invocation Pattern | Model Identifier | Flag Configuration |
| :--- | :--- | :--- | :--- |
| **Rapid Code Scaffolding** | `agy -p "<prompt>"` | `gemini-3.8-flash-high` | `--mode accept-edits --output-format json` |
| **Unit Test Suite Authoring** | `agy "<prompt>"` (Interactive) | `gemini-4-argon-medium` | `--mode auto --sandbox --effort medium` |
| **Linter-Fix Iteration Loop** | `agy -p "<prompt>"` | `gemini-4-argon-medium` | `--mode auto --sandbox --effort low` |
| **Codebase Grep / AST Sweep** | `agy -p "<prompt>"` | `gemini-3.8-flash-high` | `--output-format text` |
| **Web Research & Doc Mining** | `agy "<prompt>"` | `gemini-3.8-flash-high` | `--effort low` |
| **Cross-Model Code Review** | `agy -p "<prompt>"` | `gemini-4-argon-high` | `--json-schema <schema> --effort high` |
| **API & Reference Doc Drafting**| `agy -p "<prompt>"` | `gemini-3.8-flash-high` | `--mode accept-edits` |
