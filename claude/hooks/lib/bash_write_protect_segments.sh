# shellcheck shell=bash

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
          if is_sensitive_path "$of_val"; then
            block_msg "dd writes to sensitive file '$of_val'. Edit this file manually in your terminal."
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
        case "$arg" in
          --)
            pos=$((pos + 1))
            break
            ;;
          --rcfile|--init-file)
            pos=$((pos + 2))
            continue
            ;;
          --*)
            pos=$((pos + 1))
            continue
            ;;
          [-+]?*)
            local prefix_ch="${arg:0:1}"
            local opt_idx=1
            local opt_len=${#arg}
            local extra_skip=0
            while [[ $opt_idx -lt $opt_len ]]; do
              local och="${arg:$opt_idx:1}"
              if [[ "$prefix_ch" == "-" && "$och" == "c" ]]; then
                want_cmd=1
              elif [[ "$och" == "o" || "$och" == "O" ]]; then
                extra_skip=$((extra_skip + 1))
              fi
              opt_idx=$((opt_idx + 1))
            done
            pos=$((pos + 1 + extra_skip))
            continue
            ;;
          *)
            break
            ;;
        esac
      done
      if [[ $want_cmd -eq 1 && $pos -lt ${#tokens[@]} ]]; then
        analyze_command_string "${tokens[$pos]}" $((DEPTH + 1))
      fi
      ;;
    eval)
      if [[ $pos -lt ${#tokens[@]} ]]; then
        local joined="${tokens[*]:$pos}"
        analyze_command_string "$joined" $((DEPTH + 1))
      fi
      ;;
  esac
}
