# E2E Test Infrastructure Specification: Standalone Antigravity CLI Configuration

## 1. Overview & Strategy

This document details the architecture, design, and operational harness for the opaque-box end-to-end (E2E) test suite governing the **Standalone Antigravity CLI Configuration & Task Offloading** project located at `~/personal/antigravity-config`.

The test infrastructure is constructed exclusively from user requirements (`ORIGINAL_REQUEST.md`), architectural specifications (`PROJECT.md`), and authoritative reference specifications (`agy-customizations` and `antigravity_guide`). The suite operates externally without modifying implementation code or polluting the primary Kiro configuration workspace (`kiro-config`).

---

## 2. Test Architecture & Harness Design

The test infrastructure consists of a POSIX/Bash runner script wrapping a modular Python test harness built on Python 3.12 standard library `unittest` and strict JSON Schema validators (`jsonschema`, `PyYAML`).

```text
~/personal/antigravity-config/tests/
├── run_e2e_tests.sh               # Executable POSIX/Bash entry point
└── e2e/
    ├── __init__.py                # Package declaration
    ├── common.py                  # Schemas, token estimators, path resolvers, handoff checkers
    ├── test_runner.py             # Filterable runner with colored console output & JSON reporting
    ├── test_tier1_features.py     # Tier 1: Feature Coverage (75 test cases, >=5 per feature)
    ├── test_tier2_boundaries.py   # Tier 2: Boundary & Corner Cases (75 test cases, >=5 per feature)
    ├── test_tier3_interactions.py # Tier 3: Cross-Feature Pairwise Interactions (10 test cases)
    ├── test_tier4_workloads.py    # Tier 4: Real-World Task Offloading Workloads (4 scenarios)
    └── test_tier5_adversarial.py  # Tier 5: Adversarial Hardening & Stress Verification (7 test cases)
```

### Key Components

1. **POSIX Runner (`run_e2e_tests.sh`)**:
   Provides standard CLI flags (`--tier`, `--milestone`, `--feature`, `-v`/`--verbose`, `--json`, `--failfast`, `-h`/`--help`), sets environment variables (`ANTIGRAVITY_CONFIG_ROOT`, `KIRO_CONFIG_ROOT`), and returns exit code `0` on success, `1` on failure.
2. **Schema & Validation Engine (`common.py`)**:
   Enforces formal JSON schemas for settings, MCP servers, lifecycle hooks, subagents frontmatter, skill frontmatter, and scoped rules frontmatter. Implements the 24,000-byte rule file limit validator, conservative token estimator (~4 chars / token, ~1.33 words / token), and 5-component handoff validator.
3. **Multi-Tier Execution Engine (`test_runner.py`)**:
   Enables fine-grained execution by individual tier, milestone, or feature with colorized reporting and optional machine-readable JSON output.

---

## 3. Test Hierarchy & Tier Breakdown

The test suite is organized into five complementary tiers:

| Tier | Focus | Test Count | Description |
|---|---|---|---|
| **Tier 1** | Feature Coverage | **75** | Basic existence, syntax, and schema conformance for all 15 features (>= 5 tests/feature). |
| **Tier 2** | Boundary & Corner Cases | **75** | Size limits (24KB rule cap, 20k token rules budget), schema boundaries, invalid triggers, broken relative links, and negative cases (>= 5 tests/feature). |
| **Tier 3** | Cross-Feature Interactions | **10** | Pairwise integration testing between components (skills + subagents, hooks + settings, setup installer symlinks, CLI headless schema validation). |
| **Tier 4** | Real-World Workloads | **4** | End-to-end task offloading workflows covering Coding, Research, Documentation, and Static Audit sweeps. |
| **Tier 5** | Adversarial Hardening | **7** | Boundary overflow, path traversal prevention, command injection guards, and malformed payload recovery. |
| **TOTAL** | **Full Suite** | **171** | Complete requirements-driven verification. |

---

## 4. Feature Coverage Mapping Matrix

Every feature defined in `PROJECT.md § Feature Inventory` is mapped across the test tiers:

| # | Feature Name | Target Component | Tier 1 Tests | Tier 2 Tests | Tier 3/4/5 Coverage |
|---|---|---|---|---|---|
| 1 | Architectural Analysis Document | `docs/architecture-guide.md` | `test_f1_01` to `test_f1_05` | `test_f1_b01` to `test_f1_b05` | T3 (Doc synergy) |
| 2 | Task Delegation Strategy Guide | `docs/task-delegation-guide.md` | `test_f2_01` to `test_f2_05` | `test_f2_b01` to `test_f2_b05` | T3 (Protocols), T4 (Offload) |
| 3 | Standalone Directory & Settings Scaffolding | `settings/`, `mcp/`, `hooks/` | `test_f3_01` to `test_f3_05` | `test_f3_b01` to `test_f3_b05` | T3 (Permissions wiring) |
| 4 | Root Steering Rules | `AGENTS.md`, `GEMINI.md` | `test_f4_01` to `test_f4_05` | `test_f4_b01` to `test_f4_b05` | T3 (Agent alignment), T5 (24KB) |
| 5 | Setup & Symlink Installer | `setup.sh` | `test_f5_01` to `test_f5_05` | `test_f5_b01` to `test_f5_b05` | T3 (Symlink wiring) |
| 6 | Custom Subagent Definitions | `.agents/agents/*.md` | `test_f6_01` to `test_f6_05` | `test_f6_b01` to `test_f6_b05` | T3 (Skill interaction), T4, T5 |
| 7 | Modular Scoped Rules | `.agents/rules/*.md` | `test_f7_01` to `test_f7_05` | `test_f7_b01` to `test_f7_b05` | T3 (Rule synergy), T5 |
| 8 | Starter Skill: Task Offloading | `skills/task-offload/` | `test_f8_01` to `test_f8_05` | `test_f8_b01` to `test_f8_b05` | T3, T4 (Coding Offload) |
| 9 | Starter Skill: Codebase Research | `skills/codebase-research/` | `test_f9_01` to `test_f9_05` | `test_f9_b01` to `test_f9_b05` | T4 (Research Offload) |
| 10 | Starter Skill: Documentation Synthesizer | `skills/doc-synthesizer/` | `test_f10_01` to `test_f10_05` | `test_f10_b01` to `test_f10_b05` | T4 (Doc Gen Offload) |
| 11 | Starter Skill: Code Audit & Verification | `skills/code-audit/` | `test_f11_01` to `test_f11_05` | `test_f11_b01` to `test_f11_b05` | T4 (Audit Sweep Offload) |
| 12 | Standalone Project Documentation | `README.md`, `.gitignore` | `test_f12_01` to `test_f12_05` | `test_f12_b01` to `test_f12_b05` | T3 (Git coverage) |
| 13 | Zero-Pollution & Isolation Assertion | Root `Workspace Boundary` | `test_f13_01` to `test_f13_05` | `test_f13_b01` to `test_f13_b05` | Isolation across all tiers |
| 14 | E2E Test Suite & Infrastructure | `tests/run_e2e_tests.sh` | `test_f14_01` to `test_f14_05` | `test_f14_b01` to `test_f14_b05` | Harness meta-tests |
| 15 | Full E2E Verification & Adversarial Hardening | E2E Execution & T5 | `test_f15_01` to `test_f15_05` | `test_f15_b01` to `test_f15_b05` | T5 (Stress & Attack Vectors) |

---

## 5. Execution Guide & CLI Options

### Running the Full Test Suite
```bash
~/personal/antigravity-config/tests/run_e2e_tests.sh
```

### Running Specific Tiers
```bash
# Run Tier 1 only (Feature Coverage)
~/personal/antigravity-config/tests/run_e2e_tests.sh --tier 1

# Run Tier 2 only (Boundary & Corner Cases)
~/personal/antigravity-config/tests/run_e2e_tests.sh --tier 2

# Run Tier 3 only (Cross-Feature Interactions)
~/personal/antigravity-config/tests/run_e2e_tests.sh --tier 3

# Run Tier 4 only (Real-World Workloads)
~/personal/antigravity-config/tests/run_e2e_tests.sh --tier 4

# Run Tier 5 only (Adversarial Hardening)
~/personal/antigravity-config/tests/run_e2e_tests.sh --tier 5
```

### Running by Implementation Milestone
Progressive testability allows validating intermediate milestones as the implementation proceeds:
```bash
# Validate Milestone 1 (Features 1 & 2)
~/personal/antigravity-config/tests/run_e2e_tests.sh --milestone M1

# Validate Milestone 2 (Features 3, 4, 5)
~/personal/antigravity-config/tests/run_e2e_tests.sh --milestone M2

# Validate Milestone 3 (Features 6 & 7)
~/personal/antigravity-config/tests/run_e2e_tests.sh --milestone M3

# Validate Milestone 4 (Features 8, 9, 10, 11)
~/personal/antigravity-config/tests/run_e2e_tests.sh --milestone M4

# Validate Milestone 5 (Features 12 & 13)
~/personal/antigravity-config/tests/run_e2e_tests.sh --milestone M5
```

### Running with Verbose or JSON Output
```bash
# Verbose test-by-test output
~/personal/antigravity-config/tests/run_e2e_tests.sh -v

# Output structured JSON report for automation
~/personal/antigravity-config/tests/run_e2e_tests.sh --json
```

---

## 6. Assertion & Validation Mechanics

1. **Size Limits**:
   - Every rule file (`AGENTS.md`, `GEMINI.md`, `.agents/rules/*.md`) is verified to be strictly `<= 24,000 bytes` (`MAX_RULE_FILE_BYTES`).
   - Combined root rules are evaluated against the `20,000` token shared rules budget (`MAX_SHARED_RULES_BUDGET_TOKENS`).
2. **Schema Validation**:
   - `settings.json`, `mcp_config.json`, and `hooks.json` validated against formal `Draft7Validator` schemas.
   - Protojson camelCase property naming enforced on hook event definitions and payloads.
3. **YAML Frontmatter Integrity**:
   - Subagents frontmatter validated for `name` (lowercase hyphenated regex `^[a-z0-9-]+$`), `description` (non-empty string), `subagent: true`, and non-empty `tools` array.
   - Skills frontmatter validated for `name`, third-person `description`, and absence of uppercase/whitespace characters.
   - Root `AGENTS.md` and `GEMINI.md` strictly verified to NOT contain frontmatter delimiters (`---`), adhering to AGY rules specifications.
4. **Markdown Link Resolution**:
   - Relative links `[text](target)` in all documentation and skills are extracted via regex and verified to resolve to valid filesystem targets on disk.
5. **Zero-Pollution & Sandbox Isolation**:
   - Negative assertions inspect `kiro-config` to guarantee zero Antigravity files (`AGENTS.md`, `GEMINI.md`, `.gemini/`, skills) are created in or symlinked to `kiro-config`.
   - Teamwork directory protection ensures no agent state folder contains `AGENTS.md` or `GEMINI.md`.

---

## 7. Authoritative Sources & Oracles

- **Antigravity Customizations Specification**: `~/.gemini/antigravity-cli/builtin/skills/agy-customizations/SKILL.md` and docs (`rules.md`, `skills.md`, `hooks.md`, `plugins.md`, `json_configs.md`, `mcp_servers.md`).
- **Antigravity CLI Reference & CLI Binary**: `~/.local/bin/agy` (v1.5.4 capabilities, `agy --help`, `agy agents`, `agy models`).
- **User Requirements & Work Order Contract**: `$PRIMARY_CLI_CONFIG/.agents/teamwork/ORIGINAL_REQUEST.md`.
- **Project Architectural Blueprint**: `$PRIMARY_CLI_CONFIG/PROJECT.md`.
