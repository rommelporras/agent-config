# shellcheck shell=bash
# shellcheck disable=SC2034,SC2154

run_preflight() {
  echo "[HARNESSES] Active: ${RESOLVED_HARNESSES}"
  echo "[PREFLIGHT] Validating sources and canonical paths..."

  if [ ! -f "${SHARED_AGENTS}" ]; then
    echo "[ABORT] Missing required file: ${SHARED_AGENTS}" >&2
    exit 1
  fi
  check_not_forbidden "${SHARED_AGENTS}" "source"

  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    # Managed parent symlinks are relocated as leaves. Their own ancestors must be stable.
    for dest in "${AGY_SKILLS_PARENT}" "${HOME}/.gemini/config/agents" "${GENERATED_SHARED_RULE}"; do
      validate_managed_parent "${dest}"
    done
    if [ ! -f "${WORKFLOW_RULE}" ]; then
      echo "[ABORT] Missing required file: ${WORKFLOW_RULE}" >&2
      exit 1
    fi
    check_not_forbidden "${WORKFLOW_RULE}" "source"
    check_not_claude_path "${WORKFLOW_RULE}" "source"
    for parent in "${HOME}/.gemini" "${HOME}/.gemini/config" "${AGY_SKILLS_PARENT}"; do
      check_not_forbidden "${parent}" "destination parent"
      check_not_claude_path "${parent}" "destination parent"
    done
  fi

  if [ "${HARNESS_CODEX}" = true ]; then
    validate_codex_home "${CODEX_HOME_DIR}"
    for dest in "${CODEX_AGENTS_PARENT}" "${HOME}/.agents/skills/SKILL.md" "${CODEX_HOME_DIR}/AGENTS.md"; do
      validate_managed_parent "${dest}"
    done
    if [ "${CODEX_HOME_DIR}" != "${USER_HOME_PATH}" ] && [[ "${CODEX_HOME_DIR}" != "${USER_HOME_PATH}/"* ]]; then
      echo "[ABORT] CODEX_HOME must reside inside HOME (${USER_HOME_PATH}): ${CODEX_HOME_DIR}" >&2
      exit 1
    fi
    for parent in "${CODEX_HOME_DIR}" "${CODEX_AGENTS_PARENT}" "${HOME}/.agents" "${HOME}/.agents/skills"; do
      check_not_forbidden "${parent}" "destination parent"
      check_not_claude_path "${parent}" "destination parent"
    done
  fi

  CLAUDE_ROOT_STATUS="SKIP"
  CLAUDE_SKILLS_PARENT_STATUS="SKIP"
  CLAUDE_RULES_PARENT_STATUS="SKIP"
  if [ "${HARNESS_CLAUDE}" = true ]; then
    check_not_forbidden "${CLAUDE_ROOT}" "Claude home"
    validate_managed_parent "${CLAUDE_ROOT}"
    CLAUDE_ROOT_STATUS="$(classify_dir_parent "${CLAUDE_ROOT}")"
  fi

  for pair in "${SYMLINK_PAIRS[@]}"; do
    src="${pair%%|*}"
    if [ ! -e "${src}" ]; then
      echo "[ABORT] Missing required source: ${src}" >&2
      exit 1
    fi
    case "${src}" in
      "${REPO_ROOT}/codex/skills/"*|"${REPO_ROOT}/shared/skills/"*|"${REPO_ROOT}/antigravity/skills/"*|"${REPO_ROOT}/claude/skills/"*)
        if [ ! -d "${src}" ] || [ ! -f "${src}/SKILL.md" ]; then
          echo "[ABORT] Invalid skill directory (missing SKILL.md): ${src}" >&2
          exit 1
        fi
        ;;
      "${REPO_ROOT}/claude/hooks"|"${REPO_ROOT}/claude/agents"|"${REPO_ROOT}/claude/output-styles")
        if [ ! -d "${src}" ]; then
          echo "[ABORT] Expected directory source for Claude symlink: ${src}" >&2
          exit 1
        fi
        ;;
      "${REPO_ROOT}/claude/CLAUDE.md"|"${REPO_ROOT}/claude/settings.json"|"${REPO_ROOT}/claude/statusline-command.sh"|"${REPO_ROOT}/claude/rules/"*)
        if [ ! -f "${src}" ]; then
          echo "[ABORT] Expected file source for Claude symlink: ${src}" >&2
          exit 1
        fi
        ;;
    esac
    check_not_forbidden "${src}" "source"
  done

  for pair in "${COPY_PAIRS[@]}"; do
    src="${pair%%|*}"
    if [ ! -f "${src}" ] || [ -L "${src}" ]; then
      echo "[ABORT] Expected regular file source for copy: ${src}" >&2
      exit 1
    fi
    check_not_forbidden "${src}" "source"
  done

  if [ "${DRY_RUN}" = false ] && [ "${CHECK_ONLY}" = false ]; then
    acquire_setup_lock
  fi

  CONFLICTS=0
  NEEDS_WORK=0

  SKILLS_PARENT_STATUS="SKIP"
  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    SKILLS_PARENT_STATUS="$(classify_dir_parent "${AGY_SKILLS_PARENT}")"
    printf '  %-52s : %s\n' "${AGY_SKILLS_PARENT} (parent dir)" "${SKILLS_PARENT_STATUS}"
    if [ "${SKILLS_PARENT_STATUS}" = "REAL_FILE" ]; then
      echo "[CONFLICT] ${AGY_SKILLS_PARENT} is a regular file." >&2
      CONFLICTS=$((CONFLICTS + 1))
    elif [ "${SKILLS_PARENT_STATUS}" != "OK_DIR" ]; then
      NEEDS_WORK=$((NEEDS_WORK + 1))
    fi
  fi

  AGENTS_PARENT_STATUS="SKIP"
  if [ "${HARNESS_CODEX}" = true ]; then
    AGENTS_PARENT_STATUS="$(classify_dir_parent "${CODEX_AGENTS_PARENT}")"
    printf '  %-52s : %s\n' "${CODEX_AGENTS_PARENT} (parent dir)" "${AGENTS_PARENT_STATUS}"
    if [ "${AGENTS_PARENT_STATUS}" = "REAL_FILE" ]; then
      echo "[CONFLICT] ${CODEX_AGENTS_PARENT} is a regular file." >&2
      CONFLICTS=$((CONFLICTS + 1))
    elif [ "${AGENTS_PARENT_STATUS}" != "OK_DIR" ]; then
      NEEDS_WORK=$((NEEDS_WORK + 1))
    fi
  fi

  if [ "${HARNESS_CLAUDE}" = true ]; then
    printf '  %-52s : %s\n' "${CLAUDE_ROOT} (Claude root dir)" "${CLAUDE_ROOT_STATUS}"
    if [ "${CLAUDE_ROOT_STATUS}" = "WRONG_SYMLINK" ] || [ "${CLAUDE_ROOT_STATUS}" = "REAL_FILE" ]; then
      echo "[CONFLICT] ${CLAUDE_ROOT} must be a real directory or missing (cannot be symlink or file)." >&2
      CONFLICTS=$((CONFLICTS + 1))
    else
      if [ "${CLAUDE_ROOT_STATUS}" = "MISSING" ]; then
        NEEDS_WORK=$((NEEDS_WORK + 1))
      fi
      validate_managed_parent "${CLAUDE_SKILLS_PARENT}"
      validate_managed_parent "${CLAUDE_RULES_PARENT}"
      check_not_forbidden "${CLAUDE_SKILLS_PARENT}" "destination parent"
      check_not_forbidden "${CLAUDE_RULES_PARENT}" "destination parent"

      CLAUDE_SKILLS_PARENT_STATUS="$(classify_dir_parent "${CLAUDE_SKILLS_PARENT}")"
      printf '  %-52s : %s\n' "${CLAUDE_SKILLS_PARENT} (parent dir)" "${CLAUDE_SKILLS_PARENT_STATUS}"
      if [ "${CLAUDE_SKILLS_PARENT_STATUS}" = "REAL_FILE" ]; then
        echo "[CONFLICT] ${CLAUDE_SKILLS_PARENT} is a regular file." >&2
        CONFLICTS=$((CONFLICTS + 1))
      elif [ "${CLAUDE_SKILLS_PARENT_STATUS}" != "OK_DIR" ]; then
        NEEDS_WORK=$((NEEDS_WORK + 1))
      fi

      CLAUDE_RULES_PARENT_STATUS="$(classify_dir_parent "${CLAUDE_RULES_PARENT}")"
      printf '  %-52s : %s\n' "${CLAUDE_RULES_PARENT} (parent dir)" "${CLAUDE_RULES_PARENT_STATUS}"
      if [ "${CLAUDE_RULES_PARENT_STATUS}" = "REAL_FILE" ]; then
        echo "[CONFLICT] ${CLAUDE_RULES_PARENT} is a regular file." >&2
        CONFLICTS=$((CONFLICTS + 1))
      elif [ "${CLAUDE_RULES_PARENT_STATUS}" != "OK_DIR" ]; then
        NEEDS_WORK=$((NEEDS_WORK + 1))
      fi
    fi
  fi

  for pair in "${SYMLINK_PAIRS[@]}"; do
    src="${pair%%|*}"
    dst="${pair#*|}"
    if [ "${SKILLS_PARENT_STATUS}" = "WRONG_SYMLINK" ] && [[ "${dst}" == "${AGY_SKILLS_PARENT}/"* ]]; then
      status="PENDING_PARENT_DIR"
    elif { [ "${CLAUDE_ROOT_STATUS}" = "WRONG_SYMLINK" ] || [ "${CLAUDE_ROOT_STATUS}" = "REAL_FILE" ]; } && [[ "${dst}" == "${CLAUDE_ROOT}/"* ]]; then
      status="BLOCKED_CLAUDE_ROOT"
    elif [ "${CLAUDE_SKILLS_PARENT_STATUS}" = "WRONG_SYMLINK" ] && [[ "${dst}" == "${CLAUDE_SKILLS_PARENT}/"* ]]; then
      status="PENDING_PARENT_DIR"
    elif [ "${CLAUDE_RULES_PARENT_STATUS}" = "WRONG_SYMLINK" ] && [[ "${dst}" == "${CLAUDE_RULES_PARENT}/"* ]]; then
      status="PENDING_PARENT_DIR"
    else
      status="$(classify_symlink_dest "${src}" "${dst}")"
    fi
    printf '  %-52s : %s\n' "${dst}" "${status}"

    case "${status}" in
      OK_SYMLINK|BLOCKED_CLAUDE_ROOT) ;;
      REAL_DIR)
        echo "[CONFLICT] Unexpected real directory at symlink destination: ${dst}" >&2
        CONFLICTS=$((CONFLICTS + 1))
        ;;
      *)
        NEEDS_WORK=$((NEEDS_WORK + 1))
        ;;
    esac
  done

  for pair in "${COPY_PAIRS[@]}"; do
    src="${pair%%|*}"
    dst="${pair#*|}"
    if [ "${AGENTS_PARENT_STATUS}" = "WRONG_SYMLINK" ] && [[ "${dst}" == "${CODEX_AGENTS_PARENT}/"* ]]; then
      status="PENDING_PARENT_DIR"
    else
      status="$(classify_copy_dest "${src}" "${dst}")"
    fi
    printf '  %-52s : %s\n' "${dst}" "${status}"

    case "${status}" in
      OK_FILE) ;;
      REAL_DIR)
        echo "[CONFLICT] Unexpected real directory at copy destination: ${dst}" >&2
        CONFLICTS=$((CONFLICTS + 1))
        ;;
      *)
        NEEDS_WORK=$((NEEDS_WORK + 1))
        ;;
    esac
  done

  for pair in "${RETIRED_SYMLINKS[@]}"; do
    expected_src="${pair%%|*}"
    dst="${pair#*|}"
    if [ -L "${dst}" ] && [ "$(readlink "${dst}" || true)" = "${expected_src}" ]; then
      printf '  %-52s : %s\n' "${dst}" "RETIRE_SYMLINK"
      NEEDS_WORK=$((NEEDS_WORK + 1))
    fi
  done

  for entry in "${RETIRED_COPIES[@]}"; do
    dst="${entry%%|*}"
    expected_hash="${entry#*|}"
    if [ -f "${dst}" ] && [ ! -L "${dst}" ]; then
      actual_hash="$(sha256sum "${dst}" | awk '{print $1}')"
      if [ "${actual_hash}" = "${expected_hash}" ] && [ "$(stat -c '%a' "${dst}")" = 644 ]; then
        printf '  %-52s : %s\n' "${dst}" "RETIRE_FILE"
        NEEDS_WORK=$((NEEDS_WORK + 1))
      else
        printf '  %-52s : %s\n' "${dst}" "PRESERVE_CUSTOM"
      fi
    fi
  done

  RULE_UP_TO_DATE=true
  AGY_SETTINGS_STATUS="SKIP"
  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    RULE_UP_TO_DATE=false
    if [ -f "${GENERATED_SHARED_RULE}" ] && [ ! -L "${GENERATED_SHARED_RULE}" ]; then
      if cmp -s <(render_shared_rule) "${GENERATED_SHARED_RULE}"; then
        RULE_UP_TO_DATE=true
      fi
    fi
    if [ "${RULE_UP_TO_DATE}" = false ]; then
      echo "  ${GENERATED_SHARED_RULE} : NEEDS_GENERATION"
      NEEDS_WORK=$((NEEDS_WORK + 1))
    else
      echo "  ${GENERATED_SHARED_RULE} : UP_TO_DATE"
    fi

    if [ -e "${AGY_SETTINGS_SRC}" ] || [ -L "${AGY_SETTINGS_SRC}" ]; then
      if [ ! -f "${AGY_SETTINGS_SRC}" ] || [ -L "${AGY_SETTINGS_SRC}" ]; then
        echo "[ABORT] Expected regular file for Antigravity settings template: ${AGY_SETTINGS_SRC}" >&2
        exit 1
      fi
      check_not_forbidden "${AGY_SETTINGS_SRC}" "source"
      check_not_claude_path "${AGY_SETTINGS_SRC}" "source"
      validate_managed_parent "${AGY_SETTINGS_DST}"
      check_not_forbidden "${AGY_CLI_DIR}" "destination parent"
      check_not_claude_path "${AGY_CLI_DIR}" "destination parent"
      AGY_CLI_PARENT_STATUS="$(classify_dir_parent "${AGY_CLI_DIR}")"
      if [ "${AGY_CLI_PARENT_STATUS}" = "REAL_FILE" ]; then
        printf '  %-52s : %s\n' "${AGY_CLI_DIR} (parent dir)" "${AGY_CLI_PARENT_STATUS}"
        echo "[CONFLICT] ${AGY_CLI_DIR} is a regular file." >&2
        CONFLICTS=$((CONFLICTS + 1))
      else
        AGY_SETTINGS_STATUS="$(classify_agy_settings)"
        printf '  %-52s : %s\n' "${AGY_SETTINGS_DST}" "${AGY_SETTINGS_STATUS}"
        case "${AGY_SETTINGS_STATUS}" in
          OK_SETTINGS|SKIP) ;;
          REAL_DIR|REAL_NON_FILE)
            echo "[CONFLICT] Unexpected non-file at settings destination: ${AGY_SETTINGS_DST}" >&2
            CONFLICTS=$((CONFLICTS + 1))
            ;;
          *)
            NEEDS_WORK=$((NEEDS_WORK + 1))
            ;;
        esac
      fi
    fi
  fi

  if [ "${CONFLICTS}" -gt 0 ]; then
    echo "[ABORT] ${CONFLICTS} conflict(s) detected during preflight. No changes made." >&2
    exit 1
  fi

  if [ "${NEEDS_WORK}" -eq 0 ]; then
    echo "[OK] Already converged; nothing to do (0 backups created, 0 mutations)."
    exit 0
  fi

  if [ "${CHECK_ONLY}" = true ]; then
    echo "[DRIFT] ${NEEDS_WORK} item(s) out of sync. Run ./setup.sh to converge." >&2
    exit 2
  fi

  if [ "${DRY_RUN}" = true ]; then
    echo "[DRY-RUN] Preflight passed (${NEEDS_WORK} item(s) to update). Exiting without changes."
    exit 0
  fi
}
