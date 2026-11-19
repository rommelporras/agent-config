#!/usr/bin/env bash
# ==============================================================================
# statusline.sh — Antigravity CLI Real-Time Terminal Telemetry Script
# ==============================================================================
# Consumes structured JSON telemetry from stdin and prints a single styled line.
# ==============================================================================

set -euo pipefail

# Read stdin telemetry JSON defensively
PAYLOAD=$(cat 2>/dev/null || true)
[ -n "${PAYLOAD}" ] || PAYLOAD='{}'

MODEL="Orchestrator (Neon)"
RAW_CWD="~"
BRANCH=""
RAW_PCT="0"
SUBAGENT_COUNT="0"

if command -v jq &>/dev/null; then
  if JQ_OUT=$(printf '%s\n' "${PAYLOAD}" | jq -r '
    (if (.model | type) == "object" then (.model.display_name // .model.id // "Orchestrator (Neon)") elif (.model | type) == "string" and .model != "" then .model else "Orchestrator (Neon)" end | tostring | gsub("[\r\n]"; "")),
    (if (.cwd | type) == "string" and .cwd != "" then .cwd else "~" end | gsub("[\r\n]"; "")),
    (if (.vcs | type) == "object" and (.vcs.branch | type) == "string" then .vcs.branch else "" end | gsub("[\r\n]"; "")),
    (if (.context_window | type) == "object" and ((.context_window.used_percentage | type) == "number" or (.context_window.used_percentage | type) == "string") then (.context_window.used_percentage | tostring) else "0" end),
    (if (.subagents | type) == "array" then (.subagents | length | tostring) else "0" end)
  ' 2>/dev/null); then
    {
      IFS= read -r MODEL || true
      IFS= read -r RAW_CWD || true
      IFS= read -r BRANCH || true
      IFS= read -r RAW_PCT || true
      IFS= read -r SUBAGENT_COUNT || true
    } <<< "${JQ_OUT}"
  fi
fi

MODEL="${MODEL:-Orchestrator (Neon)}"
RAW_CWD="${RAW_CWD:-~}"
HOME_CLEAN="${HOME:-}"
HOME_CLEAN="${HOME_CLEAN%/}"

if [ -n "${HOME_CLEAN}" ] && [ "${RAW_CWD}" = "${HOME_CLEAN}" ]; then
  CWD="~"
elif [ -n "${HOME_CLEAN}" ] && [[ "${RAW_CWD}" == "${HOME_CLEAN}/"* ]]; then
  TILDE='~'
  CWD="${TILDE}/${RAW_CWD#"${HOME_CLEAN}/"}"
else
  CWD="${RAW_CWD:-~}"
fi

if ! USED_PCT=$(LC_ALL=C printf "%.1f" "${RAW_PCT:-0}" 2>/dev/null); then
  USED_PCT="0.0"
fi
SUBAGENT_COUNT="${SUBAGENT_COUNT:-0}"

# ANSI Color Codes
CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
MAGENTA='\033[0;35m'
RESET='\033[0m'

AGENT_SUFFIX=""
if [ "${SUBAGENT_COUNT}" -gt 0 ] 2>/dev/null; then
  AGENT_SUFFIX=" | agents:${SUBAGENT_COUNT}"
fi

# Render single clean telemetry statusline (omit git segment outside repos)
if [ -n "${BRANCH}" ]; then
  printf "${MAGENTA}[AGY]${RESET} ${CYAN}%s${RESET} | ${GREEN}%s${RESET} | git:${YELLOW}%s${RESET} | ctx:%s%%%s\n" \
    "${MODEL}" "${CWD}" "${BRANCH}" "${USED_PCT}" "${AGENT_SUFFIX}"
else
  printf "${MAGENTA}[AGY]${RESET} ${CYAN}%s${RESET} | ${GREEN}%s${RESET} | ctx:%s%%%s\n" \
    "${MODEL}" "${CWD}" "${USED_PCT}" "${AGENT_SUFFIX}"
fi
