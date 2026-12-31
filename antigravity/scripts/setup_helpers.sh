# shellcheck shell=bash
# shellcheck disable=SC2034,SC2154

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
        echo "[OK] agy detected: $(command -v agy)"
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
