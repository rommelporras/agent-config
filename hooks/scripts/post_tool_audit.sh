#!/usr/bin/env bash
set -euo pipefail

# Read protojson stdin payload defensively
PAYLOAD=$(cat 2>/dev/null || true)
[ -n "${PAYLOAD}" ] || PAYLOAD='{}'

TOOL_NAME=$(echo "${PAYLOAD}" | jq -r '.toolCall.name // ""' 2>/dev/null || echo "")
ERROR=$(echo "${PAYLOAD}" | jq -r '.error // ""' 2>/dev/null || echo "")

if [ -n "${ERROR}" ] && [ "${ERROR}" != "null" ]; then
  echo "[AUDIT] Tool ${TOOL_NAME} failed with: ${ERROR}" >&2
fi

# Expects empty JSON object on stdout
echo "{}"
