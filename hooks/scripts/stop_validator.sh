#!/usr/bin/env bash
set -euo pipefail

# Allow clean termination (Antigravity wakes up reactively when background tasks complete)
cat << 'EOF'
{
  "decision": ""
}
EOF

