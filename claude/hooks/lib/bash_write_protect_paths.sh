# shellcheck shell=bash

normalize_path() {
  local p="$1"
  [[ -z "$p" ]] && return 0

  local prefix=""
  local rest=""
  local is_abs=0

  local tilde='~'
  case "$p" in
    /*)
      is_abs=1
      rest="${p#/}"
      ;;
    "\${HOME}")
      printf '%s' '${HOME}'
      return 0
      ;;
    "\${HOME}/"*)
      prefix='${HOME}'
      rest="${p#\$\{HOME\}/}"
      ;;
    "\$HOME")
      printf '%s' '$HOME'
      return 0
      ;;
    "\$HOME/"*)
      prefix='$HOME'
      rest="${p#\$HOME/}"
      ;;
    "$tilde")
      printf '%s' "$tilde"
      return 0
      ;;
    "$tilde/"*)
      prefix="$tilde"
      rest="${p#"$tilde/"}"
      ;;
    *)
      rest="$p"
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

  local joined=""
  local item
  for item in "${stack[@]}"; do
    if [[ -z "$joined" ]]; then
      joined="$item"
    else
      joined="${joined}/${item}"
    fi
  done

  if [[ $is_abs -eq 1 ]]; then
    printf '/%s' "$joined"
  elif [[ -n "$prefix" ]]; then
    if [[ -n "$joined" ]]; then
      printf '%s/%s' "$prefix" "$joined"
    else
      printf '%s' "$prefix"
    fi
  else
    if [[ -n "$joined" ]]; then
      printf '%s' "$joined"
    else
      printf '.'
    fi
  fi
}

is_sensitive_path() {
  local target
  target=$(normalize_path "$1")
  local base
  [[ -z "$target" ]] && return 1
  case "$target" in
    */.aws/credentials|.aws/credentials|*/.ssh/*|.ssh/*|*/.claude/hooks/*|.claude/hooks/*)
      return 0
      ;;
  esac
  base="${target##*/}"
  case "$base" in
    .env.example|.env.template)
      return 1
      ;;
    .env|.env.*|*.pem|*.key|credentials.json|.credentials.json|.git-credentials|id_rsa|id_ed25519|id_ecdsa|authorized_keys)
      return 0
      ;;
  esac
  return 1
}

is_dangerous_device_path() {
  local target
  target=$(normalize_path "$1")
  case "$target" in
    /dev/sd*|/dev/nvme*|/dev/hd*|/dev/vd*)
      return 0
      ;;
  esac
  return 1
}

is_root_or_home_target() {
  local raw="$1"
  local norm
  local tilde='~'
  local home_clean="${HOME%/}"
  norm=$(normalize_path "$raw")
  case "$norm" in
    /|/.|/..|/\*|"$tilde"|"$tilde/"\*|\$HOME|\$\{HOME\}|\$HOME/\*|\$\{HOME\}/\*)
      return 0
      ;;
  esac
  if [[ -n "$home_clean" && "$home_clean" != "/" ]]; then
    case "$norm" in
      "$home_clean"|"$home_clean/"\*)
        return 0
        ;;
    esac
  fi
  return 1
}

block_msg() {
  echo "BLOCKED: $1" >&2
  exit 2
}
