#!/usr/bin/env bash
set -euo pipefail

# Read protojson stdin payload defensively
PAYLOAD=$(cat 2>/dev/null || true)
PAYLOAD="${PAYLOAD:-{}}"

cat << 'EOF'
{
  "injectSteps": [
    {
      "systemMessage": {
        "systemMessage": "GUIDANCE: Maintain zero pollution in kiro-config. Ensure all tests and linting pass before emitting completion handoff."
      }
    }
  ],
  "terminationBehavior": ""
}
EOF
