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

if ! SCRIPT_PATH="$(readlink -f -- "${BASH_SOURCE[0]}" 2>/dev/null)" || [[ -z "$SCRIPT_PATH" ]]; then
  echo "BLOCKED: failed to resolve bash-write-protect.sh path." >&2
  exit 2
fi
if ! HOOK_DIR="$(cd "$(dirname -- "$SCRIPT_PATH")" 2>/dev/null && pwd -P)" || [[ -z "$HOOK_DIR" ]]; then
  echo "BLOCKED: failed to resolve bash-write-protect.sh directory." >&2
  exit 2
fi
for _bwp_lib in "${HOOK_DIR}/lib/bash_write_protect_paths.sh" "${HOOK_DIR}/lib/bash_write_protect_segments.sh"; do
  if [[ ! -f "$_bwp_lib" || ! -r "$_bwp_lib" ]]; then
    echo "BLOCKED: missing or unreadable helper library: ${_bwp_lib}" >&2
    exit 2
  fi
done
# shellcheck source=lib/bash_write_protect_paths.sh
if ! source "${HOOK_DIR}/lib/bash_write_protect_paths.sh"; then
  echo "BLOCKED: failed to load bash_write_protect_paths.sh." >&2
  exit 2
fi
# shellcheck source=lib/bash_write_protect_segments.sh
if ! source "${HOOK_DIR}/lib/bash_write_protect_segments.sh"; then
  echo "BLOCKED: failed to load bash_write_protect_segments.sh." >&2
  exit 2
fi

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
      elif [[ "$ch" == "$" && "$next" == "(" ]]; then
        # Extract double-quoted $(...) command substitution and inspect recursively.
        # Tracks quotes, # comments, and case/in/)/;;/esac patterns so ')' does not close early.
        local sub_i=$((i + 2))
        local sub_depth=1
        local sub_quote=""
        local sub_cmd=""
        local sub_word=""
        local sub_prev_delim=1
        local case_depth=0
        local in_case_pat=0
        local awaiting_case_in=0
        while [[ $sub_i -lt $len && $sub_depth -gt 0 ]]; do
          local sc="${str:$sub_i:1}"
          local sn=""
          if [[ $((sub_i + 1)) -lt $len ]]; then
            sn="${str:$((sub_i + 1)):1}"
          fi
          if [[ "$sub_quote" == "'" ]]; then
            [[ "$sc" == "'" ]] && sub_quote=""
            sub_cmd+="$sc"
            sub_i=$((sub_i + 1))
            sub_prev_delim=0
          elif [[ "$sub_quote" == '"' ]]; then
            if [[ "$sc" == "\\" && -n "$sn" ]]; then
              sub_cmd+="${sc}${sn}"
              sub_i=$((sub_i + 2))
            else
              [[ "$sc" == '"' ]] && sub_quote=""
              sub_cmd+="$sc"
              sub_i=$((sub_i + 1))
            fi
            sub_prev_delim=0
          else
            if [[ "$sc" == "#" && $sub_prev_delim -eq 1 ]]; then
              while [[ $sub_i -lt $len && "${str:$sub_i:1}" != $'\n' ]]; do
                sub_cmd+="${str:$sub_i:1}"
                sub_i=$((sub_i + 1))
              done
              continue
            fi
            if [[ "$sc" == "\\" && -n "$sn" ]]; then
              sub_word=""
              sub_cmd+="${sc}${sn}"
              sub_i=$((sub_i + 2))
              sub_prev_delim=0
            elif [[ "$sc" == "'" || "$sc" == '"' ]]; then
              sub_word=""
              sub_quote="$sc"
              sub_cmd+="$sc"
              sub_i=$((sub_i + 1))
              sub_prev_delim=0
            elif [[ "$sc" =~ [A-Za-z0-9_] ]]; then
              sub_word+="$sc"
              sub_cmd+="$sc"
              sub_i=$((sub_i + 1))
              sub_prev_delim=0
            else
              if [[ -n "$sub_word" ]]; then
                case "$sub_word" in
                  "case")
                    case_depth=$((case_depth + 1))
                    awaiting_case_in=1
                    ;;
                  "in")
                    if [[ $awaiting_case_in -eq 1 && $case_depth -gt 0 ]]; then
                      awaiting_case_in=0
                      in_case_pat=1
                    fi
                    ;;
                  "esac")
                    if [[ $case_depth -gt 0 ]]; then
                      case_depth=$((case_depth - 1))
                      in_case_pat=0
                      awaiting_case_in=0
                    fi
                    ;;
                esac
                sub_word=""
              fi
              if [[ "$sc" == ";" && "$sn" == ";" && $case_depth -gt 0 ]]; then
                in_case_pat=1
                sub_cmd+=";;"
                sub_i=$((sub_i + 2))
                sub_prev_delim=1
                continue
              elif [[ "$sc" == ";" && "$sn" == "&" && $case_depth -gt 0 ]]; then
                in_case_pat=1
                sub_cmd+=";&"
                sub_i=$((sub_i + 2))
                sub_prev_delim=1
                continue
              elif [[ "$sc" == "(" ]]; then
                if [[ $in_case_pat -eq 0 ]]; then
                  sub_depth=$((sub_depth + 1))
                fi
                sub_cmd+="$sc"
                sub_i=$((sub_i + 1))
                sub_prev_delim=1
              elif [[ "$sc" == ")" ]]; then
                if [[ $in_case_pat -eq 1 ]]; then
                  in_case_pat=0
                  sub_cmd+="$sc"
                else
                  sub_depth=$((sub_depth - 1))
                  if [[ $sub_depth -gt 0 ]]; then
                    sub_cmd+="$sc"
                  fi
                fi
                sub_i=$((sub_i + 1))
                sub_prev_delim=1
              else
                sub_cmd+="$sc"
                if [[ "$sc" == " " || "$sc" == $'\t' || "$sc" == $'\n' || "$sc" == $'\r' || "$sc" == ";" || "$sc" == "|" || "$sc" == "&" ]]; then
                  sub_prev_delim=1
                else
                  sub_prev_delim=0
                fi
                sub_i=$((sub_i + 1))
              fi
            fi
          fi
        done
        if [[ -n "$sub_cmd" ]]; then
          analyze_command_string "$sub_cmd" $((DEPTH + 1))
        fi
        current+="\$(${sub_cmd})"
        i=$sub_i
        continue
      elif [[ "$ch" == '`' ]]; then
        local bt_i=$((i + 1))
        local bt_cmd=""
        while [[ $bt_i -lt $len ]]; do
          local bc="${str:$bt_i:1}"
          local bn=""
          if [[ $((bt_i + 1)) -lt $len ]]; then
            bn="${str:$((bt_i + 1)):1}"
          fi
          if [[ "$bc" == "\\" && -n "$bn" ]]; then
            bt_cmd+="$bn"
            bt_i=$((bt_i + 2))
          elif [[ "$bc" == '`' ]]; then
            bt_i=$((bt_i + 1))
            break
          else
            bt_cmd+="$bc"
            bt_i=$((bt_i + 1))
          fi
        done
        if [[ -n "$bt_cmd" ]]; then
          analyze_command_string "$bt_cmd" $((DEPTH + 1))
        fi
        current+="\`${bt_cmd}\`"
        i=$bt_i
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
      '`')
        local bt_i=$((i + 1))
        local bt_cmd=""
        while [[ $bt_i -lt $len ]]; do
          local bc="${str:$bt_i:1}"
          local bn=""
          if [[ $((bt_i + 1)) -lt $len ]]; then
            bn="${str:$((bt_i + 1)):1}"
          fi
          if [[ "$bc" == "\\" && -n "$bn" ]]; then
            bt_cmd+="$bn"
            bt_i=$((bt_i + 2))
          elif [[ "$bc" == '`' ]]; then
            bt_i=$((bt_i + 1))
            break
          else
            bt_cmd+="$bc"
            bt_i=$((bt_i + 1))
          fi
        done
        if [[ -n "$bt_cmd" ]]; then
          analyze_command_string "$bt_cmd" $((DEPTH + 1))
        fi
        current+="\`${bt_cmd}\`"
        has_token=1
        i=$bt_i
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
