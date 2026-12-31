#!/usr/bin/env bash

set -euo pipefail

DRY_RUN=false
FORCE=false
BACKUP=true
VALIDATE=false
INSTALL_PLUGINS=false
MATERIALIZE_ONLY=false
WORK_DIR=""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GEMINI_HOME="${HOME}/.gemini"
AGY_CLI_DIR="${GEMINI_HOME}/antigravity-cli"
AGY_CONFIG_DIR="${GEMINI_HOME}/config"
AGY_PLUGINS_DIR="${AGY_CONFIG_DIR}/plugins"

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
  -v, --validate          Validate syntax, permissions patterns, and script integrity
  -m, --materialize-only  Generate .local/ configs without modifying ~/.gemini/ symlinks
  -p, --plugins           Install or update third-party plugins into ~/.gemini/config/plugins/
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
            -m|--materialize-only)
                MATERIALIZE_ONLY=true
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

# shellcheck source=scripts/setup_helpers.sh
source "${SCRIPT_DIR}/scripts/setup_helpers.sh"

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

main() {
    parse_args "$@"

    # Prevent clobbering root setup.sh's per-skill symlinks and pinned MCP config inside agent-config.
    if [ -f "${SCRIPT_DIR}/../setup.sh" ] && [ -d "${SCRIPT_DIR}/../shared/skills" ] \
       && [ "$VALIDATE" = false ] && [ "$MATERIALIZE_ONLY" = false ] \
       && [ "$INSTALL_PLUGINS" = false ]; then
        echo "[ERROR] Inside agent-config, run ../setup.sh to link ~/.gemini/ and ~/.codex/, or use ./setup.sh --materialize-only for .local/ generation." >&2
        exit 1
    fi

    check_prereqs

    if [ "$VALIDATE" = true ]; then
        validate_configs
        exit 0
    fi

    load_and_register_env

    if [ "$MATERIALIZE_ONLY" = true ]; then
        materialize_configs
        exit 0
    fi

    if [ "$INSTALL_PLUGINS" = true ] && [ -f "${SCRIPT_DIR}/../setup.sh" ] && [ -d "${SCRIPT_DIR}/../shared/skills" ]; then
        sync_plugins
        exit 0
    fi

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
