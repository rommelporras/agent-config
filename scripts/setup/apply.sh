# shellcheck shell=bash
# shellcheck disable=SC2034,SC2154

run_apply() {
  STAMP="$(date +%Y%m%d-%H%M%S)"
  BACKUP_DIR="$(mktemp -d "${BACKUP_ROOT}/setup-${STAMP}-XXXXXX")"
  ITEMS_DIR="${BACKUP_DIR}/items"
  MANIFEST="${BACKUP_DIR}/manifest.tsv"
  mkdir -p "${ITEMS_DIR}"
  printf 'ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n' > "${MANIFEST}"
  printf '%s\n' "${RESOLVED_HARNESSES}" > "${BACKUP_DIR}/active_harnesses"
  if [ "${HARNESS_CODEX}" = true ]; then
    printf '%s\n' "${CODEX_HOME_DIR}" > "${BACKUP_DIR}/codex_home"
  fi

  {
    printf '#!/usr/bin/env bash\n'
    printf 'set -Eeuo pipefail\n'
    if [ "${HARNESS_CODEX}" = true ]; then
      printf 'export CODEX_HOME=%q\n' "${CODEX_HOME_DIR}"
    fi
    printf 'exec %q --rollback %q\n' "${REPO_ROOT}/setup.sh" "${BACKUP_DIR}"
  } > "${BACKUP_DIR}/rollback.sh"
  chmod +x "${BACKUP_DIR}/rollback.sh"

  ROLLBACK_TRIGGERED=false
  trap 'rollback_on_failure "$?"' ERR
  trap 'rollback_on_failure 130' INT
  trap 'rollback_on_failure 143' TERM
  BACKUP_SEQ=0

  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    if [ "${RULE_UP_TO_DATE}" = false ]; then
      if [ -e "${GENERATED_SHARED_RULE}" ] || [ -L "${GENERATED_SHARED_RULE}" ]; then
        relocate_existing "${GENERATED_SHARED_RULE}"
      fi
      begin_staging "${GENERATED_SHARED_RULE}"
      render_shared_rule > "${STAGED_TEMP}"
      chmod 0644 "${STAGED_TEMP}"
      rule_hash="$(sha256sum "${STAGED_TEMP}" | awk '{print $1}')"
      printf 'GENERATED_FILE\t%s\t%s\tsha256:%s:mode:644\n' "${GENERATED_SHARED_RULE}" "${SHARED_AGENTS}" "${rule_hash}" >> "${MANIFEST}"
      mv -T "${STAGED_TEMP}" "${GENERATED_SHARED_RULE}"
      clean_staging "${BACKUP_DIR}"
      echo "[GENERATE] ${GENERATED_SHARED_RULE}"
    fi

    if [ "${AGY_SETTINGS_STATUS}" = "NEEDS_SETTINGS_SYNC" ]; then
      if [ ! -d "${AGY_CLI_DIR}" ]; then
        printf 'CREATED_DIR\t%s\t\tagy-cli-dir\n' "${AGY_CLI_DIR}" >> "${MANIFEST}"
        mkdir -p "${AGY_CLI_DIR}"
        echo "[MKDIR] ${AGY_CLI_DIR}"
      fi
      existing_settings_src=""
      if [ -L "${AGY_SETTINGS_DST}" ]; then
        existing_settings_src="$(readlink -f -- "${AGY_SETTINGS_DST}" 2>/dev/null || true)"
        relocate_existing "${AGY_SETTINGS_DST}"
      elif [ -e "${AGY_SETTINGS_DST}" ]; then
        relocate_existing "${AGY_SETTINGS_DST}"
        existing_settings_src="${ITEMS_DIR}/${BACKUP_SEQ}_$(basename "${AGY_SETTINGS_DST}")"
      fi
      begin_staging "${AGY_SETTINGS_DST}"
      render_agy_settings "${existing_settings_src}" > "${STAGED_TEMP}"
      chmod 0600 "${STAGED_TEMP}"
      settings_hash="$(sha256sum "${STAGED_TEMP}" | awk '{print $1}')"
      printf 'GENERATED_FILE\t%s\t%s\tsha256:%s:mode:600\n' "${AGY_SETTINGS_DST}" "${AGY_SETTINGS_SRC}" "${settings_hash}" >> "${MANIFEST}"
      mv -T "${STAGED_TEMP}" "${AGY_SETTINGS_DST}"
      clean_staging "${BACKUP_DIR}"
      echo "[SYNC] ${AGY_SETTINGS_DST}"
    fi

    if [ "${SKILLS_PARENT_STATUS}" = "WRONG_SYMLINK" ]; then
      relocate_existing "${AGY_SKILLS_PARENT}"
    fi
    if [ ! -d "${HOME}/.gemini/config" ]; then
      printf 'CREATED_DIR\t%s\t\tparent\n' "${HOME}/.gemini/config" >> "${MANIFEST}"
      mkdir -p "${HOME}/.gemini/config"
    fi
    if [ ! -d "${AGY_SKILLS_PARENT}" ]; then
      printf 'CREATED_DIR\t%s\t\tskills-parent\n' "${AGY_SKILLS_PARENT}" >> "${MANIFEST}"
      mkdir -p "${AGY_SKILLS_PARENT}"
      echo "[MKDIR] ${AGY_SKILLS_PARENT}"
    fi
  fi

  if [ "${HARNESS_CODEX}" = true ]; then
    for pdir in "${CODEX_HOME_DIR}" "${HOME}/.agents/skills"; do
      if [ ! -d "${pdir}" ]; then
        printf 'CREATED_DIR\t%s\t\tparent\n' "${pdir}" >> "${MANIFEST}"
        mkdir -p "${pdir}"
      fi
    done

    if [ "${AGENTS_PARENT_STATUS}" = "WRONG_SYMLINK" ]; then
      relocate_existing "${CODEX_AGENTS_PARENT}"
    fi
    if [ ! -d "${CODEX_AGENTS_PARENT}" ]; then
      printf 'CREATED_DIR\t%s\t\tagents-parent\n' "${CODEX_AGENTS_PARENT}" >> "${MANIFEST}"
      mkdir -p "${CODEX_AGENTS_PARENT}"
      echo "[MKDIR] ${CODEX_AGENTS_PARENT}"
    fi
  fi

  if [ "${HARNESS_CLAUDE}" = true ]; then
    if [ ! -d "${CLAUDE_ROOT}" ]; then
      printf 'CREATED_DIR\t%s\t\tclaude-root\n' "${CLAUDE_ROOT}" >> "${MANIFEST}"
      mkdir -p "${CLAUDE_ROOT}"
      echo "[MKDIR] ${CLAUDE_ROOT}"
    fi
    if [ "${CLAUDE_SKILLS_PARENT_STATUS}" = "WRONG_SYMLINK" ]; then
      relocate_existing "${CLAUDE_SKILLS_PARENT}"
    fi
    if [ ! -d "${CLAUDE_SKILLS_PARENT}" ]; then
      printf 'CREATED_DIR\t%s\t\tclaude-skills-parent\n' "${CLAUDE_SKILLS_PARENT}" >> "${MANIFEST}"
      mkdir -p "${CLAUDE_SKILLS_PARENT}"
      echo "[MKDIR] ${CLAUDE_SKILLS_PARENT}"
    fi
    if [ "${CLAUDE_RULES_PARENT_STATUS}" = "WRONG_SYMLINK" ]; then
      relocate_existing "${CLAUDE_RULES_PARENT}"
    fi
    if [ ! -d "${CLAUDE_RULES_PARENT}" ]; then
      printf 'CREATED_DIR\t%s\t\tclaude-rules-parent\n' "${CLAUDE_RULES_PARENT}" >> "${MANIFEST}"
      mkdir -p "${CLAUDE_RULES_PARENT}"
      echo "[MKDIR] ${CLAUDE_RULES_PARENT}"
    fi
  fi

  for pair in "${SYMLINK_PAIRS[@]}"; do
    src="${pair%%|*}"
    dst="${pair#*|}"
    status="$(classify_symlink_dest "${src}" "${dst}")"
    if [ "${status}" = "OK_SYMLINK" ]; then
      continue
    fi
    if [ -e "${dst}" ] || [ -L "${dst}" ]; then
      relocate_existing "${dst}"
    fi
    printf 'CREATED_SYMLINK\t%s\t%s\tlinked\n' "${dst}" "${src}" >> "${MANIFEST}"
    ln -s "${src}" "${dst}"
    echo "[LINK] ${dst} -> ${src}"
  done

  for pair in "${COPY_PAIRS[@]}"; do
    src="${pair%%|*}"
    dst="${pair#*|}"
    status="$(classify_copy_dest "${src}" "${dst}")"
    if [ "${status}" = "OK_FILE" ]; then
      continue
    fi
    if [ -e "${dst}" ] || [ -L "${dst}" ]; then
      relocate_existing "${dst}"
    fi
    begin_staging "${dst}"
    install -m 0644 "${src}" "${STAGED_TEMP}"
    copy_hash="$(sha256sum "${STAGED_TEMP}" | awk '{print $1}')"
    printf 'GENERATED_FILE\t%s\t%s\tsha256:%s:mode:644\n' "${dst}" "${src}" "${copy_hash}" >> "${MANIFEST}"
    mv -T "${STAGED_TEMP}" "${dst}"
    clean_staging "${BACKUP_DIR}"
    echo "[COPY] ${dst} <- ${src}"
  done

  for pair in "${RETIRED_SYMLINKS[@]}"; do
    expected_src="${pair%%|*}"
    dst="${pair#*|}"
    if [ -L "${dst}" ] && [ "$(readlink "${dst}" || true)" = "${expected_src}" ]; then
      relocate_existing "${dst}"
    fi
  done

  for entry in "${RETIRED_COPIES[@]}"; do
    dst="${entry%%|*}"
    expected_hash="${entry#*|}"
    if [ -f "${dst}" ] && [ ! -L "${dst}" ]; then
      actual_hash="$(sha256sum "${dst}" | awk '{print $1}')"
      if [ "${actual_hash}" = "${expected_hash}" ] && [ "$(stat -c '%a' "${dst}")" = 644 ]; then
        relocate_existing "${dst}"
      fi
    fi
  done

  trap - ERR INT TERM
  echo "[DONE] Setup complete. Backup & rollback manifest: ${BACKUP_DIR}"
}
