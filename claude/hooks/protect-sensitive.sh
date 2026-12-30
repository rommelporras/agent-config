#!/usr/bin/env bash
# PreToolUse hook — blocks writes to sensitive files on ALL projects.
# Project-level hooks in .claude/settings.json add project-specific patterns on top.
#
# Claude Code calls this before Write and Edit tool uses.
# Exit 2 = block the tool call and show error to user.

if ! command -v jq >/dev/null 2>&1; then
  echo "BLOCKED: jq is required by protect-sensitive.sh." >&2
  exit 2
fi

INPUT=$(cat)
if ! FILE=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // ""' 2>/dev/null); then
  echo "BLOCKED: failed to parse tool input JSON." >&2
  exit 2
fi

# Bail early if no file path (non-file tool calls)
if [[ -z "$FILE" ]]; then
  exit 0
fi

normalize_path() {
  local raw="$1"
  local is_abs=0
  local rest="$raw"
  case "$raw" in
    /*)
      is_abs=1
      rest="${raw#/}"
      ;;
  esac
  local -a stack=()
  local seg=""
  while [[ -n "$rest" ]]; do
    if [[ "$rest" == */* ]]; then
      seg="${rest%%/*}"
      rest="${rest#*/}"
    else
      seg="$rest"
      rest=""
    fi
    if [[ -z "$seg" || "$seg" == "." ]]; then
      continue
    elif [[ "$seg" == ".." ]]; then
      if [[ ${#stack[@]} -gt 0 && "${stack[$((${#stack[@]} - 1))]}" != ".." ]]; then
        unset 'stack[${#stack[@]}-1]'
      elif [[ $is_abs -eq 0 ]]; then
        stack+=("..")
      fi
    else
      stack+=("$seg")
    fi
  done
  local joined="" item
  for item in "${stack[@]}"; do
    if [[ -z "$joined" ]]; then
      joined="$item"
    else
      joined="${joined}/${item}"
    fi
  done
  if [[ $is_abs -eq 1 ]]; then
    printf '/%s' "$joined"
  else
    printf '%s' "$joined"
  fi
}

NORM_PATH=$(normalize_path "$FILE")
BASE=$(basename -- "$NORM_PATH")

case "$NORM_PATH" in
  */.aws/credentials|.aws/credentials|*/.ssh/*|.ssh/*|*/.claude/hooks/*|.claude/hooks/*)
    echo "BLOCKED: '$FILE' is inside a protected credential or hook path." >&2
    echo "Edit this file manually in your terminal." >&2
    exit 2
    ;;
esac

case "$BASE" in
  .env.example|.env.template)
    exit 0
    ;;
  .env|.env.*|*.pem|*.key|credentials.json|.credentials.json|.git-credentials|id_rsa|id_ed25519|id_ecdsa|authorized_keys)
    echo "BLOCKED: '$FILE' matches sensitive file pattern '$BASE'." >&2
    echo "Edit this file manually in your terminal." >&2
    exit 2
    ;;
esac

exit 0
