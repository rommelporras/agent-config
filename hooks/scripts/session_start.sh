#!/usr/bin/env bash
set -euo pipefail

# Read protojson stdin payload defensively
PAYLOAD=$(cat 2>/dev/null || true)
[ -n "${PAYLOAD}" ] || PAYLOAD='{}'

WORKSPACE_PATH=$(echo "${PAYLOAD}" | jq -r '.workspacePaths[0] // .cwd // ""' 2>/dev/null || echo "")
MODEL_NAME=$(echo "${PAYLOAD}" | jq -r 'if (.modelName // "") == "" then "Orchestrator (Neon)" else .modelName end' 2>/dev/null || echo "Orchestrator (Neon)")

EXT_LIST=""
if [ -n "${WORKSPACE_PATH}" ] && [ -d "${WORKSPACE_PATH}" ]; then
  EXT_CONVS=()
  if [ -f "${WORKSPACE_PATH}/docs/context/Conventions.md" ]; then
    EXT_CONVS+=("docs/context/Conventions.md")
  fi
  if [ -d "${WORKSPACE_PATH}/.kiro/steering" ]; then
    while IFS= read -r steering_name; do
      [ -n "${steering_name}" ] && EXT_CONVS+=(".kiro/steering/${steering_name}")
    done < <(
      for f in "${WORKSPACE_PATH}/.kiro/steering/"*.md; do
        if [ -f "${f}" ]; then
          printf '%s\n' "${f##*/}"
        fi
      done | LC_ALL=C sort || true
    )
  fi
  if [ "${#EXT_CONVS[@]}" -gt 0 ]; then
    for item in "${EXT_CONVS[@]}"; do
      EXT_LIST="${EXT_LIST:+${EXT_LIST}, }${item}"
    done
  fi
fi

LOCATION="${WORKSPACE_PATH:+ in ${WORKSPACE_PATH}}"
SYS_MSG="Environment validated: Antigravity CLI active${LOCATION} (model: ${MODEL_NAME}). Orchestrator-first & safety guardrails loaded."
if [ -n "${EXT_LIST}" ]; then
  SYS_MSG="${SYS_MSG} External conventions detected (read read-only before planning/editing): ${EXT_LIST}."
fi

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
