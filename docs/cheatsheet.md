# Antigravity CLI Command & Syntax Cheatsheet

Quick one-page operational reference for Antigravity CLI (`agy`), subagent selectors, slash commands, offload tooling, and the E2E test harness.

---

## 1. Antigravity CLI Core Flags (`agy`)

| Command / Flag | Purpose | Example |
|----------------|---------|---------|
| `agy` | Launch interactive terminal shell (TUI) | `agy` |
| `--sandbox` | Run inside OS namespace & cgroup sandbox | `agy --sandbox` |
| `-p, --print "<prompt>"` | Headless non-interactive execution | `agy -p "Summarize src/api.py"` |
| `--agent <name>` | Select custom subagent | `agy --agent offload-worker -p "Write tests"` |
| `--model <model>` | Specify model tier endpoint | `agy --model gemini-3.8-flash-high` |
| `--effort [low\|medium\|high]` | Set reasoning effort | `agy --effort medium -p "Refactor module"` |
| `--output-format [text\|json\|stream-json]` | Format stdout output | `agy -p "Scan" --output-format json` |
| `--json-schema <path>` | Enforce JSON output schema validation | `agy -p "Audit" --json-schema schema.json` |
| `--print-timeout <duration>` | Set headless timeout limit | `agy -p "Build" --print-timeout 180s` |
| `--dangerously-skip-permissions` | Suppress tool confirmation prompts in scripts | `agy -p "Lint" --dangerously-skip-permissions` |
| `agy agents` | List all registered subagents | `agy agents` |
| `agy models` | List available model endpoints | `agy models` |
| `agy plugin validate <dir> --strict` | Validate modular extension plugin manifest | `agy plugin validate .agents/plugins/foo --strict` |

---

## 2. Subagent Selectors & Model Tiers

| Subagent | Persona & Focus | Default Model | Allowed Tools & Policy |
|----------|-----------------|---------------|------------------------|
| `offload-worker` | Mechanical implementation, test suites, linter loops | `gemini-3.8-flash` | `read`, `write`, `shell`, `grep`, `glob` (`unrestricted`) |
| `researcher` | Read-only symbol search, AST indexing, dependency graphs | `gemini-3.8-flash` | `read`, `shell`, `grep`, `glob` (`read_only`) |
| `code-auditor` | Static analysis, CVE scans, rule budgets, test suites | `gemini-4-argon` | `read`, `shell`, `grep`, `glob` (`test_execution`) |

**Invocation Examples**:
```bash
# Coding workhorse
agy --agent offload-worker -p "Implement healthcheck endpoint in src/server.py"

# Architectural researcher
agy --agent researcher -p "Map all handlers referencing UserService.get_user()"

# Code auditor
agy --agent code-auditor -p "Verify that all rule files adhere to <=24,000 bytes"
```

---

## 3. Teamwork Swarm & Multi-Agent Syntax

Coordinate parallel multi-agent swarms and dual-agent handoffs directly within interactive sessions:

| Command / Tool | Function | Description |
|----------------|----------|-------------|
| `/teamwork "<task>"` | Launch Native Swarm | Activates the native swarm coordinator to split work across parallel workers and verifiers. |
| `swarm{action:"add", name, brief}` | Spawn Worker | Spawns a named swarm worker with a scoped file-ownership brief on the shared board. |
| `swarm{action:"status"}` | Swarm Telemetry | Lists every member, the model it runs on, and its live state (`waiting`, `working`, `stopped`, `killed`). |
| `post_message` / `read_board` | Board Coordination | Posts assignments (`@worker`) and reads verification results from the shared message board. |

---

## 4. Ponytail Commands (Lazy Senior Dev Mode)

[Ponytail](ponytail-guide.md) enforces the **smallest change that fully solves the task** (YAGNI, minimal line count, zero over-engineering).

| Command | Purpose | When to Use |
|---------|---------|-------------|
| `/ponytail` | Active lazy senior dev mode | Everyday feature implementation, bug fixes, refactoring. Levels: `lite`, `full` (default), `ultra`. |
| `/ponytail-review` | Quality code review | Reviewing git diffs or pull requests for necessity, safety, and bloat. |
| `/ponytail-audit` | Whole-repo quality audit | One-shot audit finding dead code, security holes, and structural debt. |
| `/ponytail-debt` | Technical debt ledger | Lists all deferred shortcuts and `shortcut:` comments across the repo. |
| `/ponytail-gain` | Measured savings report | Displays quantified token, cost, and LOC savings achieved. |
| `/ponytail-help` | Ponytail quick reference | Displays help reference for levels, skills, and configuration flags. |

---

## 5. Offload Automation Tooling (`bin/`)

### 5.1 `bin/agy-offload` CLI Wrapper

```bash
# Dry run: inspect parameters and resolved workspace
bin/agy-offload --dry-run

# Coding offload with automated verification
bin/agy-offload \
  --domain coding \
  --tier flash \
  --prompt "Implement slugify in src/slug.py with unit tests" \
  --verify-cmd "pytest tests/test_slug.py"

# Research offload on target directory
bin/agy-offload \
  --target-dir ~/work/my-project \
  --domain research \
  --tier argon \
  --prompt "Map all database foreign keys in src/models/"

# Security audit offload
bin/agy-offload \
  --domain audit \
  --prompt "Scan repository for unpinned dependencies and CVEs" \
  --verify-cmd "pip-audit"
```

### 5.2 Work Order & Handoff Scripts

```bash
# Generate validated JSON work order
bin/work-order-gen.py \
  --task-id WO-2026-001 \
  --domain coding \
  --tier flash \
  --instructions "Fix auth token refresh expiration bug" \
  --verify-cmd "pytest tests/test_auth.py" \
  --output tasks/work-orders/WO-2026-001.json

# Validate 5-component handoff report and assert zero secret leaks
bin/validate-handoff.py tasks/handoffs/WO-2026-001-handoff.md --verbose
```

---

## 6. End-to-End Test Runner Flags (`./tests/run_e2e_tests.sh`)

Antigravity CLI contains a 171-test E2E test harness covering features, boundaries, interactions, and security.

| Flag / Option | Usage | Description |
|---------------|-------|-------------|
| *(none)* | `./tests/run_e2e_tests.sh` | Runs full suite (171 tests across Tiers 1–5). |
| `--tier <1-5\|all>` | `./tests/run_e2e_tests.sh --tier 1` | Run specific tier (1: Features, 2: Boundaries, 3: Interactions, 4: Workloads, 5: Adversarial). |
| `--feature <1-15\|all>` | `./tests/run_e2e_tests.sh --feature 2` | Run all tests for a specific feature from the inventory. |
| `--milestone <M1-M6>` | `./tests/run_e2e_tests.sh --milestone M1` | Filter tests by implementation milestone. |
| `-v, --verbose` | `./tests/run_e2e_tests.sh -v` | Display individual test method names and execution status. |
| `--failfast` | `./tests/run_e2e_tests.sh --failfast` | Halt test execution immediately upon encountering first failure. |
| `--json` | `./tests/run_e2e_tests.sh --json` | Output machine-readable JSON summary report. |

---

## 7. Configuration Quick Reference

- **Rule Size Cap**: Max `24,000 bytes` per rule file (`AGENTS.md`, `GEMINI.md`, `.agents/rules/*.md`).
- **Context Budget**: Max `20,000 tokens` shared across always-on steering rules.
- **Skill Progressive Disclosure**: `SKILL.md` strictly `<= 15,000 bytes`; deep reference material resides under `references/`.
- **Zero-Pollution Invariant**: Antigravity configurations never contaminate `$KIRO_CONFIG_ROOT` or `$PRIMARY_CLI_CONFIG`.

---

## Related Documentation

- [Quickstart Guide](quickstart.md)
- [Architecture Guide](architecture-guide.md)
- [Task Delegation Guide](task-delegation-guide.md)
- [Dual-Agent Playbook](dual-agent-playbook.md)
