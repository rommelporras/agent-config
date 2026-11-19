#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  echo "Usage: $(basename "$0") [-v|--failfast]"
  echo "Delegates to tests/run_tests.sh to execute the behavioral test suite."
  exit 0
fi

# Pass through unittest-compatible flags (e.g., -v, --failfast)
exec "${SCRIPT_DIR}/run_tests.sh" "$@"
