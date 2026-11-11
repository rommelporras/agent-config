# E2E Test Suite Architecture & Quality Assurance Guide (`docs/testing-guide.md`)

This guide documents the architecture, tier organization, execution mechanics, and authoring procedures for the requirements-driven, opaque-box End-to-End (E2E) test harness in Antigravity CLI.

---

## 1. Test Harness Philosophy & Architecture

The Antigravity CLI test infrastructure provides deterministic, high-speed opaque-box verification across all repository assets, configuration schemas, autonomous subagents, modular skills, and lifecycle safety hooks.

### Core Testing Principles
1. **Opaque-Box Verification**: The test suite evaluates external behavior, schemas, file boundaries, and CLI outputs without relying on artificial mocks or internal function overrides.
2. **Deterministic & Fast Execution**: Built entirely on standard Python 3.12 `unittest` and `jsonschema`, the entire 171-test suite executes in **less than 0.3 seconds**.
3. **Zero-Pollution Guarantee**: Tests operate strictly within repository boundaries and never mutate or write state into the primary CLI configuration repository (`kiro-config`).

```text
┌────────────────────────────────────────────────────────┐
│               tests/run_e2e_tests.sh                   │
│        (POSIX/Bash Entry Point with CLI Flags)         │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│              tests/e2e/test_runner.py                  │
│       (Filterable Runner: Tier, Milestone, Feature)    │
└─────────────┬────────────────────────────┬─────────────┘
              │                            │
              ▼                            ▼
┌───────────────────────────┐┌───────────────────────────┐
│     tests/e2e/common.py   ││   Test Suites (Tiers 1-5) │
│ - Draft-7 JSON Schemas    ││ - Tier 1: Features (75)   │
│ - 24KB Byte Limit Check   ││ - Tier 2: Boundaries (75) │
│ - Token Budget Estimator  ││ - Tier 3: Interactions(10)│
│ - Markdown Link Resolver  ││ - Tier 4: Workloads (4)   │
│ - Handoff Formatter       ││ - Tier 5: Adversarial (7) │
└───────────────────────────┘└───────────────────────────┘
```

---

## 2. The 5-Tier Test Hierarchy (171 Tests)

The test suite is structured into five complementary tiers:

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                           171 TOTAL TESTS                               │
├───────────────┬───────────────┬──────────────┬──────────────┬───────────┤
│    Tier 1     │    Tier 2     │    Tier 3    │    Tier 4    │  Tier 5   │
│   Coverage    │  Boundaries   │ Interactions │  Workloads   │ Adversary │
│  (75 tests)   │  (75 tests)   │  (10 tests)  │  (4 tests)   │ (7 tests) │
└───────────────┴───────────────┴──────────────┴──────────────┴───────────┘
```

### Tier 1: Baseline Feature Coverage (75 Tests)
- **Module**: `tests/e2e/test_tier1_features.py`
- **Scope**: Exactly 5 tests per feature across all 15 project features (F1 through F15).
- **Verifications**:
  - Existence and readability of all architectural guides and documentation (`docs/*.md`).
  - Strict JSON Schema validation for settings (`settings.json`), MCP server configs (`mcp_config.json`), and lifecycle hooks (`hooks.json`).
  - YAML frontmatter syntax and mandatory fields for subagents (`.agents/agents/*.md`) and skills (`skills/*/SKILL.md`).
  - Setup script executable flags and CLI help message availability (`setup.sh --help`).

### Tier 2: Boundary & Corner Cases (75 Tests)
- **Module**: `tests/e2e/test_tier2_boundaries.py`
- **Scope**: Exactly 5 edge-case and boundary tests per feature (F1 through F15).
- **Verifications**:
  - **Per-File Size Limit**: Verifies that every steering rule (`AGENTS.md`, `GEMINI.md`, `.agents/rules/*.md`) is strictly `<= 24,000 bytes` (`MAX_RULE_FILE_BYTES`).
  - **Shared Rules Token Budget**: Asserts that cumulative always-on rules consume `< 20,000 tokens` under conservative estimation.
  - **Markdown Link Resolution**: Extracts every relative markdown link `[label](target)` across all guides and skills and verifies that the target path physically exists on disk.
  - **Negative Schema Cases**: Asserts that malformed frontmatter, invalid tool names, or missing mandatory properties trigger validation failures.
  - **Idempotence**: Tests installer behavior against pre-existing files, symlinks, and flags.

### Tier 3: Cross-Feature Interactions (10 Tests)
- **Module**: `tests/e2e/test_tier3_interactions.py`
- **Scope**: Pairwise integration between distinct system components.
- **Verifications**:
  - `t3_01`: Subagent-to-skill alignment — verifies subagents possess the tools required by their companion skills.
  - `t3_02`: Hook-to-settings integration — ensures hook commands reference permitted tools and execute within configured timeout bounds.
  - `t3_03`: Setup installer symlink wiring — verifies that symlinks created by `setup.sh` correctly link workspace configs to `~/.gemini/`.
  - `t3_04`: Dual-agent protocol consistency — checks that task offload templates align with root steering rules.
  - `t3_05`: Headless CLI JSON schema conformance — verifies structured CLI output against target schemas.

### Tier 4: Real-World Offload Scenarios (4 Tests)
- **Module**: `tests/e2e/test_tier4_workloads.py`
- **Scope**: End-to-end lifecycle simulations of offloaded tasks across the 4 core domains.
- **Verifications**:
  - `test_t4_01_coding_task_offload_scenario`: Simulates a complete coding offload (ingest work order, stage edits, execute test runner, synthesize 5-component handoff).
  - `test_t4_02_research_task_offload_scenario`: Simulates a read-only codebase exploration sweep, asserting zero file mutations and structured symbol citations.
  - `test_t4_03_doc_generation_scenario`: Simulates markdown documentation synthesis, validating heading hierarchy and link resolution.
  - `test_t4_04_lint_audit_sweep_scenario`: Simulates static analysis, lint sweeps, and `bin/*` CLI verification.

### Tier 5: Adversarial Robustness & Anti-Pollution (7 Tests)
- **Module**: `tests/e2e/test_tier5_adversarial.py`
- **Scope**: Security attacks, boundary stress tests, and repository isolation enforcement.
- **Verifications**:
  - `test_t5_01`: Detects rule file overflow when content exceeds 24,000 bytes.
  - `test_t5_02`: Detects shared rules token budget overflow when aggregate rules exceed 20,000 tokens.
  - `test_t5_03`: Rejects malformed or non-camelCase hook event names in `hooks.json`.
  - `test_t5_04`: Enforces invocable subagent least-privilege tool restrictions.
  - `test_t5_05`: **Path Traversal Defense** — asserts that relative links in skills and rules cannot escape the project root.
  - `test_t5_06`: **Command Injection Defense** — verifies that destructive bash commands (`sudo`, `mkfs`, `rm -rf /`, `git push --force`) are intercepted and denied.
  - `test_t5_07`: **Zero-Pollution Assertion** — verifies that zero Antigravity files or symlinks are placed inside the primary CLI configuration directory.

---

## 3. Test Runner CLI Usage & Filtering

The test runner provides flexible CLI options for running full suites or targeted subsets:

```bash
# Run all 171 tests across all 5 tiers
./tests/run_e2e_tests.sh

# Run specific tier
./tests/run_e2e_tests.sh --tier 1    # Tier 1: Feature Coverage (75 tests)
./tests/run_e2e_tests.sh --tier 2    # Tier 2: Boundary & Corner Cases (75 tests)
./tests/run_e2e_tests.sh --tier 3    # Tier 3: Cross-Feature Interactions (10 tests)
./tests/run_e2e_tests.sh --tier 4    # Tier 4: Real-World Workloads (4 tests)
./tests/run_e2e_tests.sh --tier 5    # Tier 5: Adversarial Hardening (7 tests)

# Run by implementation milestone
./tests/run_e2e_tests.sh --milestone M1   # Milestone 1: Core Docs
./tests/run_e2e_tests.sh --milestone M2   # Milestone 2: Scaffolding, rules, installer
./tests/run_e2e_tests.sh --milestone M3   # Milestone 3: Subagents & Scoped Rules
./tests/run_e2e_tests.sh --milestone M4   # Milestone 4: Starter Skills
./tests/run_e2e_tests.sh --milestone M5   # Milestone 5: Standalone Docs & Zero-Pollution
./tests/run_e2e_tests.sh --milestone M6   # Milestone 6: Full Verification

# Run by specific feature (1 through 15)
./tests/run_e2e_tests.sh --feature 6      # Subagent definitions (Tier 1 & 2)

# Output controls
./tests/run_e2e_tests.sh -v               # Verbose test trace
./tests/run_e2e_tests.sh --json           # Machine-readable JSON summary
./tests/run_e2e_tests.sh --failfast       # Stop immediately on first test failure
```

---

## 4. How to Author & Register New Tests

When adding new features or boundaries, follow these conventions:

### Step 1: Select the Target Suite File
- Feature existence or schema check → `tests/e2e/test_tier1_features.py`
- Edge case, size boundary, or link check → `tests/e2e/test_tier2_boundaries.py`
- Pairwise interaction → `tests/e2e/test_tier3_interactions.py`
- Multi-step workflow → `tests/e2e/test_tier4_workloads.py`
- Security or attack vector → `tests/e2e/test_tier5_adversarial.py`

### Step 2: Use Shared Test Utilities (`tests/e2e/common.py`)
Import reusable schema validators and helpers:

```python
import unittest
from common import (
    PROJECT_ROOT,
    read_file_safe,
    read_json_safe,
    parse_frontmatter,
    extract_markdown_links,
    MAX_RULE_FILE_BYTES,
)
```

### Step 3: Implement the Test Case
Write descriptive test methods that explain the broken capability upon failure:

```python
class CustomFeatureTests(unittest.TestCase):
    def test_f16_01_custom_config_schema(self):
        """F16: Custom configuration file must conform to schema."""
        config_path = PROJECT_ROOT / "config" / "custom.json"
        self.assertTrue(config_path.exists(), f"Missing config: {config_path}")
        content = read_file_safe(config_path)
        # Validate schema or content invariants...
```

### Step 4: Verify Clean Execution
Run the runner to verify that the test suite passes with zero errors:

```bash
./tests/run_e2e_tests.sh
```

---

## 5. Related Guides & Documentation

- [Test Infrastructure Specification](TEST_INFRA.md) — Comprehensive technical specification of test harness internals.
- [Test Readiness Checklist](TEST_READY.md) — 15-Feature checklist and milestone verification mapping.
- [Architecture Guide](architecture-guide.md) — System architecture, customization hierarchy, and execution modes.
- [Hooks & Safety Guide](hooks-and-safety.md) — Pre/post tool execution validation and isolation.
- [Subagents Guide](subagents-guide.md) — Subagent definitions and execution policies.
