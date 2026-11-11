# TEST READY — Standalone Antigravity CLI Configuration

## Status: READY FOR VERIFICATION

The requirements-driven, opaque-box E2E test harness and multi-tier test suite have been implemented and validated. All test modules, schemas, boundary constraints, and adversarial checks are in place under `tests/`.

---

## Test Runner Command

```bash
./tests/run_e2e_tests.sh
```

### Options & Quick Reference
```bash
# Run all tiers (Tiers 1-5, total 171 tests)
./tests/run_e2e_tests.sh

# Run specific tier
./tests/run_e2e_tests.sh --tier 1    # Tier 1: Feature Coverage (75 tests)
./tests/run_e2e_tests.sh --tier 2    # Tier 2: Boundary & Corner Cases (75 tests)
./tests/run_e2e_tests.sh --tier 3    # Tier 3: Cross-Feature Interactions (10 tests)
./tests/run_e2e_tests.sh --tier 4    # Tier 4: Real-World Workloads (4 tests)
./tests/run_e2e_tests.sh --tier 5    # Tier 5: Adversarial Hardening (7 tests)

# Progressive Milestone Verification
./tests/run_e2e_tests.sh --milestone M1   # Features 1 & 2 (Docs)
./tests/run_e2e_tests.sh --milestone M2   # Features 3, 4, 5 (Scaffolding, rules, installer)
./tests/run_e2e_tests.sh --milestone M3   # Features 6 & 7 (Subagents & Scoped Rules)
./tests/run_e2e_tests.sh --milestone M4   # Features 8, 9, 10, 11 (Starter Skills)
./tests/run_e2e_tests.sh --milestone M5   # Features 12 & 13 (README, .gitignore, Zero Pollution)
./tests/run_e2e_tests.sh --milestone M6   # Full E2E & Adversarial Hardening

# Output Formats
./tests/run_e2e_tests.sh -v               # Verbose execution trace
./tests/run_e2e_tests.sh --json           # Machine-readable JSON summary
./tests/run_e2e_tests.sh --failfast       # Stop immediately on first failure
```

---

## Test Tier Inventory

| Tier | Focus Area | Test Count | Description & Scope |
|---|---|---|---|
| **Tier 1** | Feature Coverage | **75** | Basic existence, syntax, and schema conformance for all 15 features (>= 5 tests/feature). |
| **Tier 2** | Boundary & Corner Cases | **75** | Strict 24KB rule file limit, 20k token shared rules budget, invalid schemas, link resolution, case sensitivity (>= 5 tests/feature). |
| **Tier 3** | Cross-Feature Interactions | **10** | Pairwise integration testing (skills + subagents, hooks + settings, setup script symlink verification, CLI headless json-schema validation). |
| **Tier 4** | Real-World Workloads | **4** | Full offload lifecycles: Coding task offload, Research task offload, Doc generation offload, and Static audit sweep offload. |
| **Tier 5** | Adversarial Hardening | **7** | 24,001-byte boundary overflow, token budget overflow stress, path traversal defense, command injection defense, least privilege tools. |
| **Total** | **Full E2E Suite** | **171** | Comprehensive opaque-box test coverage. |

---

## Feature Coverage Checklist (All 15 Features)

| Feature # | Feature Name | Target Artifact | Tier 1 (Coverage) | Tier 2 (Boundary) | Interactions / Workload / Adversarial |
|---|---|---|---|---|---|
| **Feature 1** | Architectural Analysis Document | `docs/architecture-guide.md` | `test_f1_01` – `test_f1_05` (5 tests) | `test_f1_b01` – `test_f1_b05` (5 tests) | Tier 3 (Doc linking) |
| **Feature 2** | Task Delegation Strategy Guide | `docs/task-delegation-guide.md` | `test_f2_01` – `test_f2_05` (5 tests) | `test_f2_b01` – `test_f2_b05` (5 tests) | Tier 3 (Protocols), Tier 4 |
| **Feature 3** | Standalone Directory & Settings Scaffolding | `settings/`, `mcp/`, `hooks/` | `test_f3_01` – `test_f3_05` (5 tests) | `test_f3_b01` – `test_f3_b05` (5 tests) | Tier 3 (Permissions wiring) |
| **Feature 4** | Root Steering Rules | `AGENTS.md`, `GEMINI.md` | `test_f4_01` – `test_f4_05` (5 tests) | `test_f4_b01` – `test_f4_b05` (5 tests) | Tier 3 (Agent alignment), Tier 5 |
| **Feature 5** | Setup & Symlink Installer | `setup.sh` | `test_f5_01` – `test_f5_05` (5 tests) | `test_f5_b01` – `test_f5_b05` (5 tests) | Tier 3 (Symlink verification) |
| **Feature 6** | Custom Subagent Definitions | `.agents/agents/*.md` | `test_f6_01` – `test_f6_05` (5 tests) | `test_f6_b01` – `test_f6_b05` (5 tests) | Tier 3 (Skill interaction), Tier 5 |
| **Feature 7** | Modular Scoped Rules | `.agents/rules/*.md` | `test_f7_01` – `test_f7_05` (5 tests) | `test_f7_b01` – `test_f7_b05` (5 tests) | Tier 3 (Rule synergy), Tier 5 |
| **Feature 8** | Starter Skill: Task Offloading | `skills/task-offload/` | `test_f8_01` – `test_f8_05` (5 tests) | `test_f8_b01` – `test_f8_b05` (5 tests) | Tier 3, Tier 4 (Coding Offload) |
| **Feature 9** | Starter Skill: Codebase Research | `skills/codebase-research/` | `test_f9_01` – `test_f9_05` (5 tests) | `test_f9_b01` – `test_f9_b05` (5 tests) | Tier 4 (Research Offload) |
| **Feature 10** | Starter Skill: Documentation Synthesizer | `skills/doc-synthesizer/` | `test_f10_01` – `test_f10_05` (5 tests) | `test_f10_b01` – `test_f10_b05` (5 tests) | Tier 4 (Doc Gen Offload) |
| **Feature 11** | Starter Skill: Code Audit & Verification | `skills/code-audit/` | `test_f11_01` – `test_f11_05` (5 tests) | `test_f11_b01` – `test_f11_b05` (5 tests) | Tier 4 (Audit Sweep Offload) |
| **Feature 12** | Standalone Project Documentation | `README.md`, `.gitignore` | `test_f12_01` – `test_f12_05` (5 tests) | `test_f12_b01` – `test_f12_b05` (5 tests) | Tier 3 (Git coverage) |
| **Feature 13** | Zero-Pollution & Isolation Assertion | `Workspace Boundary` | `test_f13_01` – `test_f13_05` (5 tests) | `test_f13_b01` – `test_f13_b05` (5 tests) | Cross-workspace isolation assertions |
| **Feature 14** | E2E Test Suite & Infrastructure | `tests/run_e2e_tests.sh` | `test_f14_01` – `test_f14_05` (5 tests) | `test_f14_b01` – `test_f14_b05` (5 tests) | Harness self-tests |
| **Feature 15** | Full E2E Verification & Adversarial Hardening | E2E Suite & Tier 5 | `test_f15_01` – `test_f15_05` (5 tests) | `test_f15_b01` – `test_f15_b05` (5 tests) | Tier 5 (Stress & Attack Vectors) |

---

## Instructions for Implementing Agents

As you implement each milestone:
1. Run `./tests/run_e2e_tests.sh --milestone <M1|M2|...>` to verify your changes against the specific milestone tests.
2. Ensure all tests for your milestone turn **GREEN (PASS)** before signaling milestone completion.
3. Keep rule files strictly under **24,000 bytes** and ensure frontmatter conforms to specifications defined in `TEST_INFRA.md`.
4. Run the full suite with `./tests/run_e2e_tests.sh` to confirm zero regression across completed milestones.
