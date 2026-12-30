# shellcheck shell=bash
# shellcheck disable=SC2034,SC2154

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
