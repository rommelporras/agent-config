#!/usr/bin/env bash
set -euo pipefail

# Read protojson stdin payload defensively
PAYLOAD=$(cat 2>/dev/null || true)
PAYLOAD="${PAYLOAD:-{}}"

# Proceed normally
cat << 'EOF'
{
  "injectSteps": [],
  "terminationBehavior": ""
}
EOF
