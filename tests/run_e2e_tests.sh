#!/usr/bin/env bash
# ==============================================================================
# Antigravity CLI Standalone Configuration — E2E Test Suite Runner
# ==============================================================================
# Usage:
#   ./run_e2e_tests.sh [OPTIONS]
#
# Options:
#   --tier [1|2|3|4|5|all]     Select test tier to run (default: all)
#                                1: Feature Coverage (75 tests, >=5 per feature)
#                                2: Boundary & Corner Cases (75 tests, >=5 per feature)
#                                3: Cross-Feature Interactions (10 pairwise tests)
#                                4: Real-World Workloads (4 offloading scenarios)
#                                5: Adversarial Hardening (7 security & stress tests)
#   --milestone [M1-M6|all]    Filter tests by implementation milestone
#   --feature [1-15|all]       Filter tests by feature inventory number
#   -v, --verbose              Enable detailed test execution logs
#   --json                     Output JSON test summary report
#   --failfast                 Halt on first test failure
#   -h, --help                 Display this help message and exit
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
E2E_DIR="${SCRIPT_DIR}/e2e"

export ANTIGRAVITY_CONFIG_ROOT="${PROJECT_ROOT}"
export KIRO_CONFIG_ROOT="${KIRO_CONFIG_ROOT:-$HOME/.config/kiro}"

# Help flag handler
for arg in "$@"; do
    if [[ "$arg" == "-h" || "$arg" == "--help" ]]; then
        echo "Usage: $(basename "$0") [--tier 1|2|3|4|5|all] [--milestone M1|M2|M3|M4|M5|M6|all] [--feature 1-15] [-v|--verbose] [--json] [--failfast]"
        echo ""
        echo "Tiers:"
        echo "  1: Feature Coverage (Basic syntax, presence, schema conformity)"
        echo "  2: Boundary & Corner Cases (24KB limit, 20k token rules budget, invalid schemas, case-sensitivity)"
        echo "  3: Cross-Feature Interactions (Skills + subagents, hooks + settings, setup installer)"
        echo "  4: Real-World Workloads (Coding, research, doc generation, audit sweep offloads)"
        echo "  5: Adversarial Hardening (Stress, overflow, path traversal, injection defenses)"
        echo ""
        echo "Milestones:"
        echo "  M1: Architectural Analysis & Task Delegation Guides (Features 1-2)"
        echo "  M2: Directory Scaffolding & Core Configuration (Features 3-5)"
        echo "  M3: Custom Agents & Scoped Rules (Features 6-7)"
        echo "  M4: Modular Skills Scaffolding (Features 8-11)"
        echo "  M5: Documentation, Git Repo & Isolation (Features 12-13)"
        echo "  M6: Full E2E Verification & Adversarial Hardening (Features 14-15)"
        exit 0
    fi
done

# Check python3 presence
if ! command -v python3 &>/dev/null; then
    echo "ERROR: python3 is required to execute E2E test suite." >&2
    exit 1
fi

# Execute Python test runner harness
exec python3 "${E2E_DIR}/test_runner.py" "$@"
