# Dual-Agent Operational Playbook

Practical execution patterns, token economics, and operational recipes pairing **Kiro CLI Pro+** (Claude Sonnet 5.5 / Opus) with **Antigravity CLI** (Gemini 3.8 Flash / Gemini 4 Argon).

---

## 1. Executive Summary & Token Economics

Operating autonomous coding agents on large enterprise codebases presents a fundamental trade-off: **deliberation depth vs. token burn**.

High-reasoning frontier models (e.g. Claude 3.5 Sonnet, Claude Opus) excel at high-ambiguity planning, architectural invariants, security boundary enforcement, and cross-system design. However, utilizing high-reasoning tokens for repetitive boilerplate, parameterized test generation, recursive symbol grep searches, or multi-turn linter fixes burns expensive token quotas at high latency.

### The 60–80% Token Conservation Formula

By partitioning engineering tasks into **strategic architecture** and **mechanical execution**, engineering teams reduce primary agent token consumption by **60% to 80%**:

| Task Category | Traditional Single-Agent (Lead Only) | Dual-Agent Strategy (Lead + Workhorse) | Token & Cost Reduction |
|---------------|--------------------------------------|-----------------------------------------|------------------------|
| **100-Test Pytest Suite** | ~85,000 Claude tokens ($1.28) | ~1,200 Claude tokens + ~95,000 Gemini Flash tokens ($0.038) | **~97% cost savings** |
| **Repo-wide Linter / Ruff Fix Loop** | ~60,000 Claude tokens (5 turns) | ~800 Claude tokens + ~65,000 Gemini Flash tokens ($0.026) | **~96% cost savings** |
| **AST Symbol & Export Map** | ~45,000 Claude tokens | ~600 Claude tokens + ~50,000 Gemini Argon tokens ($0.050) | **~92% cost savings** |
| **Feature Implementation (Full Cycle)** | ~180,000 Claude tokens ($2.70) | ~35,000 Claude tokens + ~140,000 Gemini tokens ($0.58) | **~78% cost savings** |

```
                       TRADITIONAL SINGLE-AGENT
┌────────────────────────────────────────────────────────────────────────┐
│ Claude Sonnet / Opus: Architecture + Code + Tests + Linting + AST     │
│ [============================================================] 100% cost
└────────────────────────────────────────────────────────────────────────┘

                         DUAL-AGENT HARNESS
┌──────────────────────────────────────┐  ┌──────────────────────────────┐
│ Kiro CLI Pro+ (Claude Sonnet/Opus)   │  │ Antigravity CLI (Gemini)     │
│ Architecture + Invariants + Review   │  │ Boilerplate + Tests + Lint   │
│ [==============] 20-30% cost         │  │ [==============] 2-5% cost    │
└──────────────────────────────────────┘  └──────────────────────────────┘
                         TOTAL SAVINGS: 65% - 80%
```

---

## 2. Division of Labor & Domain Matrix

| Operational Dimension | Kiro CLI Pro+ (Lead Architect) | Antigravity CLI (Workhorse Engine) |
|-----------------------|--------------------------------|-------------------------------------|
| **Engine / Model** | Claude Sonnet 5.5 / Opus (`enableThinking: true`) | Gemini 3.8 Flash (speed) / Gemini 4 Argon (depth) |
| **Primary Focus** | Strategy, invariants, ADRs, PR approvals | Implementation, test authoring, AST sweeps, lint loops |
| **Command Execution** | Selective, supervised | Autonomous sandboxed bash (`--sandbox`) |
| **Offload Domain** | Strategic Orchestration | `coding`, `research`, `documentation`, `audit` |
| **Allowed Mutations** | Git commits, branch creation | Local working tree edits (zero-pollution) |

---

## 3. The Three Coordination Protocols

### 3.1 Protocol A: Standardized File Handoff (Asynchronous Work Orders)

Protocol A is designed for substantial, multi-turn implementation tasks where the lead agent issues a self-contained work order, frees its context window, and verifies results upon completion.

```
┌─────────────────┐       1. Generate Work Order       ┌─────────────────┐
│  Kiro CLI Pro+  │ ─────────────────────────────────> │ tasks/          │
│ (Lead Architect)│                                    │   work-orders/  │
└─────────────────┘                                    └─────────────────┘
         ▲                                                      │
         │                                                      │ 2. Ingest & Execute
         │                                                      ▼
         │       4. Verify Handoff (Exit 0)            ┌─────────────────┐
         └──────────────────────────────────────────── │ Antigravity CLI │
                                                       │ (Flash / Argon) │
                                                       └─────────────────┘
                                                                │
                                                                │ 3. Emit 5-Component
                                                                ▼    Handoff Report
                                                       ┌─────────────────┐
                                                       │ tasks/          │
                                                       │   handoffs/     │
                                                       └─────────────────┘
```

#### Step 1: Lead Agent Emits Work Order
Using `bin/work-order-gen.py`, Kiro generates a schema-validated work order:

```bash
bin/work-order-gen.py \
  --task-id "WO-2026-AUTH-001" \
  --domain coding \
  --tier flash \
  --instructions "Implement JWT token revocation list in src/auth/revocation.py with SQLite backend and pytest suite" \
  --verify-cmd "pytest tests/test_revocation.py -v" \
  --format markdown \
  --output "tasks/work-orders/WO-2026-AUTH-001.md"
```

#### Step 2: Antigravity CLI Ingests and Executes
Run the workhorse agent against the staged work order:

```bash
bin/agy-offload \
  --domain coding \
  --tier flash \
  --task-id "WO-2026-AUTH-001" \
  --prompt "$(cat tasks/work-orders/WO-2026-AUTH-001.md)" \
  --verify-cmd "pytest tests/test_revocation.py -v"
```

#### Step 3: Validate the 5-Component Handoff
Before incorporating changes, verify that the handoff adheres to the mandatory 5-component contract and contains zero leaked secrets:

```bash
bin/validate-handoff.py tasks/handoffs/WO-2026-AUTH-001-handoff.md --verbose
```

---

### 3.2 Protocol B: Headless Programmatic JSON CLI (`agy -p`)

Protocol B provides synchronous, machine-to-machine execution for pre-commit hooks, CI/CD automation, and fast sub-agent tool calls.

#### Headless Invocations with Schema Validation

```bash
agy -p "Analyze src/database/models.py and report missing foreign key indexes" \
  --model "gemini-4-argon-medium" \
  --effort medium \
  --output-format json \
  --json-schema "schemas/handoff-result.schema.json" \
  --sandbox \
  --print-timeout 120s
```

#### Python Automation Script Recipe

```python
import subprocess
import json
from pathlib import Path

def offload_to_antigravity(prompt: str, schema_path: Path) -> dict:
    cmd = [
        "agy", "-p", prompt,
        "--model", "gemini-3.8-flash-high",
        "--output-format", "json",
        "--json-schema", str(schema_path),
        "--sandbox",
        "--print-timeout", "180s"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    payload = json.loads(result.stdout)
    # Extract structured output
    return payload.get("structured_output", payload)

# Example usage
report = offload_to_antigravity(
    prompt="Audit tests/ for flaky assertions and mock leaks",
    schema_path=Path("schemas/handoff-result.schema.json")
)
print(f"Status: {report['status']}, Modified: {report.get('modifiedFiles', [])}")
```

---

### 3.3 Protocol C: Interactive Split-Terminal Dual-Harness

Protocol C is ideal for active feature development using tmux or side-by-side terminal splits.

```
┌────────────────────────────────────────┬────────────────────────────────────────┐
│ Pane 1: Kiro CLI Pro+ (Lead Architect) │ Pane 2: Antigravity CLI (Workhorse)    │
│                                        │                                        │
│ > Architectural planning & specs       │ > Mechanical scaffolding & test runs   │
│ > Issues tasks via bin/agy-offload     │ > Interactive agent turn loops         │
│ > Reviews git diffs                    │ > Subagent: offload-worker             │
└────────────────────────────────────────┴────────────────────────────────────────┘
```

#### Setting Up the Dual-Harness in tmux

```bash
# Launch a 2-pane split session
tmux new-session -s dual-agent -n harness \; \
  split-window -h \; \
  select-pane -t 0 \; \
  send-keys 'kiro' C-m \; \
  select-pane -t 1 \; \
  send-keys 'cd ~/personal/antigravity-config && agy' C-m
```

#### Workflow in Split-Terminal Mode:
1. **Left Pane (Kiro)**: Drafts specification and interface contracts in `docs/` or staging branch.
2. **Left Pane (Kiro)**: Commands Antigravity in right pane or dispatches `bin/agy-offload`.
3. **Right Pane (Antigravity)**: Generates implementation and runs tests until exit code 0.
4. **Left Pane (Kiro)**: Inspects `git diff`, validates handoff, commits to branch.

---

## 4. Real-World SRE & Engineering Offload Recipes

### Recipe 1: Parameterized Pytest Suite Generation

**Problem**: Writing 50 parameterized tests for an API serializer consumes substantial reasoning time.

**Execution**:
```bash
bin/agy-offload \
  --domain coding \
  --tier flash \
  --prompt "Create parameterized unit tests covering all edge cases (null inputs, boundary lengths, invalid types) for src/api/serializers.py in tests/unit/test_serializers.py" \
  --verify-cmd "pytest tests/unit/test_serializers.py -v"
```

**Outcome**: Antigravity scaffolds 50 test cases, executes `pytest`, resolves mock imports, and passes with exit code 0. Cost: ~$0.02.

---

### Recipe 2: Read-Only Multi-Cloud Terraform Drift Audit

**Problem**: Auditing 80 Terraform configuration files for hardcoded CIDRs or missing tag policies.

**Execution**:
```bash
bin/agy-offload \
  --domain audit \
  --tier flash \
  --prompt "Audit all .tf files in terraform/ for: 1. Unencrypted S3 buckets, 2. Open security groups (0.0.0.0/0), 3. Missing CostCenter tags. Return findings without altering .tf files." \
  --verify-cmd "terraform validate"
```

**Outcome**: Antigravity executes read-only static analysis inside the sandbox (`--sandbox`), categorizes findings by severity, and returns a 5-component report.

---

### Recipe 3: Codebase AST Symbol & Dependency Sweep

**Problem**: Mapping all consumer call sites before deprecating an internal service method.

**Execution**:
```bash
bin/agy-offload \
  --domain research \
  --tier argon \
  --prompt "Perform recursive AST search across src/ to find every call site of LegacyBillingService.charge_card(). Document caller module, line number, and argument signature." \
  --verify-cmd "python3 -m unittest discover tests"
```

**Outcome**: Gemini 4 Argon uses `codebase-research` skill to trace imports, inspect AST nodes, and deliver a comprehensive dependency graph.

---

### Recipe 4: Production Incident Postmortem & SRE Runbook Synthesis

**Problem**: Translating raw incident logs and Slack timelines into a formal SRE postmortem.

**Execution**:
```bash
bin/agy-offload \
  --domain documentation \
  --tier flash \
  --prompt "Synthesize incident log artifacts in incidents/2026-11-09-outage.log into standard SRE postmortem format in docs/postmortems/2026-11-09.md following Google SRE guidelines." \
  --verify-cmd "test -f docs/postmortems/2026-11-09.md"
```

**Outcome**: Generates root cause analysis, timeline table, action items, and prevention checklist.

---

### Recipe 5: Automated Linter & Typecheck Convergence Loop

**Problem**: Resolving 120 `ruff` and `mypy` violations across legacy Python packages.

**Execution**:
```bash
bin/agy-offload \
  --domain coding \
  --tier flash \
  --prompt "Run ruff check . --fix and resolve all remaining type annotation errors reported by mypy src/" \
  --verify-cmd "ruff check . && mypy src/"
```

**Outcome**: Fixes formatting, adds type annotations iteratively, and halts once linters exit 0.

---

## 5. Escalation Boundaries (When to Escalate Back to Kiro)

Antigravity CLI enforces clear escalation gates. If any of the following occur, execution halts immediately and status `BLOCKED` is emitted:

1. **Architecture Pivot**: Contract changes affecting cross-service REST/gRPC contracts.
2. **Mutating Infrastructure**: Requests to run mutating cloud commands (`terraform apply`, `kubectl apply`).
3. **Ambiguous Invariants**: Missing contract specifications where guessing could introduce bugs.
4. **Secret Access**: Prompts requesting access to production API keys or SSH certificates.

---

## 6. Related Documentation

- [Quickstart Guide](quickstart.md): Step-by-step 5-minute setup and configuration.
- [Architecture Guide](architecture-guide.md): In-depth 3-tier customization architecture and protocols.
- [Task Delegation Guide](task-delegation-guide.md): Formal delegation contracts and routing matrices.
- [Cheatsheet](cheatsheet.md): One-page command and flag quick reference.
