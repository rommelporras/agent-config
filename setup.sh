#!/usr/bin/env bash
set -Eeuo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
DRY_RUN=false
CHECK_ONLY=false
ROLLBACK_DIR=""
CLI_HARNESSES_SET=false
CLI_HARNESSES=""

usage() {
  cat << 'EOF'
Usage: ./setup.sh [OPTIONS]

Idempotently link Antigravity, Codex, and opt-in Claude Code configurations
from agent-config with preflight validation, backup manifest, and rollback.
Codex owns project trust and config.toml. Choose project trust in Codex.
Honors CODEX_HOME (default: ~/.codex) for Codex-owned files; skills stay in ~/.agents/skills.

Active harnesses resolve in order:
  1. --harnesses <list>
  2. ACTIVE_HARNESSES environment variable
  3. .local/harnesses.env (ACTIVE_HARNESSES)
  4. Default: antigravity

Options:
  -n, --dry-run             Show preflight classification and planned actions only
  -c, --check               Check convergence/drift without modifying disk (exit 2 on drift)
      --harnesses <list>    Comma- or space-separated harnesses (antigravity, codex, claude)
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
    --harnesses)
      if [ "$#" -lt 2 ] || [ -z "${2:-}" ]; then
        echo "[ERROR] --harnesses requires a non-empty harness list." >&2
        exit 1
      fi
      CLI_HARNESSES_SET=true
      CLI_HARNESSES="$2"
      shift 2
      ;;
    --harnesses=*)
      CLI_HARNESSES_SET=true
      CLI_HARNESSES="${1#*=}"
      if [ -z "${CLI_HARNESSES}" ]; then
        echo "[ERROR] --harnesses= requires a non-empty harness list." >&2
        exit 1
      fi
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

if [ -n "${ROLLBACK_DIR}" ] && { [ "${DRY_RUN}" = true ] || [ "${CHECK_ONLY}" = true ] || [ "${CLI_HARNESSES_SET}" = true ]; }; then
  echo "[ERROR] --rollback cannot be combined with --dry-run, --check, or --harnesses." >&2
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
CLAUDE_ROOT="${HOME}/.claude"
CLAUDE_SKILLS_PARENT="${CLAUDE_ROOT}/skills"
CLAUDE_RULES_PARENT="${CLAUDE_ROOT}/rules"
HARNESSES_ENV_FILE="${REPO_ROOT}/.local/harnesses.env"
BACKUP_ROOT="${HOME}/.agent-config-backup"
LOCK_HELD=false
STAGED_TEMP=""

HARNESS_ANTIGRAVITY=false
HARNESS_CODEX=false
HARNESS_CLAUDE=false
RESOLVED_HARNESSES=""


# shellcheck disable=SC2034
USER_HOME_PATH="$(readlink -m "${HOME}")"
# shellcheck disable=SC2034
SETUP_LIB_DIR="${REPO_ROOT}/scripts/setup"

render_shared_rule() {
  cat << 'EOF'
---
trigger: always_on
---

<!-- GENERATED FILE: Do not edit directly. Source: shared/AGENTS.md. Regenerate via ./setup.sh -->

EOF
  cat "${SHARED_AGENTS}"
}

# shellcheck source=scripts/setup/harnesses.sh
source "${SETUP_LIB_DIR}/harnesses.sh"
# shellcheck source=scripts/setup/destinations.sh
source "${SETUP_LIB_DIR}/destinations.sh"
# shellcheck source=scripts/setup/rollback.sh
source "${SETUP_LIB_DIR}/rollback.sh"
# shellcheck source=scripts/setup/classify.sh
source "${SETUP_LIB_DIR}/classify.sh"
# shellcheck source=scripts/setup/preflight.sh
source "${SETUP_LIB_DIR}/preflight.sh"
# shellcheck source=scripts/setup/apply.sh
source "${SETUP_LIB_DIR}/apply.sh"

if [ -n "${ROLLBACK_DIR}" ]; then
  run_rollback "${ROLLBACK_DIR}"
  exit 0
fi

resolve_active_harnesses
init_managed_paths "$(readlink -m "${CODEX_HOME:-${HOME}/.codex}")"

if [ "${HARNESS_ANTIGRAVITY}" = true ]; then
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
fi

run_preflight
run_apply
