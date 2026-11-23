#!/usr/bin/env bash
set -euo pipefail

# Read protojson stdin payload defensively
PAYLOAD=$(cat 2>/dev/null || true)
[ -n "${PAYLOAD}" ] || PAYLOAD='{}'

if ! command -v jq &>/dev/null; then
  printf '{"injectSteps":[{"systemMessage":{"systemMessage":"Environment validated: Antigravity CLI active (model: Orchestrator (Neon)). Orchestrator-first & safety guardrails loaded."}}]}\n'
  exit 0
fi

WORKSPACE_PATH=""
MODEL_NAME="Orchestrator (Neon)"
if JQ_OUT=$(printf '%s\n' "${PAYLOAD}" | jq -r '
  (if (.workspacePaths | type) == "array" and (.workspacePaths | length) > 0 and (.workspacePaths[0] | type) == "string" then .workspacePaths[0] elif (.cwd | type) == "string" then .cwd else "" end | gsub("[\r\n]"; "")),
  (if (.modelName | type) == "string" and .modelName != "" then .modelName else "Orchestrator (Neon)" end | gsub("[\r\n]"; ""))
' 2>/dev/null); then
  {
    IFS= read -r WORKSPACE_PATH || true
    IFS= read -r MODEL_NAME || true
  } <<< "${JQ_OUT}"
fi
MODEL_NAME="${MODEL_NAME:-Orchestrator (Neon)}"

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

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "${AGY_REPO_MAP:-1}" != "0" ] && [ -n "${WORKSPACE_PATH}" ] && [ -d "${WORKSPACE_PATH}" ] && command -v python3 &>/dev/null && [ -f "${SCRIPT_DIR}/repo_map.py" ]; then
  RAW_MAP=$(python3 "${SCRIPT_DIR}/repo_map.py" "${WORKSPACE_PATH}" 2>/dev/null || true)
  REPO_MAP=$(printf '%s' "${RAW_MAP}" | tr '\r\n' '  ' | tr -s ' ')
  REPO_MAP="${REPO_MAP#"${REPO_MAP%%[![:space:]]*}"}"
  REPO_MAP="${REPO_MAP%"${REPO_MAP##*[![:space:]]}"}"
  if [ -n "${REPO_MAP}" ]; then
    SYS_MSG="${SYS_MSG} ${REPO_MAP}"
  fi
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
