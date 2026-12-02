#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DRY_RUN=false
ROLLBACK_DIR=""

usage() {
  cat << 'EOF'
Usage: ./setup.sh [OPTIONS]

Idempotently link Antigravity and Codex configurations from agent-config
with preflight validation, backup manifest, and automatic/manual rollback.
Codex owns project trust and config.toml. Choose project trust in Codex.

Options:
  -n, --dry-run             Show preflight classification and planned actions only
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

run_rollback() {
  local bdir="$1"
  local manifest="${bdir}/manifest.tsv"
  if [ ! -f "${manifest}" ]; then
    echo "[ERROR] Rollback manifest not found: ${manifest}" >&2
    return 1
  fi

  echo "[ROLLBACK] Reversing mutations from ${bdir}..."
  tail -n +2 "${manifest}" | tac | while IFS=$'\t' read -r action dest backup_or_src _extra; do
    case "${action}" in
      CREATED_SYMLINK)
        if [ -L "${dest}" ]; then
          rm -f "${dest}"
          echo "[ROLLBACK] Removed symlink: ${dest}"
        fi
        ;;
      GENERATED_FILE)
        if [ -f "${dest}" ] && [ ! -L "${dest}" ]; then
          rm -f "${dest}"
          echo "[ROLLBACK] Removed generated file: ${dest}"
        fi
        ;;
      CREATED_DIR)
        if [ -d "${dest}" ] && [ ! -L "${dest}" ]; then
          rmdir "${dest}" 2>/dev/null || true
          echo "[ROLLBACK] Removed created dir: ${dest}"
        fi
        ;;
      BACKUP_MOVE)
        if [ -e "${backup_or_src}" ] || [ -L "${backup_or_src}" ]; then
          if [ -L "${dest}" ]; then
            rm -f "${dest}"
          elif [ -d "${dest}" ]; then
            rmdir "${dest}" 2>/dev/null || true
          elif [ -e "${dest}" ]; then
            rm -f "${dest}"
          fi
          mkdir -p "$(dirname "${dest}")"
          mv -T "${backup_or_src}" "${dest}"
          echo "[ROLLBACK] Restored: ${backup_or_src} -> ${dest}"
        fi
        ;;
      TOML_MODIFIED)
        # Older installers recorded no post-install identity for the config.
        printf '[ROLLBACK] Preserving current Codex config. Previous copy: %s\n' "${backup_or_src}" >&2
        ;;
      *)
        echo "[WARN] Unknown rollback action: ${action}" >&2
        ;;
    esac
  done
  echo "[ROLLBACK] Complete."
}

if [ -n "${ROLLBACK_DIR}" ]; then
  run_rollback "${ROLLBACK_DIR}"
  exit 0
fi

SHARED_AGENTS="${REPO_ROOT}/shared/AGENTS.md"
GENERATED_SHARED_RULE="${REPO_ROOT}/antigravity/.agents/rules/shared-standards.md"
WORKFLOW_RULE="${REPO_ROOT}/antigravity/.agents/rules/antigravity-workflow.md"
AGY_SKILLS_PARENT="${HOME}/.gemini/config/skills"
CODEX_AGENTS_PARENT="${HOME}/.codex/agents"

SYMLINK_PAIRS=(
  "${REPO_ROOT}/antigravity/.agents/agents|${HOME}/.gemini/config/agents"
  "${REPO_ROOT}/antigravity/.agents/rules|${HOME}/.gemini/config/rules"
  "${REPO_ROOT}/antigravity/skills/commit|${AGY_SKILLS_PARENT}/commit"
  "${REPO_ROOT}/antigravity/skills/design-spec|${AGY_SKILLS_PARENT}/design-spec"
  "${REPO_ROOT}/antigravity/skills/milestone-signoff|${AGY_SKILLS_PARENT}/milestone-signoff"
  "${REPO_ROOT}/antigravity/skills/react-vite-ts|${AGY_SKILLS_PARENT}/react-vite-ts"
  "${REPO_ROOT}/antigravity/skills/retro|${AGY_SKILLS_PARENT}/retro"
  "${REPO_ROOT}/antigravity/skills/in-your-own-words|${AGY_SKILLS_PARENT}/in-your-own-words"
  "${REPO_ROOT}/shared/skills/go-systems-security|${AGY_SKILLS_PARENT}/go-systems-security"
  "${REPO_ROOT}/codex/AGENTS.md|${HOME}/.codex/AGENTS.md"
  "${REPO_ROOT}/codex/skills/investigate-first|${HOME}/.agents/skills/investigate-first"
  "${REPO_ROOT}/codex/skills/lean-build|${HOME}/.agents/skills/lean-build"
  "${REPO_ROOT}/codex/skills/migration|${HOME}/.agents/skills/migration"
  "${REPO_ROOT}/codex/skills/safe-refactor|${HOME}/.agents/skills/safe-refactor"
  "${REPO_ROOT}/codex/skills/surgical-patch|${HOME}/.agents/skills/surgical-patch"
  "${REPO_ROOT}/codex/skills/verify-and-stop|${HOME}/.agents/skills/verify-and-stop"
  "${REPO_ROOT}/codex/skills/spec-plan-critic|${HOME}/.agents/skills/spec-plan-critic"
  "${REPO_ROOT}/codex/skills/semantic-review-refactor|${HOME}/.agents/skills/semantic-review-refactor"
  "${REPO_ROOT}/shared/skills/go-systems-security|${HOME}/.agents/skills/go-systems-security"
)

# Codex >= 0.149 rejects symlinked role files in ~/.codex/agents/.
COPY_PAIRS=(
  "${REPO_ROOT}/codex/agents/reviewer.toml|${CODEX_AGENTS_PARENT}/reviewer.toml"
  "${REPO_ROOT}/codex/agents/explorer.toml|${CODEX_AGENTS_PARENT}/explorer.toml"
  "${REPO_ROOT}/codex/agents/quick-worker.toml|${CODEX_AGENTS_PARENT}/quick-worker.toml"
)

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

USER_HOME_PATH="$(readlink -f "${HOME}")"
check_not_forbidden() {
  local p="$1"
  local label="$2"
  local rp
  rp="$(readlink -f "$p" 2>/dev/null || true)"
  case "${rp}" in
    "${USER_HOME_PATH}/.claude"*|"${USER_HOME_PATH}/.kiro"*)
      echo "[ABORT] Canonical path for ${label} (${p}) resolves inside forbidden path: ${rp}" >&2
      exit 1
      ;;
  esac
  if [ -n "${AGENT_CONFIG_FORBIDDEN_PATHS:-}" ]; then
    local extra_item extra_rp
    local IFS=':'
    for extra_item in ${AGENT_CONFIG_FORBIDDEN_PATHS}; do
      [ -n "${extra_item}" ] || continue
      extra_rp="$(readlink -f "${extra_item}" 2>/dev/null || true)"
      if [ -n "${extra_rp}" ] && [[ "${rp}" == "${extra_rp}"* ]]; then
        echo "[ABORT] Canonical path for ${label} (${p}) resolves inside forbidden path: ${rp}" >&2
        exit 1
      fi
    done
  fi
}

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
      echo "OK_FILE"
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

echo "[PREFLIGHT] Validating sources, canonical parent paths, and destinations..."

for req in "${SHARED_AGENTS}" "${WORKFLOW_RULE}"; do
  if [ ! -f "${req}" ]; then
    echo "[ABORT] Missing required file: ${req}" >&2
    exit 1
  fi
  check_not_forbidden "${req}" "source"
done

for parent in "${HOME}/.gemini/config" "${HOME}/.codex" "${HOME}/.agents" "${HOME}/.agents/skills"; do
  if [ -e "${parent}" ] || [ -L "${parent}" ]; then
    check_not_forbidden "${parent}" "destination parent"
  fi
done
if [ -d "${CODEX_AGENTS_PARENT}" ] && [ ! -L "${CODEX_AGENTS_PARENT}" ]; then
  check_not_forbidden "${CODEX_AGENTS_PARENT}" "destination parent"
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
  if [ ! -e "${src}" ]; then
    echo "[ABORT] Missing required source: ${src}" >&2
    exit 1
  fi
  check_not_forbidden "${src}" "source"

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
  if [ ! -e "${src}" ]; then
    echo "[ABORT] Missing required source: ${src}" >&2
    exit 1
  fi
  check_not_forbidden "${src}" "source"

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

if [ "${CONFLICTS}" -gt 0 ]; then
  echo "[ABORT] ${CONFLICTS} conflict(s) detected during preflight. No changes made." >&2
  exit 1
fi

if [ "${NEEDS_WORK}" -eq 0 ]; then
  echo "[OK] Already converged; nothing to do (0 backups created, 0 mutations)."
  exit 0
fi

if [ "${DRY_RUN}" = true ]; then
  echo "[DRY-RUN] Preflight passed (${NEEDS_WORK} item(s) to update). Exiting without changes."
  exit 0
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="${HOME}/.agent-config-backup/setup-${STAMP}"
ITEMS_DIR="${BACKUP_DIR}/items"
MANIFEST="${BACKUP_DIR}/manifest.tsv"
mkdir -p "${ITEMS_DIR}"
printf 'ACTION\tDEST\tBACKUP_OR_SOURCE\tEXTRA\n' > "${MANIFEST}"

cat << EOF > "${BACKUP_DIR}/rollback.sh"
#!/usr/bin/env bash
set -euo pipefail
exec "${REPO_ROOT}/setup.sh" --rollback "${BACKUP_DIR}"
EOF
chmod +x "${BACKUP_DIR}/rollback.sh"

ROLLBACK_TRIGGERED=false
rollback_on_failure() {
  local rc=$?
  trap - ERR INT TERM
  if [ "${ROLLBACK_TRIGGERED}" = false ]; then
    ROLLBACK_TRIGGERED=true
    echo "[ERROR] Setup interrupted or failed (exit ${rc}); triggering automatic rollback..." >&2
    run_rollback "${BACKUP_DIR}" || true
  fi
  exit "${rc}"
}
trap rollback_on_failure ERR INT TERM

BACKUP_SEQ=0
relocate_existing() {
  local target="$1"
  BACKUP_SEQ=$((BACKUP_SEQ + 1))
  local safe_name
  safe_name="$(basename "${target}")"
  local backup_dst="${ITEMS_DIR}/${BACKUP_SEQ}_${safe_name}"
  mv -T "${target}" "${backup_dst}"
  printf 'BACKUP_MOVE\t%s\t%s\trelocated\n' "${target}" "${backup_dst}" >> "${MANIFEST}"
  echo "[BACKUP] ${target} -> ${backup_dst}"
}

if [ "${RULE_UP_TO_DATE}" = false ]; then
  if [ -e "${GENERATED_SHARED_RULE}" ] || [ -L "${GENERATED_SHARED_RULE}" ]; then
    relocate_existing "${GENERATED_SHARED_RULE}"
  fi
  render_shared_rule > "${GENERATED_SHARED_RULE}"
  printf 'GENERATED_FILE\t%s\t%s\tdeterministic\n' "${GENERATED_SHARED_RULE}" "${SHARED_AGENTS}" >> "${MANIFEST}"
  echo "[GENERATE] ${GENERATED_SHARED_RULE}"
fi

if [ "${SKILLS_PARENT_STATUS}" = "WRONG_SYMLINK" ]; then
  relocate_existing "${AGY_SKILLS_PARENT}"
fi
if [ ! -d "${AGY_SKILLS_PARENT}" ]; then
  mkdir -p "${AGY_SKILLS_PARENT}"
  printf 'CREATED_DIR\t%s\t\tskills-parent\n' "${AGY_SKILLS_PARENT}" >> "${MANIFEST}"
  echo "[MKDIR] ${AGY_SKILLS_PARENT}"
fi

for pdir in "${HOME}/.gemini/config" "${HOME}/.codex" "${HOME}/.agents/skills"; do
  if [ ! -d "${pdir}" ]; then
    mkdir -p "${pdir}"
    printf 'CREATED_DIR\t%s\t\tparent\n' "${pdir}" >> "${MANIFEST}"
  fi
done

if [ "${AGENTS_PARENT_STATUS}" = "WRONG_SYMLINK" ]; then
  relocate_existing "${CODEX_AGENTS_PARENT}"
fi
if [ ! -d "${CODEX_AGENTS_PARENT}" ]; then
  mkdir -p "${CODEX_AGENTS_PARENT}"
  printf 'CREATED_DIR\t%s\t\tagents-parent\n' "${CODEX_AGENTS_PARENT}" >> "${MANIFEST}"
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
  ln -s "${src}" "${dst}"
  printf 'CREATED_SYMLINK\t%s\t%s\tlinked\n' "${dst}" "${src}" >> "${MANIFEST}"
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
  install -m 0644 "${src}" "${dst}"
  printf 'GENERATED_FILE\t%s\t%s\tcopied\n' "${dst}" "${src}" >> "${MANIFEST}"
  echo "[COPY] ${dst} <- ${src}"
done

trap - ERR INT TERM
echo "[DONE] Setup complete. Backup & rollback manifest: ${BACKUP_DIR}"
