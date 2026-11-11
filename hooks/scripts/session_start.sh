#!/usr/bin/env bash
set -euo pipefail

# Read protojson stdin payload defensively
PAYLOAD=$(cat 2>/dev/null || true)
PAYLOAD="${PAYLOAD:-{}}"
WORKSPACE_PATH=$(echo "${PAYLOAD}" | jq -r '.workspacePaths[0] // .cwd // ""' 2>/dev/null || echo "")

SYS_MSG="Environment validated: Antigravity CLI autonomous workhorse active in ${WORKSPACE_PATH}. Dual-agent handoff protocol loaded."

# Emit injectSteps in protojson camelCase safely via jq
jq -n --arg msg "${SYS_MSG}" '{
  injectSteps: [
    {
      systemMessage: {
        systemMessage: $msg
      }
    }
  ]
}'
