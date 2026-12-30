#!/usr/bin/env bash
# PreToolUse hook — blocks Write/Edit if content contains known secret patterns.
# Catches secrets hardcoded into non-sensitive-named files (e.g. constants.ts).
#
# Exit 2 = block the tool call and show error to user.

if ! command -v jq >/dev/null 2>&1; then
  echo "BLOCKED: jq is required by scan-secrets.sh." >&2
  exit 2
fi

INPUT=$(cat)
if ! FILE=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // ""' 2>/dev/null); then
  echo "BLOCKED: failed to parse tool input JSON." >&2
  exit 2
fi

# Extract content: Write uses 'content', Edit uses 'new_string'
if ! CONTENT=$(printf '%s' "$INPUT" | jq -r '.tool_input.content // .tool_input.new_string // ""' 2>/dev/null); then
  echo "BLOCKED: failed to parse tool content JSON." >&2
  exit 2
fi

if [[ -z "$CONTENT" ]]; then
  exit 0
fi

BLOCKED=0

check() {
  local name="$1"
  local pattern="$2"
  if printf '%s' "$CONTENT" | grep -qE -- "$pattern"; then
    echo "BLOCKED: Detected potential ${name} in content being written to '${FILE:-file}'." >&2
    BLOCKED=1
  fi
}

# PEM private keys (RSA, EC, OpenSSH, DSA, encrypted)
check "private key" '-----BEGIN (RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'

# AWS access key IDs (long-term and temporary STS)
check "AWS access key" '(AKIA|ASIA)[0-9A-Z]{16}'

# GitHub personal access tokens (classic and fine-grained)
check "GitHub token" '(gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})'

# GitLab personal access tokens
check "GitLab token" 'glpat-[A-Za-z0-9_-]{6,}'

# Slack tokens
check "Slack token" 'xox[baprs]-[A-Za-z0-9-]{6,}'

# Anthropic API keys
check "Anthropic API key" 'sk-ant-api[0-9]{2}-[A-Za-z0-9_-]{80,}'

# OpenAI project keys (new format)
check "OpenAI API key" 'sk-proj-[A-Za-z0-9_-]{40,}'

if [[ $BLOCKED -eq 1 ]]; then
  echo "Use environment variables or a secret manager instead." >&2
  exit 2
fi

exit 0
