#!/usr/bin/env bash
# ==============================================================================
# setup.sh — Antigravity CLI Configuration Installer & Symlink Manager
# ==============================================================================
# Idempotently establishes directory scaffolding, validates JSON configurations,
# resolves dynamic workspace paths, and links configurations into ~/.gemini/
# ==============================================================================

set -euo pipefail

# ------------------------------------------------------------------------------
# Default Options & Flags
# ------------------------------------------------------------------------------
DRY_RUN=false
FORCE=false
BACKUP=true
VALIDATE=false
INSTALL_PLUGINS=false
WORK_DIR=""

# ------------------------------------------------------------------------------
# Path Definitions (strictly quoted to protect against spaces)
# ------------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GEMINI_HOME="${HOME}/.gemini"
AGY_CLI_DIR="${GEMINI_HOME}/antigravity-cli"
AGY_CONFIG_DIR="${GEMINI_HOME}/config"
AGY_PLUGINS_DIR="${AGY_CONFIG_DIR}/plugins"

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
  -f, --force       Force overwrite of existing real files when --no-backup is set
  -b, --backup      Create .bak backups of existing real files before symlinking (default: true)
      --no-backup   Disable backup creation when replacing files
  -v, --validate    Validate syntax, permissions patterns, and script integrity
  -p, --plugins     Install or update third-party plugins into ~/.gemini/config/plugins/
  -w, --work-dir    Register a local workspace directory in .env.local and trustedWorkspaces

Target System Locations:
  Host Settings:    ~/.gemini/antigravity-cli/settings.json
  Global Config:    ~/.gemini/config/
                    ├── hooks.json (global SessionStart convention discovery)
                    ├── mcp_config.json
                    ├── skills/
                    ├── rules/
                    ├── agents/
                    └── plugins/ (optional, with --plugins)

Workspace Customizations:
  Project Root:     .agents/
                    └── mcp_config.json -> .local/mcp_config.json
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
            -p|--plugins)
                INSTALL_PLUGINS=true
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
                if [ -z "${WORK_DIR}" ]; then
                    echo "Error: --work-dir requires a directory path argument." >&2
                    exit 1
                fi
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

    if command -v git &>/dev/null; then
        echo "[OK] git detected: $(git --version)"
    else
        echo "[INFO] git not found in PATH (optional unless committing changes)."
    fi

    if ! command -v jq &>/dev/null; then
        echo "[WARN] jq is not installed. Hook and JSON schema checks will be limited." >&2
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
    # Source .env.local first so explicit --work-dir flags always take precedence
    if [ -f "${SCRIPT_DIR}/.env.local" ]; then
        echo "[ENV] Sourcing local configuration from ${SCRIPT_DIR}/.env.local"
        # shellcheck disable=SC1091
        source "${SCRIPT_DIR}/.env.local"
    fi

    # If a workspace was provided via --work-dir, resolve and register into .env.local
    if [ -n "${WORK_DIR}" ]; then
        local resolved_ws
        resolved_ws="$(python3 -c "import os, sys, pathlib; print(pathlib.Path(os.path.expanduser(sys.argv[1])).resolve())" "${WORK_DIR}")"

        if [ ! -d "${resolved_ws}" ]; then
            echo "[WARN] Registered workspace directory does not exist yet: ${resolved_ws}" >&2
        fi

        if [ "$DRY_RUN" = true ]; then
            echo "[DRY-RUN] Would register workspace in .env.local: AGY_PRIMARY_WORKSPACE=${resolved_ws}"
        else
            local env_local="${SCRIPT_DIR}/.env.local"
            if [ ! -f "${env_local}" ] && [ -f "${SCRIPT_DIR}/.env.example" ]; then
                cp "${SCRIPT_DIR}/.env.example" "${env_local}"
            fi

            python3 - "${env_local}" "${resolved_ws}" << 'PYEOF'
import pathlib, re, shlex, sys

env_path = pathlib.Path(sys.argv[1])
quoted = shlex.quote(sys.argv[2])
pattern = re.compile(r"^([ \t]*(?:export[ \t]+)?)AGY_PRIMARY_WORKSPACE=.*$", re.MULTILINE)

if env_path.exists():
    text = env_path.read_text(encoding="utf-8")
    if pattern.search(text):
        text = pattern.sub(lambda m: f"{m.group(1)}AGY_PRIMARY_WORKSPACE={quoted}", text)
    else:
        sep = "" if not text or text.endswith("\n") else "\n"
        text = f"{text}{sep}AGY_PRIMARY_WORKSPACE={quoted}\n"
else:
    text = f"AGY_PRIMARY_WORKSPACE={quoted}\n"

env_path.write_text(text, encoding="utf-8")
PYEOF
            echo "[ENV] Registered AGY_PRIMARY_WORKSPACE=${resolved_ws} in ${env_local}"
        fi
        AGY_PRIMARY_WORKSPACE="${resolved_ws}"
    fi
}

# ------------------------------------------------------------------------------
# Configuration Validation
# ------------------------------------------------------------------------------
validate_configs() {
    echo "[VALIDATE] Validating JSON configuration syntax, permission patterns, and scripts..."

    local settings_file="${SCRIPT_DIR}/settings/settings.json"
    local mcp_file="${SCRIPT_DIR}/mcp/mcp_config.json"
    local global_hooks_file="${SCRIPT_DIR}/hooks/global-hooks.json"

    for file in "${settings_file}" "${mcp_file}" "${global_hooks_file}"; do
        if [ -f "${file}" ]; then
            if jq empty "${file}" 2>/dev/null; then
                echo "[VALID] JSON syntax valid: ${file}"
            else
                echo "[INVALID] JSON syntax error in: ${file}" >&2
                jq empty "${file}"
                exit 1
            fi
        else
            echo "[ERROR] Required configuration file not found for validation: ${file}" >&2
            exit 1
        fi
    done

    # Validate settings permissions format using strict regex pattern across allow/ask/deny
    local invalid_perms
    invalid_perms=$(jq -r '(.permissions.allow[]?, .permissions.ask[]?, .permissions.deny[]?) | select((type != "string") or (test("^command\\(.+\\)$") | not))' "${settings_file}")
    if [ -n "${invalid_perms}" ]; then
        echo "[ERROR] Invalid permission format in settings.json (must strictly match command(...)): ${invalid_perms}" >&2
        exit 1
    fi
    echo "[VALID] Permissions syntax strictly conforms to command(...) pattern."

    # Validate companion scripts have executable permissions and valid bash syntax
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
        if ! bash -n "${script}"; then
            echo "[ERROR] Syntax error in companion script: ${script}" >&2
            exit 1
        fi
        echo "[VALID] Executable & syntax confirmed: ${script}"
    done

    local py_scripts=()
    for py_script in "${SCRIPT_DIR}/hooks/scripts"/*.py "${SCRIPT_DIR}/skills"/*/scripts/*.py; do
        if [ -e "${py_script}" ]; then
            py_scripts+=("${py_script}")
        fi
    done

    for py_script in "${py_scripts[@]}"; do
        if [ ! -f "${py_script}" ]; then
            echo "[ERROR] Python helper not found: ${py_script}" >&2
            exit 1
        fi
        if [ ! -x "${py_script}" ]; then
            echo "[ERROR] Python helper is not executable: ${py_script}" >&2
            exit 1
        fi
        if ! python3 -B -c 'import pathlib, sys; p = pathlib.Path(sys.argv[1]); compile(p.read_text(encoding="utf-8"), str(p), "exec")' "${py_script}"; then
            echo "[ERROR] Syntax error in Python helper: ${py_script}" >&2
            exit 1
        fi
        echo "[VALID] Executable & syntax confirmed: ${py_script}"
    done

    echo "[VALIDATE] All configuration files validated successfully."
}

# ------------------------------------------------------------------------------
# Dynamic Configuration Materialization Engine
# ------------------------------------------------------------------------------
materialize_configs() {
    local local_dir="${SCRIPT_DIR}/.local"
    if [ "$DRY_RUN" = true ]; then
        echo "[DRY-RUN] Materialize settings.json, mcp_config.json, and global-hooks.json into ${local_dir} (workspace: ${AGY_PRIMARY_WORKSPACE:-<unset>})"
        return 0
    fi

    mkdir -p "${local_dir}"
    python3 - "${SCRIPT_DIR}" "${local_dir}" "${AGY_PRIMARY_WORKSPACE:-}" "${AGY_EXTRA_TRUSTED_WORKSPACES:-}" << 'PYEOF'
import json, os, pathlib, sys

repo_root, local_dir, primary_ws, extra_ws = sys.argv[1:5]

def exp(p: str) -> str:
    return str(pathlib.Path(os.path.expandvars(os.path.expanduser(p))).resolve())

extra_list = [w.strip() for w in extra_ws.split(":") if w.strip()]

# 1. Materialize settings.json
settings = json.loads((pathlib.Path(repo_root) / "settings" / "settings.json").read_text(encoding="utf-8"))
raw_ws = [repo_root] + ([primary_ws] if primary_ws.strip() else []) + extra_list + settings.get("trustedWorkspaces", [])
settings["trustedWorkspaces"] = list(dict.fromkeys(exp(w) for w in raw_ws if w.strip()))
if isinstance(settings.get("statusLine"), dict):
    cmd = settings["statusLine"].get("command", "")
    if isinstance(cmd, str) and cmd.endswith("statusline.sh"):
        settings["statusLine"]["command"] = str(pathlib.Path(repo_root) / "statusline" / "statusline.sh")
(pathlib.Path(local_dir) / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")

# 2. Materialize mcp_config.json (preserve non-path args, keep only existing workspace directories)
mcp = json.loads((pathlib.Path(repo_root) / "mcp" / "mcp_config.json").read_text(encoding="utf-8"))
servers = mcp.get("mcpServers", {})
if "filesystem" in servers and isinstance(servers["filesystem"].get("args"), list):
    base_args = []
    template_dirs = []
    for a in servers["filesystem"]["args"]:
        if isinstance(a, str) and a.startswith(("$", "~", "/")):
            template_dirs.append(exp(a))
        else:
            base_args.append(a)
    candidate_dirs = template_dirs + [exp(repo_root)] + ([exp(primary_ws)] if primary_ws.strip() else []) + [exp(w) for w in extra_list]
    valid_dirs = list(dict.fromkeys(d for d in candidate_dirs if pathlib.Path(d).is_dir()))
    servers["filesystem"]["args"] = base_args + valid_dirs
(pathlib.Path(local_dir) / "mcp_config.json").write_text(json.dumps(mcp, indent=2) + "\n", encoding="utf-8")

# 3. Materialize global-hooks.json with resolved absolute hook script paths
hooks_src = pathlib.Path(repo_root) / "hooks" / "global-hooks.json"
if hooks_src.exists():
    hooks = json.loads(hooks_src.read_text(encoding="utf-8"))
    for spec in hooks.values():
        if not isinstance(spec, dict):
            continue
        for handlers in spec.values():
            if not isinstance(handlers, list):
                continue
            for item in handlers:
                if not isinstance(item, dict):
                    continue
                if isinstance(item.get("command"), str) and "hooks/scripts" in item["command"]:
                    item["command"] = str(pathlib.Path(repo_root) / "hooks" / "scripts" / pathlib.Path(item["command"]).name)
                if isinstance(item.get("hooks"), list):
                    for sub_item in item["hooks"]:
                        if isinstance(sub_item, dict) and isinstance(sub_item.get("command"), str) and "hooks/scripts" in sub_item["command"]:
                            sub_item["command"] = str(pathlib.Path(repo_root) / "hooks" / "scripts" / pathlib.Path(sub_item["command"]).name)
    (pathlib.Path(local_dir) / "global-hooks.json").write_text(json.dumps(hooks, indent=2) + "\n", encoding="utf-8")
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
            if [ -e "${backup_path}" ] || [ -L "${backup_path}" ]; then
                local stamp
                stamp="$(date +%Y%m%d%H%M%S)"
                backup_path="${target}.bak.${stamp}"
                local idx=1
                while [ -e "${backup_path}" ] || [ -L "${backup_path}" ]; do
                    backup_path="${target}.bak.${stamp}.${idx}"
                    idx=$((idx + 1))
                done
            fi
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
# Third-Party Plugin Sync (--plugins)
# ------------------------------------------------------------------------------
sync_plugins() {
    local default_plugins
    default_plugins=$'ponytail|https://github.com/dietrichgebert/ponytail.git|Lazy senior dev mode: minimal diffs and plain-English reviews.\nui-ux-pro-max|https://github.com/nextlevelbuilder/ui-ux-pro-max-skill.git|UI/UX design intelligence skill with local palette, typography, and accessibility search database.'
    local plugin_spec="${AGY_PLUGINS:-${default_plugins}}"

    if ! command -v git &>/dev/null; then
        echo "[ERROR] git is required for --plugins." >&2
        return 1
    fi

    if [ "$DRY_RUN" = false ]; then
        mkdir -p "${AGY_PLUGINS_DIR}"
    fi

    local failed=0
    while IFS='|' read -r name url desc; do
        [ -z "${name}" ] && continue
        local target="${AGY_PLUGINS_DIR}/${name}"

        if [ "$DRY_RUN" = true ]; then
            echo "[DRY-RUN] Sync plugin: ${name} (${url}) -> ${target}"
            continue
        fi

        if [ -d "${target}/.git" ]; then
            echo "[PLUGINS] Updating ${name}..."
            if ! git -C "${target}" pull --ff-only; then
                echo "[WARN] Failed to fast-forward ${name} at ${target}; resolve manually." >&2
                failed=1
                continue
            fi
        elif [ -e "${target}" ]; then
            echo "[WARN] Non-git directory already exists at ${target}; skipping." >&2
            continue
        else
            echo "[PLUGINS] Cloning ${name} from ${url}..."
            if ! git clone --depth 1 "${url}" "${target}"; then
                echo "[ERROR] Failed to clone ${name} from ${url}." >&2
                failed=1
                continue
            fi
        fi

        # AGY plugin compatibility shim for repos using .claude/skills without root plugin.json
        local exclude_file="${target}/.git/info/exclude"
        mkdir -p "${target}/.git/info"
        touch "${exclude_file}"

        if [ ! -e "${target}/skills" ] && [ -d "${target}/.claude/skills" ]; then
            ln -sfn ".claude/skills" "${target}/skills"
            if ! grep -qxF -e '/skills' "${exclude_file}"; then
                printf '/skills\n' >> "${exclude_file}"
            fi
        fi

        if [ ! -f "${target}/plugin.json" ]; then
            python3 - "${target}/plugin.json" "${name}" "${desc}" << 'PYEOF'
import json, pathlib, sys

out_path, p_name, p_desc = sys.argv[1:4]
payload = {"name": p_name, "description": p_desc}
pathlib.Path(out_path).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
PYEOF
            if ! grep -qxF -e '/plugin.json' "${exclude_file}"; then
                printf '/plugin.json\n' >> "${exclude_file}"
            fi
        fi

        if [ -f "${target}/plugin.json" ] && [ -d "${target}/skills" ]; then
            echo "[OK] Plugin ready: ${name} -> ${target}"
        else
            echo "[WARN] Plugin ${name} synced to ${target} but missing plugin.json or skills/." >&2
        fi
    done <<< "${plugin_spec}"

    if [ "$failed" -ne 0 ]; then
        return 1
    fi
}

# ------------------------------------------------------------------------------
# Main Execution Orchestrator
# ------------------------------------------------------------------------------
main() {
    parse_args "$@"
    check_prereqs

    # Immediate exit on validate mode without mutating configs or symlinks
    if [ "$VALIDATE" = true ]; then
        validate_configs
        exit 0
    fi

    # Environment Loading and Workspace Registration
    load_and_register_env

    echo "[INSTALL] Installing Antigravity CLI configuration and symlinks..."

    # Ensure target parent directories exist
    if [ "$DRY_RUN" = false ]; then
        mkdir -p "${AGY_CLI_DIR}"
        mkdir -p "${AGY_CONFIG_DIR}"
        mkdir -p "${SCRIPT_DIR}/.agents"
        chmod +x "${SCRIPT_DIR}/statusline/statusline.sh"
        for script in "${SCRIPT_DIR}/hooks/scripts"/*.sh "${SCRIPT_DIR}/hooks/scripts"/*.py "${SCRIPT_DIR}/skills"/*/scripts/*.py; do
            if [ -e "${script}" ]; then
                chmod +x "${script}"
            fi
        done
    else
        echo "[DRY-RUN] Directory scaffolding: ${AGY_CLI_DIR}, ${AGY_CONFIG_DIR}, ${SCRIPT_DIR}/.agents"
    fi

    # 1. Materialize local configs into gitignored .local/ and link settings + MCP
    materialize_configs
    create_symlink "${SCRIPT_DIR}/.local/settings.json" "${AGY_CLI_DIR}/settings.json"
    create_symlink "${SCRIPT_DIR}/.local/mcp_config.json" "${AGY_CONFIG_DIR}/mcp_config.json"

    # 2. Global SessionStart auto-discovery hook (zero-copy external conventions)
    if [ "$DRY_RUN" = true ] || [ -f "${SCRIPT_DIR}/.local/global-hooks.json" ]; then
        if [ -f "${SCRIPT_DIR}/hooks/global-hooks.json" ] || [ -f "${SCRIPT_DIR}/.local/global-hooks.json" ]; then
            create_symlink "${SCRIPT_DIR}/.local/global-hooks.json" "${AGY_CONFIG_DIR}/hooks.json"
        fi
    fi

    # 3. Global skills, rules, and agents directories
    for dir in skills rules agents; do
        if [ -d "${SCRIPT_DIR}/${dir}" ]; then
            create_symlink "${SCRIPT_DIR}/${dir}" "${AGY_CONFIG_DIR}/${dir}"
        elif [ -d "${SCRIPT_DIR}/.agents/${dir}" ]; then
            create_symlink "${SCRIPT_DIR}/.agents/${dir}" "${AGY_CONFIG_DIR}/${dir}"
        fi
    done

    # 4. Workspace MCP wiring + cleanup of retired workspace hook artifacts
    if [ "$DRY_RUN" = true ] || [ -f "${SCRIPT_DIR}/.local/mcp_config.json" ]; then
        if [ -f "${SCRIPT_DIR}/mcp/mcp_config.json" ] || [ -f "${SCRIPT_DIR}/.local/mcp_config.json" ]; then
            create_symlink "${SCRIPT_DIR}/.local/mcp_config.json" "${SCRIPT_DIR}/.agents/mcp_config.json"
        fi
    fi
    for stale_file in "${SCRIPT_DIR}/.agents/hooks.json" "${SCRIPT_DIR}/.local/hooks.json"; do
        if [ -e "${stale_file}" ] || [ -L "${stale_file}" ]; then
            if [ "$DRY_RUN" = true ]; then
                echo "[DRY-RUN] Remove stale hook artifact: ${stale_file}"
            else
                rm -f "${stale_file}"
                echo "[CLEANUP] Removed stale hook artifact: ${stale_file}"
            fi
        fi
    done

    if [ "$INSTALL_PLUGINS" = true ]; then
        sync_plugins
    fi

    echo ""
    echo "[SUCCESS] Antigravity CLI configuration setup completed successfully."
}

main "$@"
