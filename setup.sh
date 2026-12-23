#!/usr/bin/env bash
set -Eeuo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
DRY_RUN=false
CHECK_ONLY=false
ROLLBACK_DIR=""

usage() {
  cat << 'EOF'
Usage: ./setup.sh [OPTIONS]

Idempotently link Antigravity and Codex configurations from agent-config
with preflight validation, backup manifest, and automatic/manual rollback.
Codex owns project trust and config.toml. Choose project trust in Codex.
Honors CODEX_HOME (default: ~/.codex) for Codex-owned files; skills stay in ~/.agents/skills.

Options:
  -n, --dry-run             Show preflight classification and planned actions only
  -c, --check               Check convergence/drift without modifying disk (exit 2 on drift)
      --rollback <dir>      Restore state from a setup backup directory
  -h, --help                Show this help message and exit
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    -n|--dry-run)
      DRY_RUN=true
      shift
      ;;
    -c|--check)
      CHECK_ONLY=true
      shift
      ;;
    --rollback)
      if [ -z "${2:-}" ]; then
        echo "[ERROR] --rollback requires a backup directory path." >&2
        exit 1
      fi
      ROLLBACK_DIR="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [ -n "${ROLLBACK_DIR}" ] && { [ "${DRY_RUN}" = true ] || [ "${CHECK_ONLY}" = true ]; }; then
  echo "[ERROR] --rollback cannot be combined with --dry-run or --check." >&2
  exit 1
fi
if [ "${DRY_RUN}" = true ] && [ "${CHECK_ONLY}" = true ]; then
  echo "[ERROR] --dry-run cannot be combined with --check." >&2
  exit 1
fi

SHARED_AGENTS="${REPO_ROOT}/shared/AGENTS.md"
GENERATED_SHARED_RULE="${REPO_ROOT}/antigravity/.agents/rules/shared-standards.md"
WORKFLOW_RULE="${REPO_ROOT}/antigravity/.agents/rules/antigravity-workflow.md"
AGY_SKILLS_PARENT="${HOME}/.gemini/config/skills"
AGY_CLI_DIR="${HOME}/.gemini/antigravity-cli"
AGY_SETTINGS_SRC="${REPO_ROOT}/antigravity/settings/settings.json"
AGY_SETTINGS_DST="${AGY_CLI_DIR}/settings.json"
BACKUP_ROOT="${HOME}/.agent-config-backup"
LOCK_HELD=false
STAGED_TEMP=""

USER_HOME_PATH="$(readlink -m "${HOME}")"
check_not_forbidden() {
  local p="$1"
  local label="$2"
  local rp
  rp="$(readlink -m "$p" 2>/dev/null || true)"
  case "${rp}" in
    "${USER_HOME_PATH}/.claude"|"${USER_HOME_PATH}/.claude/"*|"${USER_HOME_PATH}/.kiro"|"${USER_HOME_PATH}/.kiro/"*)
      echo "[ABORT] Canonical path for ${label} (${p}) resolves inside forbidden path: ${rp}" >&2
      exit 1
      ;;
  esac
  if [ -n "${AGENT_CONFIG_FORBIDDEN_PATHS:-}" ]; then
    local extra_item extra_rp
    local IFS=':'
    for extra_item in ${AGENT_CONFIG_FORBIDDEN_PATHS}; do
      [ -n "${extra_item}" ] || continue
      extra_rp="$(readlink -m "${extra_item}" 2>/dev/null || true)"
      if [ -n "${extra_rp}" ] && { [ "${rp}" = "${extra_rp}" ] || [[ "${rp}" == "${extra_rp}/"* ]]; }; then
        echo "[ABORT] Canonical path for ${label} (${p}) resolves inside forbidden path: ${rp}" >&2
        exit 1
      fi
    done
  fi
}

CODEX_HOME_DIR=""
CODEX_AGENTS_PARENT=""
SYMLINK_PAIRS=()
COPY_PAIRS=()
RETIRED_SYMLINKS=()
RETIRED_COPIES=()

init_managed_paths() {
  local codex_home="$1"
  CODEX_HOME_DIR="${codex_home}"
  CODEX_AGENTS_PARENT="${CODEX_HOME_DIR}/agents"

  SYMLINK_PAIRS=(
    "${REPO_ROOT}/antigravity/.agents/agents|${HOME}/.gemini/config/agents"
    "${REPO_ROOT}/antigravity/.agents/rules|${HOME}/.gemini/config/rules"
    "${REPO_ROOT}/antigravity/skills/commit|${AGY_SKILLS_PARENT}/commit"
    "${REPO_ROOT}/antigravity/skills/design-spec|${AGY_SKILLS_PARENT}/design-spec"
    "${REPO_ROOT}/antigravity/skills/milestone-signoff|${AGY_SKILLS_PARENT}/milestone-signoff"
    "${REPO_ROOT}/antigravity/skills/react-vite-ts|${AGY_SKILLS_PARENT}/react-vite-ts"
    "${REPO_ROOT}/antigravity/skills/retro|${AGY_SKILLS_PARENT}/retro"
    "${REPO_ROOT}/antigravity/skills/in-your-own-words|${AGY_SKILLS_PARENT}/in-your-own-words"
    "${REPO_ROOT}/shared/skills/checkpointed-code-audit|${AGY_SKILLS_PARENT}/checkpointed-code-audit"
    "${REPO_ROOT}/shared/skills/checkpointed-slice-executor|${AGY_SKILLS_PARENT}/checkpointed-slice-executor"
    "${REPO_ROOT}/shared/skills/go-systems-security|${AGY_SKILLS_PARENT}/go-systems-security"
    "${REPO_ROOT}/shared/skills/handoff|${AGY_SKILLS_PARENT}/handoff"
    "${REPO_ROOT}/shared/skills/no-comments|${AGY_SKILLS_PARENT}/no-comments"
    "${REPO_ROOT}/shared/skills/python-systems-sre|${AGY_SKILLS_PARENT}/python-systems-sre"
    "${REPO_ROOT}/shared/skills/ship|${AGY_SKILLS_PARENT}/ship"
    "${REPO_ROOT}/codex/AGENTS.md|${CODEX_HOME_DIR}/AGENTS.md"
    "${REPO_ROOT}/codex/skills/investigate-first|${HOME}/.agents/skills/investigate-first"
    "${REPO_ROOT}/codex/skills/migration|${HOME}/.agents/skills/migration"
    "${REPO_ROOT}/codex/skills/safe-refactor|${HOME}/.agents/skills/safe-refactor"
    "${REPO_ROOT}/codex/skills/surgical-patch|${HOME}/.agents/skills/surgical-patch"
    "${REPO_ROOT}/codex/skills/spec-plan-critic|${HOME}/.agents/skills/spec-plan-critic"
    "${REPO_ROOT}/codex/skills/semantic-review-refactor|${HOME}/.agents/skills/semantic-review-refactor"
    "${REPO_ROOT}/shared/skills/checkpointed-code-audit|${HOME}/.agents/skills/checkpointed-code-audit"
    "${REPO_ROOT}/shared/skills/checkpointed-slice-executor|${HOME}/.agents/skills/checkpointed-slice-executor"
    "${REPO_ROOT}/shared/skills/go-systems-security|${HOME}/.agents/skills/go-systems-security"
    "${REPO_ROOT}/shared/skills/handoff|${HOME}/.agents/skills/handoff"
    "${REPO_ROOT}/shared/skills/no-comments|${HOME}/.agents/skills/no-comments"
    "${REPO_ROOT}/shared/skills/python-systems-sre|${HOME}/.agents/skills/python-systems-sre"
    "${REPO_ROOT}/shared/skills/ship|${HOME}/.agents/skills/ship"
  )

  # Codex >= 0.149 rejects symlinked role files in ~/.codex/agents/.
  COPY_PAIRS=(
    "${REPO_ROOT}/codex/agents/reviewer.toml|${CODEX_AGENTS_PARENT}/reviewer.toml"
  )

  RETIRED_SYMLINKS=(
    "${REPO_ROOT}/codex/skills/lean-build|${HOME}/.agents/skills/lean-build"
    "${REPO_ROOT}/codex/skills/verify-and-stop|${HOME}/.agents/skills/verify-and-stop"
  )

  RETIRED_COPIES=(
    "${CODEX_AGENTS_PARENT}/explorer.toml|c93f6345a00b403c9740123e2077a67c528ec9648ce41d63ff82cc16fab8d318"
    "${CODEX_AGENTS_PARENT}/quick-worker.toml|5d16737ce7468b5a33d1d0fe6f0380511dacdb4911768ebed1a6bb01e89d8f23"
  )
}

validate_codex_home() {
  local codex_home="$1"
  if [[ "${codex_home}" != "${USER_HOME_PATH}/"* ]]; then
    echo "[ERROR] CODEX_HOME must be inside HOME: ${codex_home}" >&2
    return 1
  fi
  check_not_forbidden "${codex_home}" "CODEX_HOME"
}

init_managed_paths "$(readlink -m "${CODEX_HOME:-${HOME}/.codex}")"

validate_managed_parent() {
  local dest="$1"
  local parent expected
  parent="$(dirname -- "${dest}")" || return 1
  case "${parent}" in
    "${HOME}") expected="${USER_HOME_PATH}" ;;
    "${HOME}/"*) expected="${USER_HOME_PATH}/${parent#"${HOME}/"}" ;;
    *) expected="${parent}" ;;
  esac
  check_not_forbidden "${parent}" "destination parent"
  if [[ "$(readlink -m -- "${parent}")" != "${expected}" ]]; then
    echo "[ERROR] Refusing redirected destination parent: ${parent}" >&2
    return 1
  fi
}

acquire_setup_lock() {
  if [ "${LOCK_HELD}" = true ]; then
    return 0
  fi
  check_not_forbidden "${BACKUP_ROOT}" "backup root"
  if [ -L "${BACKUP_ROOT}" ]; then
    echo "[ABORT] Refusing symlink at backup root: ${BACKUP_ROOT}" >&2
    exit 1
  fi
  if [ -e "${BACKUP_ROOT}" ] && [ ! -d "${BACKUP_ROOT}" ]; then
    echo "[ABORT] Backup root is not a directory: ${BACKUP_ROOT}" >&2
    exit 1
  fi
  mkdir -p "${BACKUP_ROOT}"
  if [ ! -d "${BACKUP_ROOT}" ] || [ -L "${BACKUP_ROOT}" ]; then
    echo "[ABORT] Invalid backup root directory: ${BACKUP_ROOT}" >&2
    exit 1
  fi
  exec 9<"${BACKUP_ROOT}"
  flock -x 9
  LOCK_HELD=true
}

is_allowed_dir_dest() {
  local dest="$1"
  case "${dest}" in
    "${AGY_SKILLS_PARENT}"|\
    "${CODEX_AGENTS_PARENT}"|\
    "${HOME}/.gemini/config"|\
    "${AGY_CLI_DIR}"|\
    "${CODEX_HOME_DIR}"|\
    "${HOME}/.agents/skills")
      return 0
      ;;
  esac
  return 1
}

is_allowed_symlink_dest() {
  local dest="$1"
  case "${dest}" in
    "${HOME}/.gemini/config/hooks.json"|\
    "${HOME}/.gemini/config/mcp_config.json")
      return 0
      ;;
  esac
  local pair
  for pair in "${SYMLINK_PAIRS[@]}" "${RETIRED_SYMLINKS[@]}"; do
    if [ "${dest}" = "${pair#*|}" ]; then
      return 0
    fi
  done
  return 1
}

is_allowed_file_dest() {
  local dest="$1"
  if [ "${dest}" = "${GENERATED_SHARED_RULE}" ] || [ "${dest}" = "${AGY_SETTINGS_DST}" ]; then
    return 0
  fi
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
  if [ "${parent}" = "$(dirname "${GENERATED_SHARED_RULE}")" ] || [ "${parent}" = "${CODEX_AGENTS_PARENT}" ] || [ "${parent}" = "${AGY_CLI_DIR}" ]; then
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
      is_allowed_dir_dest "${dest}" || is_allowed_symlink_dest "${dest}" || is_allowed_file_dest "${dest}"
      ;;
    TOML_MODIFIED)
      [ "${dest}" = "${CODEX_HOME_DIR}/config.toml" ]
      ;;
    *)
      return 1
      ;;
  esac
}

check_ancestors_no_symlinks() {
  local dest="$1"
  local cur next
  cur="$(dirname "${dest}")"
  while [ "${cur}" != "${USER_HOME_PATH}" ] && [ "${cur}" != "${REPO_ROOT}" ] && [ "${cur}" != "/" ] && [ "${cur}" != "." ]; do
    if [ -L "${cur}" ]; then
      echo "[ERROR] Refusing rollback through symlinked ancestor: ${cur}" >&2
      return 1
    fi
    next="$(dirname "${cur}")"
    if [ "${next}" = "${cur}" ]; then
      break
    fi
    cur="${next}"
  done
  return 0
}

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
  if [ "${bdir%/*}" != "${BACKUP_ROOT}" ] || [ ! -f "${bdir}/stage" ] || [ -L "${bdir}/stage" ]; then
    echo "[ERROR] Invalid staging record: ${bdir}/stage" >&2
    return 1
  fi
  IFS=$'\t' read -r destination parent_id stage_id < "${bdir}/stage" || return 1
  case "${destination}" in
    "${GENERATED_SHARED_RULE}"|"${CODEX_AGENTS_PARENT}/reviewer.toml"|"${AGY_SETTINGS_DST}") ;;
    *) echo "[ERROR] Invalid staging destination: ${destination}" >&2; return 1 ;;
  esac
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
  for control in manifest.tsv codex_home .rollback-done .rolled-back; do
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

if [ -n "${ROLLBACK_DIR}" ]; then
  run_rollback "${ROLLBACK_DIR}"
  exit 0
fi

for mapping in 'global-hooks.json|hooks.json' 'mcp_config.json|mcp_config.json'; do
  source_path="${REPO_ROOT}/antigravity/.local/${mapping%%|*}"
  if [ -f "${source_path}" ]; then
    SYMLINK_PAIRS+=("${source_path}|${HOME}/.gemini/config/${mapping#*|}")
  elif [ -e "${source_path}" ] || [ -L "${source_path}" ]; then
    echo "[ABORT] Expected a generated Antigravity configuration file: ${source_path}" >&2
    exit 1
  else
    echo "[SKIP] ${source_path} not found (run antigravity/setup.sh --materialize-only or copy from antigravity/mcp/mcp_config.example.json)."
  fi
done

classify_symlink_dest() {
  local src="$1"
  local dst="$2"
  if [ -L "${dst}" ]; then
    local cur
    cur="$(readlink "${dst}" || true)"
    if [ ! -e "${dst}" ]; then
      echo "DANGLING_SYMLINK"
    elif [ "${cur}" = "${src}" ] && [ "$(readlink -f "${dst}")" = "$(readlink -f "${src}")" ]; then
      echo "OK_SYMLINK"
    else
      echo "WRONG_SYMLINK"
    fi
  elif [ -d "${dst}" ]; then
    echo "REAL_DIR"
  elif [ -e "${dst}" ]; then
    echo "REAL_FILE"
  else
    echo "MISSING"
  fi
}

classify_dir_parent() {
  local p="$1"
  if [ -L "${p}" ]; then
    echo "WRONG_SYMLINK"
  elif [ -d "${p}" ]; then
    echo "OK_DIR"
  elif [ -e "${p}" ]; then
    echo "REAL_FILE"
  else
    echo "MISSING"
  fi
}

classify_copy_dest() {
  local src="$1"
  local dst="$2"
  if [ -L "${dst}" ]; then
    echo "WRONG_SYMLINK"
  elif [ -d "${dst}" ]; then
    echo "REAL_DIR"
  elif [ -f "${dst}" ]; then
    if cmp -s "${src}" "${dst}"; then
      local mode
      mode="$(stat -c '%a' "${dst}")"
      if [ "${mode}" = "644" ]; then
        echo "OK_FILE"
      else
        echo "OUTDATED_MODE"
      fi
    else
      echo "OUTDATED_FILE"
    fi
  elif [ -e "${dst}" ]; then
    echo "REAL_FILE"
  else
    echo "MISSING"
  fi
}

render_shared_rule() {
  cat << 'EOF'
---
trigger: always_on
---

<!-- GENERATED FILE: Do not edit directly. Source: shared/AGENTS.md. Regenerate via ./setup.sh -->

EOF
  cat "${SHARED_AGENTS}"
}

classify_agy_settings() {
  if [ ! -f "${AGY_SETTINGS_SRC}" ]; then
    echo "SKIP"
    return 0
  fi
  if [ -d "${AGY_SETTINGS_DST}" ] && [ ! -L "${AGY_SETTINGS_DST}" ]; then
    echo "REAL_DIR"
    return 0
  fi
  python3 - "${AGY_SETTINGS_SRC}" "${AGY_SETTINGS_DST}" "${REPO_ROOT}/antigravity/statusline/statusline.sh" << 'PYEOF'
import copy
import json
import os
import pathlib
import stat
import sys

src = pathlib.Path(sys.argv[1])
dst = pathlib.Path(sys.argv[2])
statusline_cmd = sys.argv[3]
owned_keys = ("enableTerminalSandbox", "permissions", "statusLine")

template = json.loads(src.read_text(encoding="utf-8"))
if not isinstance(template, dict):
    print(f"[ERROR] Invalid JSON object in {src}", file=sys.stderr)
    sys.exit(1)
desired = {}
for key in owned_keys:
    if key in template:
        desired[key] = copy.deepcopy(template[key])
if isinstance(desired.get("statusLine"), dict):
    cmd = desired["statusLine"].get("command", "")
    if isinstance(cmd, str) and cmd.endswith("statusline.sh"):
        desired["statusLine"]["command"] = statusline_cmd

if os.path.islink(dst):
    if dst.is_file():
        try:
            cur = json.loads(dst.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            print(f"[ERROR] Invalid JSON in {dst}: {exc}", file=sys.stderr)
            sys.exit(1)
        if not isinstance(cur, dict):
            print(f"[ERROR] Invalid JSON object in {dst}", file=sys.stderr)
            sys.exit(1)
    print("NEEDS_SETTINGS_SYNC")
    sys.exit(0)

if not dst.exists():
    print("NEEDS_SETTINGS_SYNC")
    sys.exit(0)

if not dst.is_file():
    print("REAL_NON_FILE")
    sys.exit(0)

try:
    cur = json.loads(dst.read_text(encoding="utf-8"))
except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
    print(f"[ERROR] Invalid JSON in {dst}: {exc}", file=sys.stderr)
    sys.exit(1)
if not isinstance(cur, dict):
    print(f"[ERROR] Invalid JSON object in {dst}", file=sys.stderr)
    sys.exit(1)

mode = stat.S_IMODE(os.stat(dst).st_mode)
if mode == 0o600 and all(cur.get(k) == v for k, v in desired.items()):
    print("OK_SETTINGS")
else:
    print("NEEDS_SETTINGS_SYNC")
PYEOF
}

render_agy_settings() {
  local existing_src="${1:-}"
  python3 - "${AGY_SETTINGS_SRC}" "${existing_src}" "${REPO_ROOT}/antigravity/statusline/statusline.sh" << 'PYEOF'
import copy
import json
import pathlib
import sys

src = pathlib.Path(sys.argv[1])
existing_arg = sys.argv[2]
statusline_cmd = sys.argv[3]
owned_keys = ("enableTerminalSandbox", "permissions", "statusLine")

template = json.loads(src.read_text(encoding="utf-8"))
if existing_arg and pathlib.Path(existing_arg).is_file():
    merged = json.loads(pathlib.Path(existing_arg).read_text(encoding="utf-8"))
else:
    merged = copy.deepcopy(template)

for key in owned_keys:
    if key in template:
        merged[key] = copy.deepcopy(template[key])
if isinstance(merged.get("statusLine"), dict):
    cmd = merged["statusLine"].get("command", "")
    if isinstance(cmd, str) and cmd.endswith("statusline.sh"):
        merged["statusLine"]["command"] = statusline_cmd

sys.stdout.write(json.dumps(merged, indent=2) + "\n")
PYEOF
}

echo "[PREFLIGHT] Validating sources and canonical paths..."
validate_codex_home "${CODEX_HOME_DIR}"
# Managed parent symlinks are relocated as leaves. Their own ancestors must be stable.
for dest in "${AGY_SKILLS_PARENT}" "${CODEX_AGENTS_PARENT}" "${HOME}/.agents/skills/SKILL.md" "${GENERATED_SHARED_RULE}"; do
  validate_managed_parent "${dest}"
done

for req in "${SHARED_AGENTS}" "${WORKFLOW_RULE}"; do
  if [ ! -f "${req}" ]; then
    echo "[ABORT] Missing required file: ${req}" >&2
    exit 1
  fi
  check_not_forbidden "${req}" "source"
done

if [ "${CODEX_HOME_DIR}" != "${USER_HOME_PATH}" ] && [[ "${CODEX_HOME_DIR}" != "${USER_HOME_PATH}/"* ]]; then
  echo "[ABORT] CODEX_HOME must reside inside HOME (${USER_HOME_PATH}): ${CODEX_HOME_DIR}" >&2
  exit 1
fi

for parent in "${HOME}/.gemini/config" "${AGY_SKILLS_PARENT}" "${CODEX_HOME_DIR}" "${CODEX_AGENTS_PARENT}" "${HOME}/.agents" "${HOME}/.agents/skills"; do
  check_not_forbidden "${parent}" "destination parent"
done

for pair in "${SYMLINK_PAIRS[@]}"; do
  src="${pair%%|*}"
  if [ ! -e "${src}" ]; then
    echo "[ABORT] Missing required source: ${src}" >&2
    exit 1
  fi
  case "${src}" in
    "${REPO_ROOT}/codex/skills/"*|"${REPO_ROOT}/shared/skills/"*)
      if [ ! -d "${src}" ] || [ ! -f "${src}/SKILL.md" ]; then
        echo "[ABORT] Invalid skill directory (missing SKILL.md): ${src}" >&2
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

SKILLS_PARENT_STATUS="$(classify_dir_parent "${AGY_SKILLS_PARENT}")"
printf '  %-52s : %s\n' "${AGY_SKILLS_PARENT} (parent dir)" "${SKILLS_PARENT_STATUS}"
if [ "${SKILLS_PARENT_STATUS}" = "REAL_FILE" ]; then
  echo "[CONFLICT] ${AGY_SKILLS_PARENT} is a regular file." >&2
  CONFLICTS=$((CONFLICTS + 1))
elif [ "${SKILLS_PARENT_STATUS}" != "OK_DIR" ]; then
  NEEDS_WORK=$((NEEDS_WORK + 1))
fi

AGENTS_PARENT_STATUS="$(classify_dir_parent "${CODEX_AGENTS_PARENT}")"
printf '  %-52s : %s\n' "${CODEX_AGENTS_PARENT} (parent dir)" "${AGENTS_PARENT_STATUS}"
if [ "${AGENTS_PARENT_STATUS}" = "REAL_FILE" ]; then
  echo "[CONFLICT] ${CODEX_AGENTS_PARENT} is a regular file." >&2
  CONFLICTS=$((CONFLICTS + 1))
elif [ "${AGENTS_PARENT_STATUS}" != "OK_DIR" ]; then
  NEEDS_WORK=$((NEEDS_WORK + 1))
fi

for pair in "${SYMLINK_PAIRS[@]}"; do
  src="${pair%%|*}"
  dst="${pair#*|}"
  if [ "${SKILLS_PARENT_STATUS}" = "WRONG_SYMLINK" ] && [[ "${dst}" == "${AGY_SKILLS_PARENT}/"* ]]; then
    status="PENDING_PARENT_DIR"
  else
    status="$(classify_symlink_dest "${src}" "${dst}")"
  fi
  printf '  %-52s : %s\n' "${dst}" "${status}"

  case "${status}" in
    OK_SYMLINK) ;;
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

AGY_SETTINGS_STATUS="SKIP"
if [ -e "${AGY_SETTINGS_SRC}" ] || [ -L "${AGY_SETTINGS_SRC}" ]; then
  if [ ! -f "${AGY_SETTINGS_SRC}" ] || [ -L "${AGY_SETTINGS_SRC}" ]; then
    echo "[ABORT] Expected regular file for Antigravity settings template: ${AGY_SETTINGS_SRC}" >&2
    exit 1
  fi
  check_not_forbidden "${AGY_SETTINGS_SRC}" "source"
  validate_managed_parent "${AGY_SETTINGS_DST}"
  check_not_forbidden "${AGY_CLI_DIR}" "destination parent"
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

STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="$(mktemp -d "${BACKUP_ROOT}/setup-${STAMP}-XXXXXX")"
ITEMS_DIR="${BACKUP_DIR}/items"
MANIFEST="${BACKUP_DIR}/manifest.tsv"
mkdir -p "${ITEMS_DIR}"
printf 'ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n' > "${MANIFEST}"
printf '%s\n' "${CODEX_HOME_DIR}" > "${BACKUP_DIR}/codex_home"

{
  printf '#!/usr/bin/env bash\n'
  printf 'set -Eeuo pipefail\n'
  printf 'export CODEX_HOME=%q\n' "${CODEX_HOME_DIR}"
  printf 'exec %q --rollback %q\n' "${REPO_ROOT}/setup.sh" "${BACKUP_DIR}"
} > "${BACKUP_DIR}/rollback.sh"
chmod +x "${BACKUP_DIR}/rollback.sh"

ROLLBACK_TRIGGERED=false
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
trap 'rollback_on_failure "$?"' ERR
trap 'rollback_on_failure 130' INT
trap 'rollback_on_failure 143' TERM

BACKUP_SEQ=0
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
if [ ! -d "${AGY_SKILLS_PARENT}" ]; then
  printf 'CREATED_DIR\t%s\t\tskills-parent\n' "${AGY_SKILLS_PARENT}" >> "${MANIFEST}"
  mkdir -p "${AGY_SKILLS_PARENT}"
  echo "[MKDIR] ${AGY_SKILLS_PARENT}"
fi

for pdir in "${HOME}/.gemini/config" "${CODEX_HOME_DIR}" "${HOME}/.agents/skills"; do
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
