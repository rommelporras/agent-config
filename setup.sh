#!/usr/bin/env bash
# ==============================================================================
# setup.sh — Antigravity CLI Configuration Installer & Symlink Manager
# ==============================================================================
# Idempotently establishes directory scaffolding, initializes git, validates
# JSON configurations, resolves dynamic workspace paths, and installs configurations
# into ~/.gemini/
# ==============================================================================

set -euo pipefail

# ------------------------------------------------------------------------------
# Default Options & Flags
# ------------------------------------------------------------------------------
DRY_RUN=false
FORCE=false
BACKUP=true
VALIDATE=false
WORK_DIR=""

# ------------------------------------------------------------------------------
# Path Definitions (strictly quoted to protect against spaces)
# ------------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GEMINI_HOME="${HOME}/.gemini"
AGY_CLI_DIR="${GEMINI_HOME}/antigravity-cli"
AGY_CONFIG_DIR="${GEMINI_HOME}/config"

# ------------------------------------------------------------------------------
# Usage & Help
# ------------------------------------------------------------------------------
show_help() {
    cat << 'HELP_TEXT'
Usage: ./setup.sh [OPTIONS]

Antigravity CLI configuration installer and symlink manager.

Options:
  -h, --help        Show this help message and exit
  -n, --dry-run     Display intended filesystem operations without modifying disk
  -f, --force       Force overwrite of existing symlinks and configurations
  -b, --backup      Create .bak backups of existing real files before symlinking (default: true)
      --no-backup   Disable backup creation when replacing files
  -v, --validate    Validate syntax and schema of all JSON configuration files
  -w, --work-dir    Register a local workspace directory in .env.local and trustedWorkspaces

Target System Locations:
  Host Settings:    ~/.gemini/antigravity-cli/settings.json
  Global Config:    ~/.gemini/config/
                    ├── mcp_config.json
                    ├── skills/
                    ├── rules/
                    └── agents/

Workspace Customizations:
  Project Root:     .agents/
                    ├── hooks.json -> ../hooks/hooks.json
                    └── mcp_config.json -> ../mcp/mcp_config.json
HELP_TEXT
}

# ------------------------------------------------------------------------------
# Argument Parsing
# ------------------------------------------------------------------------------
parse_args() {
    while [ $# -gt 0 ]; do
        case "$1" in
            -h|--help)
                show_help
                exit 0
                ;;
            -n|--dry-run)
                DRY_RUN=true
                shift
                ;;
            -f|--force)
                FORCE=true
                shift
                ;;
            -b|--backup)
                BACKUP=true
                shift
                ;;
            --no-backup)
                BACKUP=false
                shift
                ;;
            -v|--validate)
                VALIDATE=true
                shift
                ;;
            -w|--work-dir)
                if [ -z "${2:-}" ]; then
                    echo "Error: --work-dir requires a directory path argument." >&2
                    exit 1
                fi
                WORK_DIR="$2"
                shift 2
                ;;
            --work-dir=*)
                WORK_DIR="${1#*=}"
                shift
                ;;
            *)
                echo "Unknown option: $1" >&2
                show_help >&2
                exit 1
                ;;
        esac
    done
}

# ------------------------------------------------------------------------------
# Prerequisites Check
# ------------------------------------------------------------------------------
check_prereqs() {
    echo "[PREREQ] Verifying system prerequisites..."
    local missing=0

    if ! command -v git &>/dev/null; then
        echo "[ERROR] git is required but not installed." >&2
        missing=1
    else
        echo "[OK] git detected: $(git --version)"
    fi

    if ! command -v jq &>/dev/null; then
        echo "[WARN] jq is not installed. JSON schema validation will be limited." >&2
        if [ "$VALIDATE" = true ]; then
            echo "[ERROR] jq is required when --validate is specified." >&2
            missing=1
        fi
    else
        echo "[OK] jq detected: $(jq --version)"
    fi

    if ! command -v python3 &>/dev/null; then
        echo "[ERROR] python3 is required for JSON path resolution." >&2
        missing=1
    else
        echo "[OK] python3 detected: $(python3 --version)"
    fi

    if ! command -v agy &>/dev/null; then
        if [ -x "${AGY_CLI_DIR}/bin/agy" ]; then
            echo "[INFO] agy found in ~/.gemini/antigravity-cli/bin/agy."
        else
            echo "[INFO] agy binary not found in PATH or ~/.gemini/antigravity-cli/bin/"
        fi
    else
        echo "[OK] agy detected: $(agy --version 2>/dev/null || echo 'available')"
    fi

    if [ "$missing" -ne 0 ]; then
        echo "[ERROR] Missing required dependencies. Aborting." >&2
        exit 1
    fi
}

# ------------------------------------------------------------------------------
# Environment Loading and Workspace Registration (.env.local)
# ------------------------------------------------------------------------------
load_and_register_env() {
    # If a workspace was provided via --work-dir, register into .env.local
    if [ -n "${WORK_DIR}" ]; then
        local raw_path="${WORK_DIR/#\~/$HOME}"
        local resolved_ws
        resolved_ws="$(python3 -c "import os, sys, pathlib; print(pathlib.Path(os.path.expanduser(sys.argv[1])).resolve())" "${raw_path}")"

        if [ "$DRY_RUN" = true ]; then
            echo "[DRY-RUN] Would register workspace in .env.local: AGY_PRIMARY_WORKSPACE=\"${resolved_ws}\""
        else
            local env_local="${SCRIPT_DIR}/.env.local"
            if [ ! -f "${env_local}" ] && [ -f "${SCRIPT_DIR}/.env.example" ]; then
                cp "${SCRIPT_DIR}/.env.example" "${env_local}"
            fi

            if [ -f "${env_local}" ]; then
                if grep -q "^AGY_PRIMARY_WORKSPACE=" "${env_local}"; then
                    python3 -c "
import sys, re
path = sys.argv[1]
val = sys.argv[2]
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()
text = re.sub(r'^AGY_PRIMARY_WORKSPACE=.*$', lambda _: f'AGY_PRIMARY_WORKSPACE=\"{val}\"', text, flags=re.MULTILINE)
with open(path, 'w', encoding='utf-8') as f:
    f.write(text)
" "${env_local}" "${resolved_ws}"
                else
                    echo "AGY_PRIMARY_WORKSPACE=\"${resolved_ws}\"" >> "${env_local}"
                fi
            else
                echo "AGY_PRIMARY_WORKSPACE=\"${resolved_ws}\"" > "${env_local}"
            fi
            echo "[ENV] Registered AGY_PRIMARY_WORKSPACE=\"${resolved_ws}\" in ${env_local}"
        fi
        AGY_PRIMARY_WORKSPACE="${resolved_ws}"
    fi

    # Source .env.local if present
    if [ -f "${SCRIPT_DIR}/.env.local" ]; then
        echo "[ENV] Sourcing local configuration from ${SCRIPT_DIR}/.env.local"
        # shellcheck disable=SC1091
        source "${SCRIPT_DIR}/.env.local"
    fi
}

# ------------------------------------------------------------------------------
# Git Repository Initialization
# ------------------------------------------------------------------------------
init_git() {
    if [ "$DRY_RUN" = true ]; then
        if [ ! -d "${SCRIPT_DIR}/.git" ]; then
            echo "[DRY-RUN] Would initialize git repository in ${SCRIPT_DIR}"
        else
            echo "[DRY-RUN] Git repository already initialized in ${SCRIPT_DIR}"
        fi
        return 0
    fi

    if [ ! -d "${SCRIPT_DIR}/.git" ]; then
        echo "[GIT] Initializing git repository in ${SCRIPT_DIR}..."
        git -C "${SCRIPT_DIR}" init
        echo "[GIT] Repository initialized successfully."
    else
        echo "[GIT] Git repository already initialized."
    fi
}

# ------------------------------------------------------------------------------
# Configuration Validation
# ------------------------------------------------------------------------------
validate_configs() {
    echo "[VALIDATE] Validating JSON configuration syntax and schema rules..."

    local settings_file="${SCRIPT_DIR}/settings/settings.json"
    local mcp_file="${SCRIPT_DIR}/mcp/mcp_config.json"
    local hooks_file="${SCRIPT_DIR}/hooks/hooks.json"

    for file in "${settings_file}" "${mcp_file}" "${hooks_file}"; do
        if [ -f "${file}" ]; then
            if command -v jq &>/dev/null; then
                if jq empty "${file}" 2>/dev/null; then
                    echo "[VALID] JSON syntax valid: ${file}"
                else
                    echo "[INVALID] JSON syntax error in: ${file}" >&2
                    jq empty "${file}"
                    exit 1
                fi
            fi
        else
            echo "[WARN] File not found for validation: ${file}" >&2
        fi
    done

    # Validate settings permissions format using strict regex pattern
    if [ -f "${settings_file}" ] && command -v jq &>/dev/null; then
        local invalid_allow
        invalid_allow=$(jq -r '.permissions.allow[]? | select(test("^command\\(.+\\)$") | not)' "${settings_file}" || true)
        if [ -n "${invalid_allow}" ]; then
            echo "[ERROR] Invalid permission format in settings.json (must strictly match command(...)): ${invalid_allow}" >&2
            exit 1
        fi
        echo "[VALID] Permissions syntax strictly conforms to command(...) pattern."
    fi

    # Validate companion scripts have executable permissions
    local companion_scripts=("${SCRIPT_DIR}/statusline/statusline.sh")
    for script in "${SCRIPT_DIR}/hooks/scripts"/*.sh; do
        if [ -e "${script}" ]; then
            companion_scripts+=("${script}")
        fi
    done

    for script in "${companion_scripts[@]}"; do
        if [ ! -f "${script}" ]; then
            echo "[ERROR] Companion script not found: ${script}" >&2
            exit 1
        fi
        if [ ! -x "${script}" ]; then
            echo "[ERROR] Companion script is not executable: ${script}" >&2
            exit 1
        fi
        echo "[VALID] Executable permission confirmed: ${script}"
    done

    echo "[VALIDATE] All configuration files validated successfully."
}

# ------------------------------------------------------------------------------
# Dynamic Configuration Materialization Engine
# ------------------------------------------------------------------------------
materialize_configs() {
    local local_dir="${SCRIPT_DIR}/.local"
    if [ "$DRY_RUN" = true ]; then
        echo "[DRY-RUN] Materialize settings.json and mcp_config.json into ${local_dir}"
        return 0
    fi

    mkdir -p "${local_dir}"
    python3 - "${SCRIPT_DIR}" "${local_dir}" "${AGY_PRIMARY_WORKSPACE:-}" "${AGY_EXTRA_TRUSTED_WORKSPACES:-}" << 'PYEOF'
import json, os, sys, pathlib

repo_root, local_dir, primary_ws, extra_ws = sys.argv[1:5]
exp = lambda p: str(pathlib.Path(os.path.expandvars(os.path.expanduser(p))).resolve())

# 1. Materialize settings.json
settings = json.loads((pathlib.Path(repo_root) / "settings" / "settings.json").read_text(encoding="utf-8"))
raw_ws = [repo_root] + ([primary_ws] if primary_ws else []) + extra_ws.replace(":", " ").split() + settings.get("trustedWorkspaces", [])
settings["trustedWorkspaces"] = list(dict.fromkeys(exp(w) for w in raw_ws if w.strip()))
if "statusLine" in settings and isinstance(settings["statusLine"], dict):
    if "command" in settings["statusLine"] and "statusline.sh" in settings["statusLine"]["command"]:
        settings["statusLine"]["command"] = str(pathlib.Path(repo_root) / "statusline" / "statusline.sh")
(pathlib.Path(local_dir) / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")

# 2. Materialize mcp_config.json
mcp = json.loads((pathlib.Path(repo_root) / "mcp" / "mcp_config.json").read_text(encoding="utf-8"))
servers = mcp.get("mcpServers", {})
if "filesystem" in servers and "args" in servers["filesystem"]:
    args = [exp(a) if a.startswith(("$", "~", "/")) else a for a in servers["filesystem"]["args"]]
    if primary_ws and exp(primary_ws) not in args:
        args.append(exp(primary_ws))
    servers["filesystem"]["args"] = args
if "sqlite-helper" in servers and "args" in servers["sqlite-helper"]:
    servers["sqlite-helper"]["args"] = [
        str(pathlib.Path(repo_root) / "data" / "context.db") if "data/context.db" in a else (exp(a) if a.startswith(("$", "~", "/")) else a)
        for a in servers["sqlite-helper"]["args"]
    ]
(pathlib.Path(local_dir) / "mcp_config.json").write_text(json.dumps(mcp, indent=2) + "\n", encoding="utf-8")

# 3. Materialize hooks.json
hooks_src = pathlib.Path(repo_root) / "hooks" / "hooks.json"
if hooks_src.exists():
    hooks = json.loads(hooks_src.read_text(encoding="utf-8"))
    for spec in hooks.values():
        if isinstance(spec, dict):
            for event, handlers in spec.items():
                if isinstance(handlers, list):
                    for item in handlers:
                        if isinstance(item, dict):
                            if "command" in item and isinstance(item["command"], str) and "hooks/scripts" in item["command"]:
                                script_name = pathlib.Path(item["command"]).name
                                item["command"] = str(pathlib.Path(repo_root) / "hooks" / "scripts" / script_name)
                            if "hooks" in item and isinstance(item["hooks"], list):
                                for sub_item in item["hooks"]:
                                    if isinstance(sub_item, dict) and "command" in sub_item and isinstance(sub_item["command"], str) and "hooks/scripts" in sub_item["command"]:
                                        script_name = pathlib.Path(sub_item["command"]).name
                                        sub_item["command"] = str(pathlib.Path(repo_root) / "hooks" / "scripts" / script_name)
    (pathlib.Path(local_dir) / "hooks.json").write_text(json.dumps(hooks, indent=2) + "\n", encoding="utf-8")
PYEOF
    echo "[MATERIALIZE] Rendered local configurations in ${local_dir}"
}

# ------------------------------------------------------------------------------
# Idempotent Symlink Engine
# ------------------------------------------------------------------------------
create_symlink() {
    local source="$1"
    local target="$2"

    if [ "$DRY_RUN" = true ]; then
        echo "[DRY-RUN] Symlink: ${target} -> ${source}"
        return 0
    fi

    mkdir -p "$(dirname "${target}")"

    if [ -L "${target}" ]; then
        local current_source
        current_source="$(readlink "${target}" || true)"
        if [ "${current_source}" = "${source}" ]; then
            echo "[OK] Already linked: ${target} -> ${source}"
            return 0
        fi
        echo "[UPDATE] Re-linking: ${target} -> ${source}"
        ln -sfn "${source}" "${target}"
    elif [ -e "${target}" ]; then
        if [ "$BACKUP" = true ]; then
            local backup_path="${target}.bak"
            echo "[BACKUP] Moving existing: ${target} -> ${backup_path}"
            mv -f "${target}" "${backup_path}"
        elif [ "$FORCE" = true ]; then
            echo "[FORCE] Overwriting existing file: ${target}"
            rm -rf "${target}"
        else
            echo "[WARN] Target exists and backup disabled: ${target}. Use --force or --backup." >&2
            return 1
        fi
        ln -sfn "${source}" "${target}"
        echo "[LINK] Linked: ${target} -> ${source}"
    else
        ln -sfn "${source}" "${target}"
        echo "[LINK] Created: ${target} -> ${source}"
    fi
}

# ------------------------------------------------------------------------------
# Main Execution Orchestrator
# ------------------------------------------------------------------------------
main() {
    parse_args "$@"
    check_prereqs

    # Immediate exit on validate mode without mutating git or creating symlinks
    if [ "$VALIDATE" = true ]; then
        validate_configs
        exit 0
    fi

    # Environment Loading and Workspace Registration
    load_and_register_env

    init_git

    echo "[INSTALL] Installing Antigravity CLI configuration and symlinks..."

    # Ensure target parent directories and MCP data directory exist
    if [ "$DRY_RUN" = false ]; then
        mkdir -p "${AGY_CLI_DIR}"
        mkdir -p "${AGY_CONFIG_DIR}"
        mkdir -p "${SCRIPT_DIR}/.agents"
        mkdir -p "${SCRIPT_DIR}/data"
        chmod +x "${SCRIPT_DIR}/statusline/statusline.sh" "${SCRIPT_DIR}/hooks/scripts"/*.sh 2>/dev/null || true
    else
        echo "[DRY-RUN] Directory scaffolding: ${AGY_CLI_DIR}, ${AGY_CONFIG_DIR}, ${SCRIPT_DIR}/.agents, ${SCRIPT_DIR}/data"
    fi

    # 1. Materialize local configs into gitignored .local/ and symlink
    materialize_configs
    create_symlink "${SCRIPT_DIR}/.local/settings.json" "${AGY_CLI_DIR}/settings.json"
    create_symlink "${SCRIPT_DIR}/.local/mcp_config.json" "${AGY_CONFIG_DIR}/mcp_config.json"

    # 3. Clean up stale or erroneous global hooks symlink
    # Hooks are workspace-scoped (.agents/hooks.json) per PROJECT.md to prevent cross-project tool failures.
    local global_hooks="${AGY_CONFIG_DIR}/hooks.json"
    if [ -L "${global_hooks}" ]; then
        local current_target
        current_target="$(readlink "${global_hooks}" || true)"
        if [[ "${current_target}" == *"${SCRIPT_DIR}"* ]] || [ ! -e "${global_hooks}" ]; then
            if [ "$DRY_RUN" = true ]; then
                echo "[DRY-RUN] Stale global hooks symlink to remove: ${global_hooks} -> ${current_target}"
            else
                echo "[CLEANUP] Removing stale repository-scoped global hooks symlink: ${global_hooks}"
                rm -f "${global_hooks}"
            fi
        fi
    fi

    # 4. Global skills, rules, agents directories (if present or when scaffolded)
    for dir in skills rules agents; do
        if [ -d "${SCRIPT_DIR}/${dir}" ]; then
            create_symlink "${SCRIPT_DIR}/${dir}" "${AGY_CONFIG_DIR}/${dir}"
        elif [ -d "${SCRIPT_DIR}/.agents/${dir}" ]; then
            create_symlink "${SCRIPT_DIR}/.agents/${dir}" "${AGY_CONFIG_DIR}/${dir}"
        fi
    done

    # 5. Workspace-level customizations (.agents/hooks.json and .agents/mcp_config.json)
    if [ -f "${SCRIPT_DIR}/.local/hooks.json" ]; then
        create_symlink "${SCRIPT_DIR}/.local/hooks.json" "${SCRIPT_DIR}/.agents/hooks.json"
    elif [ -f "${SCRIPT_DIR}/hooks/hooks.json" ]; then
        create_symlink "../hooks/hooks.json" "${SCRIPT_DIR}/.agents/hooks.json"
    fi
    if [ -f "${SCRIPT_DIR}/.local/mcp_config.json" ]; then
        create_symlink "${SCRIPT_DIR}/.local/mcp_config.json" "${SCRIPT_DIR}/.agents/mcp_config.json"
    elif [ -f "${SCRIPT_DIR}/mcp/mcp_config.json" ]; then
        create_symlink "../mcp/mcp_config.json" "${SCRIPT_DIR}/.agents/mcp_config.json"
    fi

    echo ""
    echo "[SUCCESS] Antigravity CLI configuration setup completed successfully."
}

main "$@"
