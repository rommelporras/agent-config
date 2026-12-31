# shellcheck shell=bash
# shellcheck disable=SC2034
# Command substitution scanners shared by bash-write-protect.sh.
# Results are returned via _BWP_SUBST_CMD and _BWP_SUBST_NEXT_I so callers can
# copy them into local variables before recursing into analyze_command_string.

_BWP_SUBST_CMD=""
_BWP_SUBST_NEXT_I=0

_scan_double_quoted_cmdsub() {
  local str="$1"
  local start_i="$2"
  local len=${#str}
  local sub_i=$start_i
  local sub_depth=1
  local sub_quote=""
  local sub_cmd=""
  local sub_word=""
  local sub_prev_delim=1
  local case_depth=0
  local in_case_pat=0
  local awaiting_case_in=0

  # Tracks quotes, # comments, and case/in/)/;;/esac patterns so ')' does not close early.
  while [[ $sub_i -lt $len && $sub_depth -gt 0 ]]; do
    local sub_char="${str:$sub_i:1}"
    local sub_next=""
    if [[ $((sub_i + 1)) -lt $len ]]; then
      sub_next="${str:$((sub_i + 1)):1}"
    fi
    if [[ "$sub_quote" == "'" ]]; then
      [[ "$sub_char" == "'" ]] && sub_quote=""
      sub_cmd+="$sub_char"
      sub_i=$((sub_i + 1))
      sub_prev_delim=0
    elif [[ "$sub_quote" == '"' ]]; then
      if [[ "$sub_char" == "\\" && -n "$sub_next" ]]; then
        sub_cmd+="${sub_char}${sub_next}"
        sub_i=$((sub_i + 2))
      else
        [[ "$sub_char" == '"' ]] && sub_quote=""
        sub_cmd+="$sub_char"
        sub_i=$((sub_i + 1))
      fi
      sub_prev_delim=0
    else
      if [[ "$sub_char" == "#" && $sub_prev_delim -eq 1 ]]; then
        while [[ $sub_i -lt $len && "${str:$sub_i:1}" != $'\n' ]]; do
          sub_cmd+="${str:$sub_i:1}"
          sub_i=$((sub_i + 1))
        done
        continue
      fi
      if [[ "$sub_char" == "\\" && -n "$sub_next" ]]; then
        sub_word=""
        sub_cmd+="${sub_char}${sub_next}"
        sub_i=$((sub_i + 2))
        sub_prev_delim=0
      elif [[ "$sub_char" == "'" || "$sub_char" == '"' ]]; then
        sub_word=""
        sub_quote="$sub_char"
        sub_cmd+="$sub_char"
        sub_i=$((sub_i + 1))
        sub_prev_delim=0
      elif [[ "$sub_char" =~ [A-Za-z0-9_] ]]; then
        sub_word+="$sub_char"
        sub_cmd+="$sub_char"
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
        if [[ "$sub_char" == ";" && "$sub_next" == ";" && $case_depth -gt 0 ]]; then
          in_case_pat=1
          sub_cmd+=";;"
          sub_i=$((sub_i + 2))
          sub_prev_delim=1
          continue
        elif [[ "$sub_char" == ";" && "$sub_next" == "&" && $case_depth -gt 0 ]]; then
          in_case_pat=1
          sub_cmd+=";&"
          sub_i=$((sub_i + 2))
          sub_prev_delim=1
          continue
        elif [[ "$sub_char" == "(" ]]; then
          if [[ $in_case_pat -eq 0 ]]; then
            sub_depth=$((sub_depth + 1))
          fi
          sub_cmd+="$sub_char"
          sub_i=$((sub_i + 1))
          sub_prev_delim=1
        elif [[ "$sub_char" == ")" ]]; then
          if [[ $in_case_pat -eq 1 ]]; then
            in_case_pat=0
            sub_cmd+="$sub_char"
          else
            sub_depth=$((sub_depth - 1))
            if [[ $sub_depth -gt 0 ]]; then
              sub_cmd+="$sub_char"
            fi
          fi
          sub_i=$((sub_i + 1))
          sub_prev_delim=1
        else
          sub_cmd+="$sub_char"
          if [[ "$sub_char" == " " || "$sub_char" == $'\t' || "$sub_char" == $'\n' || "$sub_char" == $'\r' || "$sub_char" == ";" || "$sub_char" == "|" || "$sub_char" == "&" ]]; then
            sub_prev_delim=1
          else
            sub_prev_delim=0
          fi
          sub_i=$((sub_i + 1))
        fi
      fi
    fi
  done

  _BWP_SUBST_CMD="$sub_cmd"
  _BWP_SUBST_NEXT_I=$sub_i
}

_scan_backtick_cmdsub() {
  local str="$1"
  local start_i="$2"
  local len=${#str}
  local bt_i=$start_i
  local bt_cmd=""

  while [[ $bt_i -lt $len ]]; do
    local bt_char="${str:$bt_i:1}"
    local bt_next=""
    if [[ $((bt_i + 1)) -lt $len ]]; then
      bt_next="${str:$((bt_i + 1)):1}"
    fi
    if [[ "$bt_char" == "\\" && -n "$bt_next" ]]; then
      bt_cmd+="$bt_next"
      bt_i=$((bt_i + 2))
    elif [[ "$bt_char" == '`' ]]; then
      bt_i=$((bt_i + 1))
      break
    else
      bt_cmd+="$bt_char"
      bt_i=$((bt_i + 1))
    fi
  done

  _BWP_SUBST_CMD="$bt_cmd"
  _BWP_SUBST_NEXT_I=$bt_i
}
