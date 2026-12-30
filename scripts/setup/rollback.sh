# shellcheck shell=bash
# shellcheck disable=SC2034,SC2154

publish_rollback_progress() {
  local destination="$1"
  local progress_temp
  shift
  progress_temp="$(mktemp -- "${destination}.XXXXXX")" || return 1
  if { [ "$#" -eq 0 ] || printf '%s\n' "$@" > "${progress_temp}"; } &&
     mv -T -- "${progress_temp}" "${destination}"; then
    return 0
  fi
  rm -f -- "${progress_temp}"
  echo "[ERROR] Failed to record rollback progress: ${destination}" >&2
  return 1
}

# The sidecar names one private sibling directory. Its inode is recorded before
# writing the payload so recovery can distinguish a replacement directory.
begin_staging() {
  local destination="$1" parent="${1%/*}" parent_id stage_dir stage_id
  stage_dir="${parent}/.agent-config-stage-${BACKUP_DIR##*/}"
  if [ -e "${stage_dir}" ] || [ -L "${stage_dir}" ]; then
    echo "[ERROR] Staging path already exists: ${stage_dir}" >&2
    return 1
  fi
  parent_id="$(stat -Lc '%d:%i' -- "${parent}")"
  printf '%s\t%s\t%s\n' "${destination}" "${parent_id}" pending > "${BACKUP_DIR}/stage.new"
  mv -T -- "${BACKUP_DIR}/stage.new" "${BACKUP_DIR}/stage"
  if ! mkdir -m 0700 -- "${stage_dir}"; then
    rm -- "${BACKUP_DIR}/stage"
    return 1
  fi
  stage_id="$(stat -c '%d:%i' -- "${stage_dir}")"
  printf '%s\t%s\t%s\n' "${destination}" "${parent_id}" "${stage_id}" > "${BACKUP_DIR}/stage.new"
  mv -T -- "${BACKUP_DIR}/stage.new" "${BACKUP_DIR}/stage"
  STAGED_TEMP="${stage_dir}/payload"
}

clean_staging() (
  local bdir="$1" destination parent_id stage_id stage_dir
  if [ ! -e "${bdir}/stage" ] && [ ! -L "${bdir}/stage" ]; then
    return 0
  fi
  local canon_bdir_parent
  canon_bdir_parent="$(readlink -m -- "${bdir%/*}" 2>/dev/null || true)"
  if [ "${canon_bdir_parent}" != "${USER_HOME_PATH}/.agent-config-backup" ] || [ ! -f "${bdir}/stage" ] || [ -L "${bdir}/stage" ]; then
    echo "[ERROR] Invalid staging record: ${bdir}/stage" >&2
    return 1
  fi
  IFS=$'\t' read -r destination parent_id stage_id < "${bdir}/stage" || return 1
  local allowed_stage=false
  if [ "${HARNESS_ANTIGRAVITY}" = true ] && { [ "${destination}" = "${GENERATED_SHARED_RULE}" ] || [ "${destination}" = "${AGY_SETTINGS_DST}" ]; }; then
    allowed_stage=true
  elif [ "${HARNESS_CODEX}" = true ] && [ "${destination}" = "${CODEX_AGENTS_PARENT}/reviewer.toml" ]; then
    allowed_stage=true
  fi
  if [ "${allowed_stage}" = false ]; then
    echo "[ERROR] Invalid staging destination: ${destination}" >&2
    return 1
  fi
  validate_managed_parent "${destination}" || return 1
  check_not_forbidden "${destination%/*}" "staging parent"
  cd -P -- "${destination%/*}" || return 1
  [ "$(stat -c '%d:%i' .)" = "${parent_id}" ] || return 1
  stage_dir=".agent-config-stage-${bdir##*/}"
  if [ -e "${stage_dir}" ] || [ -L "${stage_dir}" ]; then
    [ -d "${stage_dir}" ] && [ ! -L "${stage_dir}" ] || return 1
    if [ "${stage_id}" != pending ]; then
      (
        cd -P -- "${stage_dir}" || exit 1
        [ "$(stat -c '%d:%i' .)" = "${stage_id}" ] || exit 1
        rm -f -- payload
      ) || return 1
    fi
    rmdir -- "${stage_dir}" || return 1
  fi
  rm -- "${bdir}/stage"
)

run_rollback() {
  local bdir backup_root requested_dir
  requested_dir="$(realpath -ms -- "$1")" || return 1
  backup_root="${USER_HOME_PATH}/.agent-config-backup"
  bdir="$(readlink -e -- "${requested_dir}")" || return 1
  if [[ "${bdir%/*}" != "${backup_root}" || "${bdir##*/}" != setup-* || -L "${requested_dir}" ]]; then
    echo "[ERROR] Refusing rollback outside the managed backup directory: $1" >&2
    return 1
  fi

  acquire_setup_lock
  local control
  for control in manifest.tsv active_harnesses codex_home .rollback-done .rolled-back; do
    control="${bdir}/${control}"
    if [[ -L "${control}" || ( -e "${control}" && ( ! -f "${control}" || ! -O "${control}" ) ) ]]; then
      echo "[ERROR] Unsafe rollback control file: ${control}" >&2
      return 1
    fi
    if [[ -f "${control}" && "$(stat -c '%h' -- "${control}")" != 1 ]]; then
      echo "[ERROR] Refusing multiply linked rollback control file: ${control}" >&2
      return 1
    fi
  done
  local manifest="${bdir}/manifest.tsv"
  if [ ! -f "${manifest}" ]; then
    echo "[ERROR] Rollback manifest not found: ${manifest}" >&2
    return 1
  fi
  if [ -f "${bdir}/.rolled-back" ]; then
    echo "[ROLLBACK] Already rolled back: ${bdir}"
    return 0
  fi

  if [ -f "${bdir}/active_harnesses" ]; then
    local saved_harnesses
    IFS= read -r saved_harnesses < "${bdir}/active_harnesses" || return 1
    parse_harness_list "${saved_harnesses}" "${bdir}/active_harnesses" || return 1
  else
    # Historical transactions predate per-harness lifecycle tracking (AGY + Codex, Claude forbidden).
    HARNESS_ANTIGRAVITY=true
    HARNESS_CODEX=true
    HARNESS_CLAUDE=false
    RESOLVED_HARNESSES="antigravity codex"
  fi

  if [ "${HARNESS_CODEX}" = true ]; then
    if [ -f "${bdir}/codex_home" ]; then
      local saved_codex_home
      IFS= read -r saved_codex_home < "${bdir}/codex_home" || return 1
      if [[ "$(readlink -m -- "${saved_codex_home}")" != "${saved_codex_home}" ]]; then
        echo "[ERROR] Saved CODEX_HOME path changed: ${saved_codex_home}" >&2
        return 1
      fi
      validate_codex_home "${saved_codex_home}" || return 1
      init_managed_paths "${saved_codex_home}"
    else
      # Historical transactions predate support for overriding CODEX_HOME.
      init_managed_paths "${USER_HOME_PATH}/.codex"
    fi
  else
    init_managed_paths "${USER_HOME_PATH}/.codex"
  fi

  local -a all_lines=()
  mapfile -t all_lines < "${manifest}"
  if [ "${#all_lines[@]}" -lt 1 ] || [[ "${all_lines[0]}" != ACTION$'\t'* ]]; then
    echo "[ERROR] Invalid or unreadable rollback manifest: ${manifest}" >&2
    return 1
  fi
  local -a manifest_rows=("${all_lines[@]:1}")

  local done_file="${bdir}/.rollback-done"
  local -A done_rows=()
  if [ -f "${done_file}" ]; then
    local done_id
    while IFS= read -r done_id; do
      [ -n "${done_id}" ] && done_rows["${done_id}"]=1
    done < "${done_file}"
  fi

  local action dest backup_or_src extra canon_backup_dir row
  for row in "${manifest_rows[@]}"; do
    IFS=$'\t' read -r action dest backup_or_src extra <<< "${row}"
    case "${action}" in
      CREATED_SYMLINK|GENERATED_FILE|STAGED_FILE|CREATED_DIR|BACKUP_MOVE|TOML_MODIFIED) ;;
      *)
        echo "[ERROR] Unknown rollback action in manifest: ${action}" >&2
        return 1
        ;;
    esac
    if [ -z "${dest}" ] || ! is_allowed_rollback_dest "${action}" "${dest}"; then
      echo "[ERROR] Disallowed rollback destination for ${action} in manifest: ${dest}" >&2
      return 1
    fi
    validate_managed_parent "${dest}" || return 1
    if [ "${action}" = "BACKUP_MOVE" ]; then
      if [ -z "${backup_or_src}" ]; then
        echo "[ERROR] Missing backup path for BACKUP_MOVE in manifest." >&2
        return 1
      fi
      canon_backup_dir="$(readlink -m "$(dirname "${backup_or_src}")" 2>/dev/null || true)"
      if [ -z "${canon_backup_dir}" ] || [ "${canon_backup_dir}" != "${bdir}/items" ]; then
        echo "[ERROR] Backup path must reside directly inside ${bdir}/items: ${backup_or_src}" >&2
        return 1
      fi
    fi
  done

  clean_staging "${bdir}" || { echo "[ERROR] Could not clean staging directory for ${bdir}" >&2; return 1; }

  echo "[ROLLBACK] Reversing mutations from ${bdir}..."
  local rollback_errors=0 deferred_restores=0
  local idx row_id row_errors_before row_completed
  for (( idx=${#manifest_rows[@]} - 1; idx >= 0; idx-- )); do
    row_id=$((idx + 1))
    if [ -n "${done_rows[${row_id}]+isset}" ]; then
      continue
    fi
    row_errors_before="${rollback_errors}"
    row_completed=true
    IFS=$'\t' read -r action dest backup_or_src extra <<< "${manifest_rows[${idx}]}"

    validate_managed_parent "${dest}" || return 1
    case "${action}" in
      CREATED_SYMLINK)
        if [ -L "${dest}" ]; then
          local cur_target
          cur_target="$(readlink "${dest}" || true)"
          if [ "${cur_target}" = "${backup_or_src}" ]; then
            if rm -f "${dest}"; then
              echo "[ROLLBACK] Removed symlink: ${dest}"
            else
              echo "[ERROR] Failed to remove symlink: ${dest}" >&2
              rollback_errors=$((rollback_errors + 1))
            fi
          else
            echo "[ROLLBACK] Preserving modified symlink: ${dest}" >&2
          fi
        fi
        ;;
      GENERATED_FILE)
        if [ -f "${dest}" ] && [ ! -L "${dest}" ]; then
          if [[ "${extra}" == sha256:*:mode:* ]]; then
            local rest expected_hash expected_mode actual_hash actual_mode
            rest="${extra#sha256:}"
            expected_hash="${rest%%:mode:*}"
            expected_mode="${rest#*:mode:}"
            actual_hash="$(sha256sum "${dest}" | awk '{print $1}')"
            actual_mode="$(stat -c '%a' "${dest}")"
            if [ "${actual_hash}" = "${expected_hash}" ] && [ "${actual_mode}" = "${expected_mode}" ]; then
              if rm -f "${dest}"; then
                echo "[ROLLBACK] Removed generated file: ${dest}"
              else
                echo "[ERROR] Failed to remove generated file: ${dest}" >&2
                rollback_errors=$((rollback_errors + 1))
              fi
            else
              echo "[ROLLBACK] Preserving modified file: ${dest}" >&2
            fi
          elif [[ "${extra}" == sha256:* ]]; then
            local expected_hash actual_hash
            expected_hash="${extra#sha256:}"
            actual_hash="$(sha256sum "${dest}" | awk '{print $1}')"
            if [ "${actual_hash}" = "${expected_hash}" ]; then
              if rm -f "${dest}"; then
                echo "[ROLLBACK] Removed generated file: ${dest}"
              else
                echo "[ERROR] Failed to remove generated file: ${dest}" >&2
                rollback_errors=$((rollback_errors + 1))
              fi
            else
              echo "[ROLLBACK] Preserving modified file: ${dest}" >&2
            fi
          else
            echo "[ROLLBACK] Preserving legacy file without install-time checksum: ${dest} (source: ${backup_or_src})" >&2
          fi
        fi
        ;;
      STAGED_FILE)
        if [ -f "${dest}" ] && [ ! -L "${dest}" ]; then
          if rm -f "${dest}"; then
            echo "[ROLLBACK] Removed orphaned staging file: ${dest}"
          else
            echo "[ERROR] Failed to remove staging file: ${dest}" >&2
            rollback_errors=$((rollback_errors + 1))
          fi
        fi
        ;;
      CREATED_DIR)
        if [ -d "${dest}" ] && [ ! -L "${dest}" ]; then
          if [ -n "$(find "${dest}" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]; then
            echo "[ROLLBACK] Preserving non-empty dir: ${dest}"
            # A later retry may remove the last child and need to restore this parent.
            row_completed=false
          elif rmdir "${dest}"; then
            echo "[ROLLBACK] Removed created dir: ${dest}"
          else
            echo "[ERROR] Failed to remove created dir: ${dest}" >&2
            rollback_errors=$((rollback_errors + 1))
          fi
        fi
        ;;
      BACKUP_MOVE)
        if [ -e "${backup_or_src}" ] || [ -L "${backup_or_src}" ]; then
          if [ -e "${dest}" ] || [ -L "${dest}" ]; then
            echo "[ROLLBACK] Preserving existing destination instead of overwriting: ${dest} (backup kept at ${backup_or_src})" >&2
            row_completed=false
            deferred_restores=$((deferred_restores + 1))
          else
            if mkdir -p "$(dirname "${dest}")" && mv -T "${backup_or_src}" "${dest}"; then
              echo "[ROLLBACK] Restored: ${backup_or_src} -> ${dest}"
            else
              echo "[ERROR] Failed to restore ${backup_or_src} -> ${dest}" >&2
              rollback_errors=$((rollback_errors + 1))
            fi
          fi
        elif [ ! -e "${dest}" ] && [ ! -L "${dest}" ]; then
          echo "[ERROR] Both the original backup and destination are missing: ${backup_or_src}, ${dest}" >&2
          rollback_errors=$((rollback_errors + 1))
        fi
        ;;
      TOML_MODIFIED)
        # Older installers recorded no post-install identity for the config.
        printf '[ROLLBACK] Preserving current Codex config. Previous copy: %s\n' "${backup_or_src}" >&2
        ;;
    esac

    if [ "${row_completed}" = true ] && [ "${rollback_errors}" -eq "${row_errors_before}" ]; then
      done_rows["${row_id}"]=1
      publish_rollback_progress "${done_file}" "${!done_rows[@]}" || return 1
    fi
  done

  if [ "${rollback_errors}" -gt 0 ] || [ "${deferred_restores}" -gt 0 ]; then
    echo "[ERROR] Rollback has ${rollback_errors} error(s) and ${deferred_restores} pending restore(s); retry after resolving." >&2
    return 1
  fi

  publish_rollback_progress "${bdir}/.rolled-back" || return 1
  echo "[ROLLBACK] Complete."
}

rollback_on_failure() {
  local rc="$1"
  trap - ERR INT TERM
  if [ "${ROLLBACK_TRIGGERED}" = false ]; then
    ROLLBACK_TRIGGERED=true
    echo "[ERROR] Setup interrupted or failed (exit ${rc}); triggering automatic rollback..." >&2
    # A Bash function used as an if condition suppresses errexit throughout recovery.
    set +e
    (set -e; run_rollback "${BACKUP_DIR}")
    local recovery_status=$?
    if [ "${recovery_status}" -ne 0 ]; then
      echo "[ERROR] Automatic rollback encountered errors; inspect ${BACKUP_DIR}" >&2
    fi
  fi
  exit "${rc}"
}

relocate_existing() {
  local target="$1"
  BACKUP_SEQ=$((BACKUP_SEQ + 1))
  local safe_name
  safe_name="$(basename "${target}")"
  local backup_dst="${ITEMS_DIR}/${BACKUP_SEQ}_${safe_name}"
  # Write journal entry before moving so interrupted moves remain recoverable.
  printf 'BACKUP_MOVE\t%s\t%s\trelocated\n' "${target}" "${backup_dst}" >> "${MANIFEST}"
  mv -T "${target}" "${backup_dst}"
  echo "[BACKUP] ${target} -> ${backup_dst}"
}
