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
CACHE_PCT=""
QUOTA_PCT=""

if command -v jq &>/dev/null; then
  if JQ_OUT=$(printf '%s\n' "${PAYLOAD}" | jq -r '
    def nonneg_num_or_zero:
      if . == null then 0
      elif (type == "number") and (. >= 0) then .
      else null
      end;

    (if (.model | type) == "object" then (.model.display_name // .model.id // "Orchestrator (Neon)") elif (.model | type) == "string" and .model != "" then .model else "Orchestrator (Neon)" end | tostring | gsub("[\r\n]"; "")),
    (if (.cwd | type) == "string" and .cwd != "" then .cwd else "~" end | gsub("[\r\n]"; "")),
    (if (.vcs | type) == "object" and (.vcs.branch | type) == "string" then .vcs.branch else "" end | gsub("[\r\n]"; "")),
    (if (.context_window | type) == "object" and ((.context_window.used_percentage | type) == "number" or (.context_window.used_percentage | type) == "string") then (.context_window.used_percentage | tostring) else "0" end),
    (if (.subagents | type) == "array" then (.subagents | length | tostring) else "0" end),
    (if (.context_window | type) == "object" and (.context_window.current_usage | type) == "object" and (.context_window.current_usage | length) > 0 then
      (.context_window.current_usage |
        (.input_tokens | nonneg_num_or_zero) as $in |
        (.cache_read_input_tokens | nonneg_num_or_zero) as $cr |
        (.cache_creation_input_tokens | nonneg_num_or_zero) as $cc |
        if ($in != null) and ($cr != null) and ($cc != null) and (($in + $cr + $cc) > 0) then
          ((($cr * 100) / ($in + $cr + $cc)) | round | if . < 0 then 0 elif . > 100 then 100 else . end | tostring)
        else "" end)
    else "" end),
    ([
      (.quota? | objects | .remaining_fraction?),
      (.quota? | objects | to_entries[]? | .value | objects | .remaining_fraction?),
      (.quotas? | (arrays, objects) | .[]? | objects | .remaining_fraction?)
    ] | map(select((type == "number") and (. >= 0) and (. <= 1)))) as $qvals |
    (if ($qvals | length) > 0 then
      (($qvals | min * 100) | round | if . < 0 then 0 elif . > 100 then 100 else . end | tostring)
    else "" end)
  ' 2>/dev/null); then
    {
      IFS= read -r MODEL || true
      IFS= read -r RAW_CWD || true
      IFS= read -r BRANCH || true
      IFS= read -r RAW_PCT || true
      IFS= read -r SUBAGENT_COUNT || true
      IFS= read -r CACHE_PCT || true
      IFS= read -r QUOTA_PCT || true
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

# ANSI Color Codes (using $'...' so printf receives real ESC bytes cleanly)
CYAN=$'\033[0;36m'
GREEN=$'\033[0;32m'
YELLOW=$'\033[0;33m'
RED=$'\033[0;31m'
MAGENTA=$'\033[0;35m'
RESET=$'\033[0m'

CACHE_SEGMENT=""
if [[ "${CACHE_PCT}" =~ ^[0-9]+$ ]]; then
  if [ "${CACHE_PCT}" -ge 80 ]; then
    CACHE_COLOR="${GREEN}"
  elif [ "${CACHE_PCT}" -ge 60 ]; then
    CACHE_COLOR="${YELLOW}"
  else
    CACHE_COLOR="${RED}"
  fi
  CACHE_SEGMENT=" | ${CACHE_COLOR}cache:${CACHE_PCT}%${RESET}"
fi

QUOTA_SEGMENT=""
if [[ "${QUOTA_PCT}" =~ ^[0-9]+$ ]]; then
  if [ "${QUOTA_PCT}" -ge 50 ]; then
    QUOTA_COLOR="${GREEN}"
  elif [ "${QUOTA_PCT}" -ge 20 ]; then
    QUOTA_COLOR="${YELLOW}"
  else
    QUOTA_COLOR="${RED}"
  fi
  QUOTA_SEGMENT=" | ${QUOTA_COLOR}quota:${QUOTA_PCT}%${RESET}"
fi

AGENT_SUFFIX=""
if [ "${SUBAGENT_COUNT}" -gt 0 ] 2>/dev/null; then
  AGENT_SUFFIX=" | agents:${SUBAGENT_COUNT}"
fi

# Render single clean telemetry statusline (omit git segment outside repos)
if [ -n "${BRANCH}" ]; then
  printf '%s[AGY]%s %s%s%s | %s%s%s | git:%s%s%s | ctx:%s%%%s%s%s\n' \
    "${MAGENTA}" "${RESET}" "${CYAN}" "${MODEL}" "${RESET}" "${GREEN}" "${CWD}" "${RESET}" \
    "${YELLOW}" "${BRANCH}" "${RESET}" "${USED_PCT}" "${CACHE_SEGMENT}" "${QUOTA_SEGMENT}" "${AGENT_SUFFIX}"
else
  printf '%s[AGY]%s %s%s%s | %s%s%s | ctx:%s%%%s%s%s\n' \
    "${MAGENTA}" "${RESET}" "${CYAN}" "${MODEL}" "${RESET}" "${GREEN}" "${CWD}" "${RESET}" \
    "${USED_PCT}" "${CACHE_SEGMENT}" "${QUOTA_SEGMENT}" "${AGENT_SUFFIX}"
fi
