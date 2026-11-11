#!/usr/bin/env bash
set -euo pipefail

# Read protojson stdin payload defensively
PAYLOAD=$(cat 2>/dev/null || true)
PAYLOAD="${PAYLOAD:-{}}"
TOOL_NAME=$(echo "${PAYLOAD}" | jq -r '.toolCall.name // ""' 2>/dev/null || echo "")
CMD_LINE=$(echo "${PAYLOAD}" | jq -r '.toolCall.args.CommandLine // ""' 2>/dev/null || echo "")

# Hard deny: Match destructive/root commands at command invocation boundaries
DENY_PATTERN="(^|[;&|])[[:space:]]*(sudo\b|dd\b|mkfs(\.[a-z0-9]+)?\b|rm[[:space:]]+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r)[[:space:]]+(/|/\*|--no-preserve-root)|:\(\)\{\s*:\|:&\s*\};:|git[[:space:]]+push[[:space:]]+.*(--force\b|-f\b|--force-with-lease\b)|git[[:space:]]+clean[[:space:]]+.*-[a-zA-Z]*f|terraform[[:space:]]+apply\b|kubectl[[:space:]]+apply\b|helm[[:space:]]+install\b|shutdown\b|reboot\b)"

if echo "${CMD_LINE}" | grep -qE "${DENY_PATTERN}"; then
  jq -n \
    --arg decision "deny" \
    --arg reason "Security Gate: Destructive, root, or mutating cloud command blocked by pre_tool_safety.sh." \
    '{decision: $decision, reason: $reason}'
  exit 0
fi

# Interactive confirmation: Match state-modifying commands at command invocation boundaries
ASK_PATTERN="(^|[;&|])[[:space:]]*(git[[:space:]]+(commit|push)\b|npm[[:space:]]+install\b|pip[[:space:]]+install\b|docker[[:space:]]+(run|build)\b)"

if echo "${CMD_LINE}" | grep -qE "${ASK_PATTERN}"; then
  jq -n \
    --arg decision "ask" \
    --arg reason "State-modifying command: ${CMD_LINE}" \
    '{decision: $decision, reason: $reason}'
  exit 0
fi

# Auto-allow safe commands
jq -n '{decision: "allow"}'
