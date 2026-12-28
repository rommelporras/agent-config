#!/usr/bin/env bash
# PreToolUse hook — blocks Bash commands that write to sensitive files or run
# universally destructive operations.
# Fires on the Bash tool; companion to protect-sensitive.sh (Write/Edit).
#
# Exit 2 = block the tool call and show error to user.

if ! command -v jq >/dev/null 2>&1; then
  echo "BLOCKED: jq is required by bash-write-protect.sh." >&2
  exit 2
fi

INPUT=$(cat)
if ! COMMAND=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // ""' 2>/dev/null); then
  echo "BLOCKED: failed to parse tool input JSON." >&2
  exit 2
fi

if [[ -z "$COMMAND" ]]; then
  exit 0
fi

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
  base="${target##*/}"
  case "$base" in
    .env.example|.env.template)
      return 1
      ;;
    .env|.env.*|*.pem|credentials.json|.credentials.json|id_rsa|id_ed25519|id_ecdsa)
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
  norm=$(normalize_path "$raw")
  case "$norm" in
    /|/.|/..|/\*|"$tilde"|"$tilde/"\*|\$HOME|\$\{HOME\}|\$HOME/\*|\$\{HOME\}/\*)
      return 0
      ;;
  esac
  return 1
}

block_msg() {
  echo "BLOCKED: $1" >&2
  exit 2
}

check_segment() {
  local -a raw_tokens=("$@")
  local -a tokens=()
  local idx=0
  local count=${#raw_tokens[@]}

  while [[ $idx -lt $count ]]; do
    local tok="${raw_tokens[$idx]}"
    if [[ "$tok" == "__REDIR__" ]]; then
      idx=$((idx + 1))
      if [[ $idx -lt $count ]]; then
        local target="${raw_tokens[$idx]}"
        if is_sensitive_path "$target"; then
          block_msg "Command writes to sensitive file '$target'. Edit this file manually in your terminal."
        fi
        if is_dangerous_device_path "$target"; then
          block_msg "Destructive disk device write detected: '$target'."
        fi
      fi
      idx=$((idx + 1))
      continue
    fi
    tokens+=("$tok")
    idx=$((idx + 1))
  done

  [[ ${#tokens[@]} -eq 0 ]] && return 0

  # Strip leading environment variable assignments (VAR=val)
  local pos=0
  while [[ $pos -lt ${#tokens[@]} ]] && [[ "${tokens[$pos]}" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; do
    pos=$((pos + 1))
  done
  [[ $pos -ge ${#tokens[@]} ]] && return 0

  # Unwrap common command wrappers (sudo, env, command, exec, nohup, nice, time)
  while [[ $pos -lt ${#tokens[@]} ]]; do
    local wrapper="${tokens[$pos]##*/}"
    case "$wrapper" in
      sudo)
        pos=$((pos + 1))
        while [[ $pos -lt ${#tokens[@]} ]]; do
          local opt="${tokens[$pos]}"
          case "$opt" in
            --)
              pos=$((pos + 1))
              break
              ;;
            -u|-g|-h|-p|-r|-t|-C|-T|-D|-R)
              pos=$((pos + 2))
              ;;
            -*)
              pos=$((pos + 1))
              ;;
            *=*)
              pos=$((pos + 1))
              ;;
            *)
              break
              ;;
          esac
        done
        ;;
      env)
        pos=$((pos + 1))
        while [[ $pos -lt ${#tokens[@]} ]]; do
          local opt="${tokens[$pos]}"
          case "$opt" in
            --)
              pos=$((pos + 1))
              break
              ;;
            -u|-C|--unset|--chdir)
              pos=$((pos + 2))
              ;;
            -S|--split-string)
              pos=$((pos + 1))
              if [[ $pos -lt ${#tokens[@]} ]]; then
                analyze_command_string "${tokens[$pos]}" $((DEPTH + 1))
              fi
              pos=$((pos + 1))
              ;;
            -*)
              pos=$((pos + 1))
              ;;
            *=*)
              pos=$((pos + 1))
              ;;
            *)
              break
              ;;
          esac
        done
        ;;
      command)
        pos=$((pos + 1))
        while [[ $pos -lt ${#tokens[@]} ]]; do
          case "${tokens[$pos]}" in
            -p|-v|-V) pos=$((pos + 1)) ;;
            --) pos=$((pos + 1)); break ;;
            *) break ;;
          esac
        done
        ;;
      exec)
        pos=$((pos + 1))
        while [[ $pos -lt ${#tokens[@]} ]]; do
          case "${tokens[$pos]}" in
            -a) pos=$((pos + 2)) ;;
            -c|-l) pos=$((pos + 1)) ;;
            --) pos=$((pos + 1)); break ;;
            *) break ;;
          esac
        done
        ;;
      nice)
        pos=$((pos + 1))
        while [[ $pos -lt ${#tokens[@]} ]]; do
          local opt="${tokens[$pos]}"
          case "$opt" in
            --)
              pos=$((pos + 1))
              break
              ;;
            -n|--adjustment)
              pos=$((pos + 2))
              ;;
            -n*|--adjustment=*)
              pos=$((pos + 1))
              ;;
            -[0-9]*)
              pos=$((pos + 1))
              ;;
            *)
              break
              ;;
          esac
        done
        ;;
      time)
        pos=$((pos + 1))
        while [[ $pos -lt ${#tokens[@]} ]]; do
          case "${tokens[$pos]}" in
            -p) pos=$((pos + 1)) ;;
            --) pos=$((pos + 1)); break ;;
            *) break ;;
          esac
        done
        ;;
      nohup|builtin)
        pos=$((pos + 1))
        ;;
      *)
        break
        ;;
    esac
  done

  [[ $pos -ge ${#tokens[@]} ]] && return 0

  local cmd_name="${tokens[$pos]##*/}"
  pos=$((pos + 1))

  case "$cmd_name" in
    rm)
      local has_recursive=0
      local end_opts=0
      local -a paths=()
      while [[ $pos -lt ${#tokens[@]} ]]; do
        local arg="${tokens[$pos]}"
        if [[ $end_opts -eq 0 && "$arg" == "--" ]]; then
          end_opts=1
        elif [[ $end_opts -eq 0 && "$arg" == -* && "$arg" != "-" ]]; then
          if [[ "$arg" == "--recursive" ]] || { [[ "$arg" != --* ]] && [[ "$arg" == *[rR]* ]]; }; then
            has_recursive=1
          fi
        else
          paths+=("$arg")
        fi
        pos=$((pos + 1))
      done

      local p
      for p in "${paths[@]}"; do
        local norm
        norm=$(normalize_path "$p")
        if [[ "$norm" == "/*" ]] || { [[ $has_recursive -eq 1 ]] && is_root_or_home_target "$p"; }; then
          block_msg "Destructive rm command targeting '$p' is blocked."
        fi
      done
      ;;
    chmod)
      local has_recursive=0
      local end_opts=0
      local -a args=()
      while [[ $pos -lt ${#tokens[@]} ]]; do
        local arg="${tokens[$pos]}"
        if [[ $end_opts -eq 0 && "$arg" == "--" ]]; then
          end_opts=1
        elif [[ $end_opts -eq 0 && "$arg" == -* && "$arg" != "-" ]]; then
          if [[ "$arg" == "--recursive" ]] || { [[ "$arg" != --* ]] && [[ "$arg" == *R* ]]; }; then
            has_recursive=1
          fi
        else
          args+=("$arg")
        fi
        pos=$((pos + 1))
      done
      if [[ $has_recursive -eq 1 && ${#args[@]} -ge 2 ]]; then
        local mode="${args[0]}"
        local idx_a=1
        if [[ "$mode" == *777* ]]; then
          while [[ $idx_a -lt ${#args[@]} ]]; do
            local norm
            norm=$(normalize_path "${args[$idx_a]}")
            if [[ "$norm" == "/" || "$norm" == "/*" ]]; then
              block_msg "Destructive recursive chmod 777 on '${args[$idx_a]}' is blocked."
            fi
            idx_a=$((idx_a + 1))
          done
        fi
      fi
      ;;
    mkfs|mkfs.*)
      block_msg "Filesystem formatting command '$cmd_name' is blocked."
      ;;
    dd)
      while [[ $pos -lt ${#tokens[@]} ]]; do
        local arg="${tokens[$pos]}"
        if [[ "$arg" == if=* ]]; then
          local if_val
          if_val=$(normalize_path "${arg#if=}")
          if [[ "$if_val" == /dev/* ]]; then
            block_msg "Destructive dd device operation '$arg' is blocked."
          fi
        elif [[ "$arg" == of=* ]]; then
          local of_val="${arg#of=}"
          if is_dangerous_device_path "$of_val"; then
            block_msg "Destructive dd device operation '$arg' is blocked."
          fi
        fi
        pos=$((pos + 1))
      done
      ;;
    tee)
      local end_opts=0
      while [[ $pos -lt ${#tokens[@]} ]]; do
        local arg="${tokens[$pos]}"
        if [[ $end_opts -eq 0 && "$arg" == "--" ]]; then
          end_opts=1
        elif [[ $end_opts -eq 0 && "$arg" == -* && "$arg" != "-" ]]; then
          :
        else
          if is_sensitive_path "$arg"; then
            block_msg "tee writes to sensitive file '$arg'. Edit this file manually in your terminal."
          fi
          if is_dangerous_device_path "$arg"; then
            block_msg "Destructive disk device write via tee detected: '$arg'."
          fi
        fi
        pos=$((pos + 1))
      done
      ;;
    git)
      while [[ $pos -lt ${#tokens[@]} ]]; do
        local arg="${tokens[$pos]}"
        case "$arg" in
          -C|-c|--git-dir|--work-tree|--namespace|--super-prefix|--exec-path|--config-env)
            pos=$((pos + 2))
            ;;
          --git-dir=*|--work-tree=*|--namespace=*|--super-prefix=*|--exec-path=*|--config-env=*)
            pos=$((pos + 1))
            ;;
          -*)
            pos=$((pos + 1))
            ;;
          push)
            block_msg "git push is not allowed. Use /push or run git push manually in your terminal."
            ;;
          *)
            break
            ;;
        esac
      done
      ;;
    sh|bash|zsh|dash|ksh)
      local want_cmd=0
      while [[ $pos -lt ${#tokens[@]} ]]; do
        local arg="${tokens[$pos]}"
        if [[ $want_cmd -eq 1 ]]; then
          analyze_command_string "$arg" $((DEPTH + 1))
          break
        fi
        if [[ "$arg" == "-c" ]] || { [[ "$arg" == -* && "$arg" != --* ]] && [[ "$arg" == *c* ]]; }; then
          want_cmd=1
        elif [[ "$arg" == "--" ]]; then
          break
        elif [[ "$arg" != -* ]]; then
          break
        fi
        pos=$((pos + 1))
      done
      ;;
    eval)
      if [[ $pos -lt ${#tokens[@]} ]]; then
        local joined="${tokens[*]:$pos}"
        analyze_command_string "$joined" $((DEPTH + 1))
      fi
      ;;
  esac
}

analyze_command_string() {
  local str="$1"
  local DEPTH="${2:-0}"
  [[ $DEPTH -gt 5 ]] && return 0

  # Fork bomb detection regardless of spacing
  local compact="${str//[[:space:]]/}"
  if [[ "$compact" == *":(){:|:&};:"* ]]; then
    block_msg "Fork bomb pattern detected."
  fi

  local len=${#str}
  local i=0
  local quote=""
  local param_brace_depth=0
  local current=""
  local has_token=0
  local -a segment=()

  flush_token() {
    if [[ $has_token -eq 1 ]]; then
      segment+=("$current")
      current=""
      has_token=0
    fi
  }

  flush_segment() {
    flush_token
    if [[ ${#segment[@]} -gt 0 ]]; then
      check_segment "${segment[@]}"
      segment=()
    fi
  }

  while [[ $i -lt $len ]]; do
    local ch="${str:$i:1}"
    local next=""
    if [[ $((i + 1)) -lt $len ]]; then
      next="${str:$((i + 1)):1}"
    fi

    if [[ "$quote" == "'" ]]; then
      if [[ "$ch" == "'" ]]; then
        quote=""
      else
        current+="$ch"
      fi
      i=$((i + 1))
      continue
    fi

    if [[ "$quote" == '"' ]]; then
      if [[ "$ch" == '"' ]]; then
        quote=""
        i=$((i + 1))
        continue
      elif [[ "$ch" == "\\" && -n "$next" ]]; then
        current+="$next"
        i=$((i + 2))
        continue
      else
        current+="$ch"
        i=$((i + 1))
        continue
      fi
    fi

    # Inside ${...} parameter expansion: keep intact in current token
    if [[ $param_brace_depth -gt 0 ]]; then
      case "$ch" in
        "'"|'"')
          quote="$ch"
          has_token=1
          i=$((i + 1))
          ;;
        "\\")
          if [[ -n "$next" ]]; then
            current+="$next"
            has_token=1
            i=$((i + 2))
          else
            i=$((i + 1))
          fi
          ;;
        "{")
          current+="$ch"
          param_brace_depth=$((param_brace_depth + 1))
          i=$((i + 1))
          ;;
        "}")
          current+="$ch"
          param_brace_depth=$((param_brace_depth - 1))
          i=$((i + 1))
          ;;
        *)
          current+="$ch"
          i=$((i + 1))
          ;;
      esac
      continue
    fi

    # Unquoted context
    case "$ch" in
      "$" )
        if [[ "$next" == "{" ]]; then
          current+="\${"
          has_token=1
          param_brace_depth=1
          i=$((i + 2))
        else
          current+="$ch"
          has_token=1
          i=$((i + 1))
        fi
        ;;
      "'"|'"')
        quote="$ch"
        has_token=1
        i=$((i + 1))
        ;;
      "\\")
        if [[ -n "$next" ]]; then
          current+="$next"
          has_token=1
          i=$((i + 2))
        else
          i=$((i + 1))
        fi
        ;;
      " "|$'\t'|$'\r')
        flush_token
        i=$((i + 1))
        ;;
      $'\n'|";"| "(" | ")")
        flush_segment
        i=$((i + 1))
        ;;
      "{"|"}")
        if [[ $has_token -eq 0 ]]; then
          flush_segment
        else
          current+="$ch"
          has_token=1
        fi
        i=$((i + 1))
        ;;
      "|")
        flush_segment
        if [[ "$next" == "|" ]]; then
          i=$((i + 2))
        else
          i=$((i + 1))
        fi
        ;;
      "&")
        if [[ "$next" == ">" ]]; then
          flush_token
          segment+=("__REDIR__")
          if [[ $((i + 2)) -lt $len && "${str:$((i + 2)):1}" == ">" ]]; then
            i=$((i + 3))
          else
            i=$((i + 2))
          fi
        elif [[ "$next" == "&" ]]; then
          flush_segment
          i=$((i + 2))
        else
          flush_segment
          i=$((i + 1))
        fi
        ;;
      ">")
        if [[ "$next" == "&" ]]; then
          # fd duplication like 2>&1, not a file write target
          flush_token
          i=$((i + 2))
        else
          # Drop standalone fd number token (e.g. 1>, 2>)
          if [[ $has_token -eq 1 && "$current" =~ ^[0-9]+$ ]]; then
            current=""
            has_token=0
          else
            flush_token
          fi
          segment+=("__REDIR__")
          if [[ "$next" == ">" || "$next" == "|" ]]; then
            i=$((i + 2))
          else
            i=$((i + 1))
          fi
        fi
        ;;
      *)
        current+="$ch"
        has_token=1
        i=$((i + 1))
        ;;
    esac
  done

  flush_segment
}

analyze_command_string "$COMMAND" 0

exit 0
