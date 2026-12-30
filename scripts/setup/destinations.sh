# shellcheck shell=bash
# shellcheck disable=SC2034,SC2154

is_single_segment() {
  local seg="$1"
  [ -n "${seg}" ] && [ "${seg}" != "." ] && [ "${seg}" != ".." ] && [[ "${seg}" != */* ]]
}

is_allowed_dir_dest() {
  local dest="$1"
  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    case "${dest}" in
      "${AGY_SKILLS_PARENT}"|"${HOME}/.gemini/config"|"${AGY_CLI_DIR}")
        return 0
        ;;
    esac
  fi
  if [ "${HARNESS_CODEX}" = true ]; then
    case "${dest}" in
      "${CODEX_AGENTS_PARENT}"|"${CODEX_HOME_DIR}"|"${HOME}/.agents/skills")
        return 0
        ;;
    esac
  fi
  if [ "${HARNESS_CLAUDE}" = true ]; then
    case "${dest}" in
      "${CLAUDE_ROOT}"|"${CLAUDE_SKILLS_PARENT}"|"${CLAUDE_RULES_PARENT}")
        return 0
        ;;
    esac
  fi
  return 1
}

is_allowed_backup_dir_dest() {
  local dest="$1"
  if [ "${dest}" = "${CLAUDE_ROOT}" ] || [ "${dest}" = "${USER_HOME_PATH}/.claude" ]; then
    return 1
  fi
  is_allowed_dir_dest "${dest}"
}

is_allowed_symlink_dest() {
  local dest="$1"
  local child
  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    case "${dest}" in
      "${HOME}/.gemini/config/hooks.json"|\
      "${HOME}/.gemini/config/mcp_config.json"|\
      "${HOME}/.gemini/config/agents"|\
      "${HOME}/.gemini/config/rules")
        return 0
        ;;
      "${AGY_SKILLS_PARENT}/"*)
        child="${dest#"${AGY_SKILLS_PARENT}/"}"
        is_single_segment "${child}" && return 0
        return 1
        ;;
    esac
  fi
  if [ "${HARNESS_CODEX}" = true ]; then
    case "${dest}" in
      "${CODEX_HOME_DIR}/AGENTS.md")
        return 0
        ;;
      "${HOME}/.agents/skills/"*)
        child="${dest#"${HOME}/.agents/skills/"}"
        is_single_segment "${child}" && return 0
        return 1
        ;;
    esac
  fi
  if [ "${HARNESS_CLAUDE}" = true ]; then
    case "${dest}" in
      "${CLAUDE_ROOT}/CLAUDE.md"|\
      "${CLAUDE_ROOT}/settings.json"|\
      "${CLAUDE_ROOT}/statusline-command.sh"|\
      "${CLAUDE_ROOT}/hooks"|\
      "${CLAUDE_ROOT}/agents"|\
      "${CLAUDE_ROOT}/output-styles")
        return 0
        ;;
      "${CLAUDE_SKILLS_PARENT}/"*)
        child="${dest#"${CLAUDE_SKILLS_PARENT}/"}"
        is_single_segment "${child}" && return 0
        return 1
        ;;
      "${CLAUDE_RULES_PARENT}/"*)
        child="${dest#"${CLAUDE_RULES_PARENT}/"}"
        is_single_segment "${child}" && return 0
        return 1
        ;;
    esac
  fi
  return 1
}

is_allowed_file_dest() {
  local dest="$1"
  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    if [ "${dest}" = "${GENERATED_SHARED_RULE}" ] || [ "${dest}" = "${AGY_SETTINGS_DST}" ]; then
      return 0
    fi
  fi
  if [ "${HARNESS_CODEX}" = true ]; then
    local pair entry
    for pair in "${COPY_PAIRS[@]}"; do
      if [ "${dest}" = "${pair#*|}" ]; then
        return 0
      fi
    done
    for entry in "${RETIRED_COPIES[@]}"; do
      if [ "${dest}" = "${entry%%|*}" ]; then
        return 0
      fi
    done
  fi
  return 1
}

is_allowed_staged_dest() {
  local dest="$1"
  local base parent
  base="$(basename "${dest}")"
  parent="$(dirname "${dest}")"
  case "${base}" in
    .*) ;;
    *) return 1 ;;
  esac
  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    if [ "${parent}" = "$(dirname "${GENERATED_SHARED_RULE}")" ] || [ "${parent}" = "${AGY_CLI_DIR}" ]; then
      return 0
    fi
  fi
  if [ "${HARNESS_CODEX}" = true ] && [ "${parent}" = "${CODEX_AGENTS_PARENT}" ]; then
    return 0
  fi
  return 1
}

is_allowed_rollback_dest() {
  local action="$1"
  local dest="$2"
  case "${action}" in
    CREATED_DIR)
      is_allowed_dir_dest "${dest}"
      ;;
    CREATED_SYMLINK)
      is_allowed_symlink_dest "${dest}"
      ;;
    GENERATED_FILE)
      is_allowed_file_dest "${dest}"
      ;;
    STAGED_FILE)
      is_allowed_staged_dest "${dest}"
      ;;
    BACKUP_MOVE)
      is_allowed_backup_dir_dest "${dest}" || is_allowed_symlink_dest "${dest}" || is_allowed_file_dest "${dest}"
      ;;
    TOML_MODIFIED)
      [ "${HARNESS_CODEX}" = true ] && [ "${dest}" = "${CODEX_HOME_DIR}/config.toml" ]
      ;;
    *)
      return 1
      ;;
  esac
}
