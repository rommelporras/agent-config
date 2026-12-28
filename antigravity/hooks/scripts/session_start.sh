#!/usr/bin/env bash
set -euo pipefail

resolve_active_harnesses_label() {
  local default_label="Active harnesses: antigravity (AGY-only)."
  local script_dir repo_root env_file
  script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
  repo_root="$(cd "${script_dir}/../../.." && pwd -P)"
  if [ -n "${AGENT_CONFIG_HARNESSES_ENV:-}" ]; then
    env_file="${AGENT_CONFIG_HARNESSES_ENV}"
  else
    if [ -L "${repo_root}/.local" ]; then
      printf '%s' "${default_label}"
      return 0
    fi
    env_file="${repo_root}/.local/harnesses.env"
  fi

  # Read regular non-symlink harnesses.env without source/eval to avoid code execution.
  if [ ! -f "${env_file}" ] || [ -L "${env_file}" ] || [ ! -r "${env_file}" ]; then
    printf '%s' "${default_label}"
    return 0
  fi

  local dq_re='^"([^"]*)"([[:space:]]*(#.*)?)?$'
  local sq_re="^'([^']*)'([[:space:]]*(#.*)?)?$"
  local unquoted_comment_re='^([^#]*)[[:space:]]+#.*$'
  local raw_val="" found=0 line trimmed rhs

  while IFS= read -r line || [ -n "${line}" ]; do
    line="${line%$'\r'}"
    trimmed="${line#"${line%%[![:space:]]*}"}"
    trimmed="${trimmed%"${trimmed##*[![:space:]]}"}"
    [ -z "${trimmed}" ] && continue
    [[ "${trimmed}" == \#* ]] && continue
    if [[ "${trimmed}" == export[[:space:]]* ]]; then
      trimmed="${trimmed#export}"
      trimmed="${trimmed#"${trimmed%%[![:space:]]*}"}"
    fi
    if [[ "${trimmed}" == ACTIVE_HARNESSES=* ]]; then
      rhs="${trimmed#ACTIVE_HARNESSES=}"
      rhs="${rhs#"${rhs%%[![:space:]]*}"}"
      rhs="${rhs%"${rhs##*[![:space:]]}"}"
      if [[ "${rhs}" == \"* ]]; then
        if [[ "${rhs}" =~ ${dq_re} ]]; then
          raw_val="${BASH_REMATCH[1]}"
        else
          raw_val="__INVALID__"
        fi
      elif [[ "${rhs}" == \'* ]]; then
        if [[ "${rhs}" =~ ${sq_re} ]]; then
          raw_val="${BASH_REMATCH[1]}"
        else
          raw_val="__INVALID__"
        fi
      else
        if [[ "${rhs}" =~ ${unquoted_comment_re} ]]; then
          rhs="${BASH_REMATCH[1]}"
          rhs="${rhs%"${rhs##*[![:space:]]}"}"
        elif [[ "${rhs}" == \#* ]]; then
          rhs=""
        fi
        raw_val="${rhs}"
      fi
      found=1
    fi
  done < "${env_file}"

  if [ "${found}" -eq 0 ] || [ -z "${raw_val}" ]; then
    printf '%s' "${default_label}"
    return 0
  fi

  local has_agy=0 has_codex=0 has_claude=0 normalized token
  local -a tokens=()
  normalized="${raw_val//,/ }"
  set -f
  IFS=$' \t' read -ra tokens <<< "${normalized}"
  set +f

  if [ "${#tokens[@]}" -eq 0 ]; then
    printf '%s' "${default_label}"
    return 0
  fi

  for token in "${tokens[@]}"; do
    case "${token}" in
      antigravity) has_agy=1 ;;
      codex) has_codex=1 ;;
      claude) has_claude=1 ;;
      *)
        printf '%s' "${default_label}"
        return 0
        ;;
    esac
  done

  if [ "${has_agy}" -eq 1 ] && [ "${has_codex}" -eq 0 ] && [ "${has_claude}" -eq 0 ]; then
    printf '%s' "Active harnesses: antigravity (AGY-only)."
  elif [ "${has_agy}" -eq 1 ] && [ "${has_codex}" -eq 1 ] && [ "${has_claude}" -eq 0 ]; then
    printf '%s' "Active harnesses: antigravity, codex (AGY+Codex)."
  elif [ "${has_agy}" -eq 1 ] && [ "${has_codex}" -eq 0 ] && [ "${has_claude}" -eq 1 ]; then
    printf '%s' "Active harnesses: antigravity, claude (AGY+Claude)."
  elif [ "${has_agy}" -eq 1 ] && [ "${has_codex}" -eq 1 ] && [ "${has_claude}" -eq 1 ]; then
    printf '%s' "Active harnesses: antigravity, codex, claude (AGY+Codex+Claude)."
  elif [ "${has_codex}" -eq 1 ] && [ "${has_claude}" -eq 0 ]; then
    printf '%s' "Active harnesses: codex."
  elif [ "${has_codex}" -eq 0 ] && [ "${has_claude}" -eq 1 ]; then
    printf '%s' "Active harnesses: claude."
  else
    printf '%s' "Active harnesses: claude, codex."
  fi
}

HARNESS_LABEL="$(resolve_active_harnesses_label)"

PAYLOAD=$(cat 2>/dev/null || true)
[ -n "${PAYLOAD}" ] || PAYLOAD='{}'

if ! command -v jq &>/dev/null; then
  printf '{"injectSteps":[{"systemMessage":{"systemMessage":"Environment validated: Antigravity CLI active. Orchestrator-first & safety guardrails loaded. %s"}}]}\n' "${HARNESS_LABEL}"
  exit 0
fi

WORKSPACE_PATH=""
if JQ_OUT=$(printf '%s\n' "${PAYLOAD}" | jq -r '
  if (.workspacePaths | type) == "array" and (.workspacePaths | length) > 0 and (.workspacePaths[0] | type) == "string" then .workspacePaths[0]
  elif (.cwd | type) == "string" then .cwd
  else ""
  end | gsub("[\r\n]"; "")
' 2>/dev/null); then
  IFS= read -r WORKSPACE_PATH <<< "${JQ_OUT}" || true
fi

EXT_LIST=""
if [ -n "${WORKSPACE_PATH}" ] && [ -d "${WORKSPACE_PATH}" ]; then
  EXT_CONVS=()
  if [ -f "${WORKSPACE_PATH}/AGENTS.md" ]; then
    EXT_CONVS+=("AGENTS.md")
  fi
  if [ -f "${WORKSPACE_PATH}/docs/context/Conventions.md" ]; then
    EXT_CONVS+=("docs/context/Conventions.md")
  fi
  if [ -d "${WORKSPACE_PATH}/.kiro/steering" ]; then
    for f in "${WORKSPACE_PATH}/.kiro/steering/"*.md; do
      if [ -f "${f}" ]; then
        EXT_CONVS+=(".kiro/steering/*.md")
        break
      fi
    done
  fi
  if [ "${#EXT_CONVS[@]}" -gt 0 ]; then
    for item in "${EXT_CONVS[@]}"; do
      EXT_LIST="${EXT_LIST:+${EXT_LIST}, }${item}"
    done
  fi
fi

SYS_MSG="Environment validated: Antigravity CLI active. Orchestrator-first & safety guardrails loaded."
if [ -n "${EXT_LIST}" ]; then
  SYS_MSG="${SYS_MSG} Repo conventions detected (read read-only before planning/editing): ${EXT_LIST}."
fi
SYS_MSG="${SYS_MSG} ${HARNESS_LABEL}"

# Antigravity hooks require protojson camelCase.
jq -n --arg msg "${SYS_MSG}" '{
  injectSteps: [
    {
      systemMessage: {
        systemMessage: $msg
      }
    }
  ]
}'
