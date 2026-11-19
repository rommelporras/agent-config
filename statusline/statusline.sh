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

# Extract telemetry attributes in a single jq invocation
{
  read -r MODEL
  read -r RAW_CWD
  read -r BRANCH
  read -r RAW_PCT
  read -r SUBAGENT_COUNT
} < <(echo "${PAYLOAD}" | jq -r '
  (if (.model | type) == "object" then (.model.display_name // .model.id // "Orchestrator (Neon)") else (.model // "Orchestrator (Neon)") end),
  (.cwd // "~"),
  (.vcs.branch // "main"),
  ((.context_window.used_percentage // 0) | tostring),
  ((.subagents // [] | length) | tostring)
' 2>/dev/null || printf "%s\n" "Orchestrator (Neon)" "~" "main" "0" "0")

CWD="${RAW_CWD/#$HOME/\~}"
CWD="${CWD:-~}"
USED_PCT=$(printf "%.1f" "${RAW_PCT}" 2>/dev/null || echo "0.0")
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

# Render single clean telemetry statusline
printf "${MAGENTA}[AGY]${RESET} ${CYAN}%s${RESET} | ${GREEN}%s${RESET} | git:${YELLOW}%s${RESET} | ctx:%s%%%s\n" \
  "${MODEL}" "${CWD}" "${BRANCH}" "${USED_PCT}" "${AGENT_SUFFIX}"
