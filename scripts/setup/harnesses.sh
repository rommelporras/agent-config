# shellcheck shell=bash
# shellcheck disable=SC2034,SC2154

check_not_claude_path() {
  local p="$1"
  local label="$2"
  local rp
  rp="$(readlink -m "$p" 2>/dev/null || true)"
  case "${rp}" in
    "${USER_HOME_PATH}/.claude"|"${USER_HOME_PATH}/.claude/"*)
      echo "[ABORT] Canonical path for ${label} (${p}) resolves inside Claude path: ${rp}" >&2
      exit 1
      ;;
  esac
}

check_not_forbidden() {
  local p="$1"
  local label="$2"
  local rp
  rp="$(readlink -m "$p" 2>/dev/null || true)"
  case "${rp}" in
    "${USER_HOME_PATH}/.kiro"|"${USER_HOME_PATH}/.kiro/"*)
      echo "[ABORT] Canonical path for ${label} (${p}) resolves inside forbidden path: ${rp}" >&2
      exit 1
      ;;
    "${USER_HOME_PATH}/.claude"|"${USER_HOME_PATH}/.claude/"*)
      if [ "${HARNESS_CLAUDE}" != true ]; then
        echo "[ABORT] Canonical path for ${label} (${p}) resolves inside forbidden path: ${rp}" >&2
        exit 1
      fi
      ;;
  esac
  if [ -n "${AGENT_CONFIG_FORBIDDEN_PATHS:-}" ]; then
    local extra_item extra_rp
    local -a extra_items=()
    IFS=':' read -r -d '' -a extra_items < <(printf '%s\0' "${AGENT_CONFIG_FORBIDDEN_PATHS}")
    for extra_item in "${extra_items[@]}"; do
      [ -n "${extra_item}" ] || continue
      extra_rp="$(readlink -m "${extra_item}" 2>/dev/null || true)"
      if [ -n "${extra_rp}" ] && { [ "${rp}" = "${extra_rp}" ] || [[ "${rp}" == "${extra_rp}/"* ]]; }; then
        echo "[ABORT] Canonical path for ${label} (${p}) resolves inside forbidden path: ${rp}" >&2
        exit 1
      fi
    done
  fi
}

parse_harness_list() {
  local raw="$1"
  local source_label="$2"
  local has_agy=false has_codex=false has_claude=false
  local token
  local -a tokens=()
  IFS=$' \t\r\n,' read -r -d '' -a tokens < <(printf '%s\0' "${raw}")
  for token in "${tokens[@]}"; do
    [ -n "${token}" ] || continue
    case "${token}" in
      antigravity) has_agy=true ;;
      codex) has_codex=true ;;
      claude) has_claude=true ;;
      *)
        echo "[ABORT] Invalid harness '${token}' in ${source_label} (allowed: antigravity, codex, claude)." >&2
        return 1
        ;;
    esac
  done
  local -a ordered=()
  if [ "${has_agy}" = true ]; then
    ordered+=("antigravity")
  fi
  if [ "${has_codex}" = true ]; then
    ordered+=("codex")
  fi
  if [ "${has_claude}" = true ]; then
    ordered+=("claude")
  fi
  if [ "${#ordered[@]}" -eq 0 ]; then
    echo "[ABORT] Empty active harness list from ${source_label} (allowed: antigravity, codex, claude)." >&2
    return 1
  fi
  HARNESS_ANTIGRAVITY="${has_agy}"
  HARNESS_CODEX="${has_codex}"
  HARNESS_CLAUDE="${has_claude}"
  RESOLVED_HARNESSES="${ordered[*]}"
}

read_harnesses_env_file() {
  local env_file="$1"
  if [ -L "${REPO_ROOT}/.local" ]; then
    echo "[ABORT] Refusing symlinked .local directory: ${REPO_ROOT}/.local" >&2
    return 1
  fi
  if [ -L "${env_file}" ] || [ ! -f "${env_file}" ]; then
    echo "[ABORT] Expected regular non-symlink file for harnesses config: ${env_file}" >&2
    return 1
  fi
  python3 - "${env_file}" << 'PYEOF'
import pathlib
import sys

env_path = pathlib.Path(sys.argv[1])
try:
    content = env_path.read_text(encoding="utf-8")
except (OSError, UnicodeDecodeError) as exc:
    print(f"[ABORT] Failed to read {env_path}: {exc}", file=sys.stderr)
    sys.exit(1)

found = False
value = ""
for lineno, raw_line in enumerate(content.splitlines(), start=1):
    line = raw_line.strip()
    if not line or line.startswith("#"):
        continue
    if line.startswith("export ") or line.startswith("export\t"):
        line = line[len("export"):].lstrip()
    if "=" not in line:
        continue
    key, raw_val = line.split("=", 1)
    key = key.strip()
    if key != "ACTIVE_HARNESSES":
        continue
    val = raw_val.strip()
    if val and val[0] in ("'", '"'):
        quote = val[0]
        end_idx = val.find(quote, 1)
        if end_idx == -1:
            print(f"[ABORT] Unterminated quote in {env_path}:{lineno}", file=sys.stderr)
            sys.exit(1)
        trailing = val[end_idx + 1:].strip()
        if trailing and not trailing.startswith("#"):
            print(f"[ABORT] Unexpected trailing content in {env_path}:{lineno}", file=sys.stderr)
            sys.exit(1)
        value = val[1:end_idx]
    else:
        if "#" in val:
            val = val.split("#", 1)[0]
        value = val.strip()
    found = True

if not found:
    print("UNSET")
else:
    print(f"SET:{value}")
PYEOF
}

resolve_active_harnesses() {
  if [ "${CLI_HARNESSES_SET}" = true ]; then
    parse_harness_list "${CLI_HARNESSES}" "--harnesses" || exit 1
    return 0
  fi
  if [ -n "${ACTIVE_HARNESSES+x}" ]; then
    parse_harness_list "${ACTIVE_HARNESSES}" "ACTIVE_HARNESSES environment variable" || exit 1
    return 0
  fi
  if [ -e "${HARNESSES_ENV_FILE}" ] || [ -L "${HARNESSES_ENV_FILE}" ]; then
    local parsed
    parsed="$(read_harnesses_env_file "${HARNESSES_ENV_FILE}")" || exit 1
    if [ "${parsed}" = "UNSET" ]; then
      parse_harness_list "antigravity" "default" || exit 1
    else
      parse_harness_list "${parsed#SET:}" "${HARNESSES_ENV_FILE}" || exit 1
    fi
    return 0
  fi
  parse_harness_list "antigravity" "default" || exit 1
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
  SYMLINK_PAIRS=()
  COPY_PAIRS=()
  RETIRED_SYMLINKS=()
  RETIRED_COPIES=()

  local -a shared_skills=()
  local -a agy_skills=()
  local skill_dir skill_name
  local prev_nullglob=false
  if shopt -q nullglob; then
    prev_nullglob=true
  fi
  shopt -s nullglob
  for skill_dir in "${REPO_ROOT}/shared/skills"/*/; do
    shared_skills+=("${skill_dir%/}")
  done
  for skill_dir in "${REPO_ROOT}/antigravity/skills"/*/; do
    agy_skills+=("${skill_dir%/}")
  done
  local -a claude_skills=()
  for skill_dir in "${REPO_ROOT}/claude/skills"/*/; do
    claude_skills+=("${skill_dir%/}")
  done
  local -a claude_rules=()
  local rule_file
  for rule_file in "${REPO_ROOT}/claude/rules"/*.md; do
    claude_rules+=("${rule_file}")
  done
  if [ "${prev_nullglob}" = false ]; then
    shopt -u nullglob
  fi

  if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
    SYMLINK_PAIRS+=(
      "${REPO_ROOT}/antigravity/.agents/agents|${HOME}/.gemini/config/agents"
      "${REPO_ROOT}/antigravity/.agents/rules|${HOME}/.gemini/config/rules"
    )
    local -A seen_agy_skills=()
    for skill_dir in "${agy_skills[@]}"; do
      skill_name="$(basename "${skill_dir}")"
      seen_agy_skills["${skill_name}"]=1
      SYMLINK_PAIRS+=("${skill_dir}|${AGY_SKILLS_PARENT}/${skill_name}")
    done
    for skill_dir in "${shared_skills[@]}"; do
      skill_name="$(basename "${skill_dir}")"
      if [ -n "${seen_agy_skills[${skill_name}]+isset}" ]; then
        echo "[ABORT] Skill name collision between antigravity/skills and shared/skills: ${skill_name}" >&2
        exit 1
      fi
      SYMLINK_PAIRS+=("${skill_dir}|${AGY_SKILLS_PARENT}/${skill_name}")
    done

    RETIRED_SYMLINKS+=(
      "${REPO_ROOT}/shared/skills/safe-refactor|${AGY_SKILLS_PARENT}/safe-refactor"
      "${REPO_ROOT}/shared/skills/semantic-review-refactor|${AGY_SKILLS_PARENT}/semantic-review-refactor"
    )
  fi

  if [ "${HARNESS_CODEX}" = true ]; then
    SYMLINK_PAIRS+=("${REPO_ROOT}/codex/AGENTS.md|${CODEX_HOME_DIR}/AGENTS.md")
    for skill_dir in "${shared_skills[@]}"; do
      skill_name="$(basename "${skill_dir}")"
      SYMLINK_PAIRS+=("${skill_dir}|${HOME}/.agents/skills/${skill_name}")
    done

    # Codex >= 0.149 rejects symlinked role files in ~/.codex/agents/.
    COPY_PAIRS=(
      "${REPO_ROOT}/codex/agents/reviewer.toml|${CODEX_AGENTS_PARENT}/reviewer.toml"
    )

    RETIRED_SYMLINKS+=(
      "${REPO_ROOT}/codex/skills/lean-build|${HOME}/.agents/skills/lean-build"
      "${REPO_ROOT}/codex/skills/verify-and-stop|${HOME}/.agents/skills/verify-and-stop"
      "${REPO_ROOT}/shared/skills/safe-refactor|${HOME}/.agents/skills/safe-refactor"
      "${REPO_ROOT}/shared/skills/semantic-review-refactor|${HOME}/.agents/skills/semantic-review-refactor"
      "${REPO_ROOT}/codex/skills/safe-refactor|${HOME}/.agents/skills/safe-refactor"
      "${REPO_ROOT}/codex/skills/semantic-review-refactor|${HOME}/.agents/skills/semantic-review-refactor"
    )

    RETIRED_COPIES=(
      "${CODEX_AGENTS_PARENT}/explorer.toml|c93f6345a00b403c9740123e2077a67c528ec9648ce41d63ff82cc16fab8d318"
      "${CODEX_AGENTS_PARENT}/quick-worker.toml|5d16737ce7468b5a33d1d0fe6f0380511dacdb4911768ebed1a6bb01e89d8f23"
    )
  fi

  if [ "${HARNESS_CLAUDE}" = true ]; then
    SYMLINK_PAIRS+=(
      "${REPO_ROOT}/claude/CLAUDE.md|${CLAUDE_ROOT}/CLAUDE.md"
      "${REPO_ROOT}/claude/settings.json|${CLAUDE_ROOT}/settings.json"
      "${REPO_ROOT}/claude/statusline-command.sh|${CLAUDE_ROOT}/statusline-command.sh"
      "${REPO_ROOT}/claude/hooks|${CLAUDE_ROOT}/hooks"
      "${REPO_ROOT}/claude/agents|${CLAUDE_ROOT}/agents"
      "${REPO_ROOT}/claude/output-styles|${CLAUDE_ROOT}/output-styles"
      "${SHARED_AGENTS}|${CLAUDE_RULES_PARENT}/shared-standards.md"
    )
    local rule_name
    for rule_file in "${claude_rules[@]}"; do
      rule_name="$(basename "${rule_file}")"
      if [ "${rule_name}" = "shared-standards.md" ]; then
        echo "[ABORT] claude/rules/shared-standards.md collides with shared/AGENTS.md rule target." >&2
        exit 1
      fi
      SYMLINK_PAIRS+=("${rule_file}|${CLAUDE_RULES_PARENT}/${rule_name}")
    done
    local -A seen_claude_skills=()
    for skill_dir in "${claude_skills[@]}"; do
      skill_name="$(basename "${skill_dir}")"
      seen_claude_skills["${skill_name}"]=1
      SYMLINK_PAIRS+=("${skill_dir}|${CLAUDE_SKILLS_PARENT}/${skill_name}")
    done
    for skill_dir in "${shared_skills[@]}"; do
      skill_name="$(basename "${skill_dir}")"
      if [ -n "${seen_claude_skills[${skill_name}]+isset}" ]; then
        echo "[ABORT] Skill name collision between claude/skills and shared/skills: ${skill_name}" >&2
        exit 1
      fi
      SYMLINK_PAIRS+=("${skill_dir}|${CLAUDE_SKILLS_PARENT}/${skill_name}")
    done

    RETIRED_SYMLINKS+=(
      "${REPO_ROOT}/shared/skills/safe-refactor|${CLAUDE_SKILLS_PARENT}/safe-refactor"
      "${REPO_ROOT}/shared/skills/semantic-review-refactor|${CLAUDE_SKILLS_PARENT}/semantic-review-refactor"
    )
  fi
}

validate_codex_home() {
  local codex_home="$1"
  if [[ "${codex_home}" != "${USER_HOME_PATH}/"* ]]; then
    echo "[ERROR] CODEX_HOME must be inside HOME: ${codex_home}" >&2
    return 1
  fi
  check_not_forbidden "${codex_home}" "CODEX_HOME"
  check_not_claude_path "${codex_home}" "CODEX_HOME"
}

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
  case "${dest}" in
    "${CLAUDE_ROOT}"|"${CLAUDE_ROOT}/"*) ;;
    *) check_not_claude_path "${parent}" "destination parent" ;;
  esac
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
