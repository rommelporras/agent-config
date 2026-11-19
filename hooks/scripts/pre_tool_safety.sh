#!/usr/bin/env bash
set -euo pipefail

# Delegate protojson parsing and quote-aware command evaluation to Python 3 for
# cross-platform POSIX portability (no GNU-only grep extensions) and structural flag parsing.
IFS='' read -r -d '' PY_SAFETY_EVAL <<'PYEOF' || true
import json
import os
import re
import shlex
import sys
from typing import List, Optional, Set, Tuple

ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
FORK_BOMB_RE = re.compile(r":\s*\(\s*\)\s*\{[^}]*:\s*\|\s*:[^}]*\}")
REDIR_OP_ONLY_RE = re.compile(r"^(?:[0-9]*[<>]{1,3}|[0-9]*<>|[0-9]*>\||[0-9]*[<>]&|&>>?)$")
REDIR_SELF_RE = re.compile(r"^(?:[0-9]*[<>]&[0-9-]+|[0-9]*>\|\S+|[0-9]*[<>]{1,3}\S+|&>>?\S+)$")
REDIR_CONT_RE = re.compile(r"^(?:[0-9]*|[0-9]*[<>]{1,2}|[0-9]*&|&>)$")

DENY_REASON = "Security Gate: Destructive, protected-branch, or mutating cloud/IaC command blocked by pre_tool_safety.sh."
HOST_DENY_CMDS = {"sudo", "dd", "shutdown", "reboot"}
SHELL_CMDS = {"sh", "bash", "dash", "zsh", "ksh", "ash"}
SHELL_KEYWORDS = {"(", ")", "{", "}", "!", "if", "elif", "then", "else", "while", "until", "do"}
PROTECTED_BRANCHES = {"main", "master", "refs/heads/main", "refs/heads/master"}

GIT_PRE_VALUE_FLAGS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--list-cmds"}
TF_VALUE_FLAGS = {"-chdir"}
KUBECTL_VALUE_FLAGS = {
    "-n", "--namespace", "--context", "--kubeconfig", "--cluster", "--user",
    "-s", "--server", "--token", "-o", "--output", "-f", "--filename",
    "-l", "--selector", "-c", "--container", "--field-selector",
    "--request-timeout", "--as", "--as-group", "--as-uid",
    "--certificate-authority", "--client-certificate", "--client-key",
}
HELM_VALUE_FLAGS = {
    "-n", "--namespace", "--kube-context", "--kubeconfig", "--kube-apiserver",
    "--kube-token", "--registry-config", "--repository-cache", "--repository-config",
}
AWS_VALUE_FLAGS = {
    "--profile", "--region", "--output", "--endpoint-url",
    "--cli-read-timeout", "--cli-connect-timeout", "--ca-bundle",
    "--color", "--query", "--cli-input-json", "--cli-input-yaml",
}
AWS_DENY_PREFIXES = (
    "create-", "delete-", "update-", "put-", "modify-", "terminate-",
    "start-", "stop-", "run-", "register-", "deregister-",
    "enable-", "disable-", "attach-", "detach-", "tag-", "untag-",
)
KUBECTL_DENY_SUBS = {
    "apply", "create", "delete", "edit", "patch", "scale", "exec",
    "drain", "cordon", "taint", "run", "cp", "set", "label", "annotate", "replace",
}
HELM_DENY_SUBS = {"install", "upgrade", "delete", "rollback"}


def read_command_line() -> str:
    raw = sys.stdin.read()
    if not raw.strip():
        return ""
    try:
        payload = json.loads(raw)
    except Exception:
        return ""
    if not isinstance(payload, dict):
        return ""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return ""
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return ""
    cmd_line = args.get("CommandLine", "")
    return cmd_line if isinstance(cmd_line, str) else ""


def strip_quoted_strings(text: str) -> str:
    """Replace single- and double-quoted spans with spaces so pattern checks ignore quoted literals."""
    out: List[str] = []
    in_s = False
    in_d = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_s:
            out.append(" ")
            if ch == "\x27":
                in_s = False
            i += 1
        elif in_d:
            if ch == "\\" and i + 1 < n:
                out.append("  ")
                i += 2
            elif ch == "\"":
                out.append(" ")
                in_d = False
                i += 1
            else:
                out.append(" ")
                i += 1
        else:
            if ch == "\\" and i + 1 < n:
                out.append(text[i : i + 2])
                i += 2
            elif ch == "\x27":
                in_s = True
                out.append(" ")
                i += 1
            elif ch == "\"":
                in_d = True
                out.append(" ")
                i += 1
            else:
                out.append(ch)
                i += 1
    return "".join(out)


def extract_paren_expr(text: str, start_idx: int) -> Tuple[str, int]:
    """Extract balanced (...) body starting at index of `(`; returns (inner, next_idx)."""
    depth = 1
    i = start_idx + 1
    in_s = False
    in_d = False
    n = len(text)
    while i < n and depth > 0:
        ch = text[i]
        if in_s:
            if ch == "\x27":
                in_s = False
        elif in_d:
            if ch == "\\" and i + 1 < n:
                i += 1
            elif ch == "\"":
                in_d = False
        else:
            if ch == "\\" and i + 1 < n:
                i += 1
            elif ch == "\x27":
                in_s = True
            elif ch == "\"":
                in_d = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
        i += 1
    if depth == 0:
        return text[start_idx + 1 : i - 1], i
    return text[start_idx + 1 :], n


def extract_backtick_expr(text: str, start_idx: int, in_double: bool = False) -> Tuple[str, int]:
    """Extract `...` body starting right after opening backtick."""
    i = start_idx + 1
    n = len(text)
    buf: List[str] = []
    escaped_chars = ("\\", "`", "$", "\"") if in_double else ("\\", "`", "$")
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and text[i + 1] in escaped_chars:
            buf.append(text[i + 1])
            i += 2
            continue
        if ch == "`":
            return "".join(buf), i + 1
        buf.append(ch)
        i += 1
    return "".join(buf), n


def collect_segments(command: str) -> Tuple[List[str], List[str]]:
    """Split a shell command on unquoted control operators and collect unsplit subshell/process substitutions."""
    segments: List[str] = []
    current: List[str] = []
    nested_bodies: List[str] = []
    in_s = False
    in_d = False
    i = 0
    n = len(command)

    while i < n:
        ch = command[i]
        if in_s:
            current.append(ch)
            if ch == "\x27":
                in_s = False
            i += 1
            continue

        if in_d:
            if ch == "\\" and i + 1 < n:
                current.append(command[i : i + 2])
                i += 2
                continue
            if ch == "$" and i + 1 < n and command[i + 1] == "(":
                inner, next_i = extract_paren_expr(command, i + 1)
                nested_bodies.append(inner)
                current.append("__sub__")
                i = next_i
                continue
            if ch == "`":
                inner, next_i = extract_backtick_expr(command, i, in_double=True)
                nested_bodies.append(inner)
                current.append("__sub__")
                i = next_i
                continue
            current.append(ch)
            if ch == "\"":
                in_d = False
            i += 1
            continue

        if ch == "\\" and i + 1 < n:
            current.append(command[i : i + 2])
            i += 2
            continue
        if ch == "\x27":
            in_s = True
            current.append(ch)
            i += 1
            continue
        if ch == "\"":
            in_d = True
            current.append(ch)
            i += 1
            continue
        if ch == "$" and i + 1 < n and command[i + 1] == "(":
            inner, next_i = extract_paren_expr(command, i + 1)
            nested_bodies.append(inner)
            current.append("__sub__")
            i = next_i
            continue
        if ch in ("<", ">") and i + 1 < n and command[i + 1] == "(":
            inner, next_i = extract_paren_expr(command, i + 1)
            nested_bodies.append(inner)
            current.append(" __sub__ ")
            i = next_i
            continue
        if ch == "`":
            inner, next_i = extract_backtick_expr(command, i)
            nested_bodies.append(inner)
            current.append("__sub__")
            i = next_i
            continue

        if ch in (";", "\n"):
            seg = "".join(current).strip()
            if seg:
                segments.append(seg)
            current = []
            i += 1
            continue
        if ch == "|":
            if i > 0 and command[i - 1] == ">":
                current.append(ch)
                i += 1
                continue
            seg = "".join(current).strip()
            if seg:
                segments.append(seg)
            current = []
            if i + 1 < n and command[i + 1] in ("|", "&"):
                i += 2
            else:
                i += 1
            continue
        if ch == "&":
            prev_ch = command[i - 1] if i > 0 else ""
            next_ch = command[i + 1] if i + 1 < n else ""
            if prev_ch in (">", "<") or next_ch == ">":
                current.append(ch)
                i += 1
                continue
            seg = "".join(current).strip()
            if seg:
                segments.append(seg)
            current = []
            i += 2 if next_ch == "&" else 1
            continue

        current.append(ch)
        i += 1

    tail = "".join(current).strip()
    if tail:
        segments.append(tail)

    return segments, nested_bodies


def tokenize_with_unquoted_prefix(seg: str) -> List[Tuple[str, str]]:
    """Tokenize a shell command segment and capture each token's unquoted leading prefix."""
    tokens: List[Tuple[str, str]] = []
    buf: List[str] = []
    prefix: List[str] = []
    saw_quote_or_escape = False
    has_token = False
    in_s = False
    in_d = False
    i = 0
    n = len(seg)

    while i < n:
        ch = seg[i]
        if in_s:
            if ch == "\x27":
                in_s = False
            else:
                buf.append(ch)
            i += 1
            continue

        if in_d:
            if ch == "\\" and i + 1 < n:
                nxt = seg[i + 1]
                if nxt in ("\"", "\\", "$", "`"):
                    buf.append(nxt)
                elif nxt != "\n":
                    buf.append("\\")
                    buf.append(nxt)
                i += 2
                continue
            if ch == "\"":
                in_d = False
                i += 1
                continue
            buf.append(ch)
            i += 1
            continue

        if ch.isspace():
            if has_token:
                tokens.append(("".join(buf), "".join(prefix)))
                buf = []
                prefix = []
                saw_quote_or_escape = False
                has_token = False
            i += 1
            continue
        if ch == "\\":
            has_token = True
            saw_quote_or_escape = True
            if i + 1 < n:
                if seg[i + 1] != "\n":
                    buf.append(seg[i + 1])
                i += 2
            else:
                i += 1
            continue
        if ch == "\x27":
            has_token = True
            saw_quote_or_escape = True
            in_s = True
            i += 1
            continue
        if ch == "\"":
            has_token = True
            saw_quote_or_escape = True
            in_d = True
            i += 1
            continue

        if ch in ("<", ">") or (ch == "&" and i + 1 < n and seg[i + 1] == ">"):
            cur_prefix = "".join(prefix)
            if has_token and not (not saw_quote_or_escape and REDIR_CONT_RE.match(cur_prefix)):
                tokens.append(("".join(buf), cur_prefix))
                buf = []
                prefix = []
                saw_quote_or_escape = False
                has_token = False

        has_token = True
        buf.append(ch)
        if not saw_quote_or_escape:
            prefix.append(ch)
        i += 1

    if has_token:
        tokens.append(("".join(buf), "".join(prefix)))
    return tokens


def strip_redirections(tokens: List[Tuple[str, str]]) -> List[str]:
    """Remove unquoted standalone and self-contained shell redirections while preserving quoted `>`/`<` args."""
    out: List[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        tok, unquoted_prefix = tokens[i]
        if unquoted_prefix == tok and REDIR_OP_ONLY_RE.match(unquoted_prefix):
            i += 2
            continue
        if unquoted_prefix and (
            REDIR_SELF_RE.match(unquoted_prefix)
            or (REDIR_OP_ONLY_RE.match(unquoted_prefix) and len(tok) > len(unquoted_prefix))
        ):
            i += 1
            continue
        out.append(tok)
        i += 1
    return out


def strip_wrappers(tokens: List[str]) -> List[str]:
    """Strip shell keywords, leading subshell parens, env assignments, and wrapper prefixes."""
    tokens = list(tokens)
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("("):
            stripped = tok.lstrip("(")
            if not stripped:
                i += 1
                continue
            tokens[i] = stripped
            tok = stripped
        if tok.startswith("!("):
            stripped = tok[1:].lstrip("(")
            if not stripped:
                i += 1
                continue
            tokens[i] = stripped
            tok = stripped
        if tok in SHELL_KEYWORDS:
            i += 1
            continue
        if ENV_ASSIGN_RE.match(tok):
            i += 1
            continue
        base = os.path.basename(tok)
        if base == "nohup":
            i += 1
            continue
        if base == "exec":
            i += 1
            while i < len(tokens):
                t = tokens[i]
                if t == "--":
                    i += 1
                    break
                if t == "-a":
                    i += 2
                    continue
                if t.startswith("-") and len(t) > 1 and set(t[1:]) <= {"c", "l", "a"}:
                    i += 2 if t.endswith("a") else 1
                    continue
                break
            continue
        if base == "time":
            i += 1
            while i < len(tokens):
                t = tokens[i]
                if t == "--":
                    i += 1
                    break
                if t.startswith("-"):
                    i += 1
                    continue
                break
            continue
        if base == "command":
            i += 1
            if i < len(tokens) and tokens[i] in ("-v", "-V"):
                return []
            while i < len(tokens) and tokens[i] == "-p":
                i += 1
            if i < len(tokens) and tokens[i] == "--":
                i += 1
            continue
        if base == "env":
            i += 1
            while i < len(tokens):
                t = tokens[i]
                if t == "--":
                    i += 1
                    break
                if t in ("-u", "--unset", "-C", "--chdir"):
                    i += 2
                    continue
                split_arg: Optional[Tuple[str, int]] = None
                if t == "--split-string" and i + 1 < len(tokens):
                    split_arg = (tokens[i + 1], 2)
                elif t.startswith("--split-string="):
                    split_arg = (t.split("=", 1)[1], 1)
                elif t.startswith("-") and not t.startswith("--") and "S" in t[1:]:
                    if t.endswith("S") and i + 1 < len(tokens):
                        split_arg = (tokens[i + 1], 2)
                    elif not t.endswith("S"):
                        split_arg = (t.split("S", 1)[1], 1)
                if split_arg is not None:
                    raw_split, step = split_arg
                    try:
                        expanded = shlex.split(raw_split)
                    except ValueError:
                        expanded = raw_split.split()
                    tokens[i : i + step] = expanded
                    continue
                if t.startswith("-") or ENV_ASSIGN_RE.match(t):
                    i += 1
                    continue
                break
            continue
        if base == "timeout":
            i += 1
            while i < len(tokens):
                t = tokens[i]
                if t == "--":
                    i += 1
                    break
                if t in ("-s", "--signal", "-k", "--kill-after"):
                    i += 2
                    continue
                if t.startswith("-"):
                    i += 1
                    continue
                break
            if i < len(tokens) and re.match(r"^(?:(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)[smhd]?|inf(?:inity)?)$", tokens[i], re.IGNORECASE):
                i += 1
            continue
        break
    return tokens[i:]


def extract_positionals(args: List[str], value_flags: Set[str]) -> List[str]:
    """Return positional arguments, skipping boolean flags and flags taking a separate value."""
    pos: List[str] = []
    i = 0
    stop_flags = False
    while i < len(args):
        tok = args[i]
        if stop_flags:
            pos.append(tok)
            i += 1
            continue
        if tok == "--":
            stop_flags = True
            i += 1
            continue
        if "=" not in tok and tok in value_flags:
            i += 2
            continue
        if tok.startswith("-") and len(tok) > 1:
            i += 1
            continue
        pos.append(tok)
        i += 1
    return pos


def find_subcommand_and_args(args: List[str], pre_value_flags: Set[str]) -> Tuple[Optional[str], List[str]]:
    """Locate the subcommand after skipping pre-subcommand options."""
    i = 0
    while i < len(args):
        tok = args[i]
        if tok == "--":
            i += 1
            break
        if "=" not in tok and tok in pre_value_flags:
            i += 2
            continue
        if tok.startswith("-") and len(tok) > 1:
            i += 1
            continue
        return tok, args[i + 1 :]
    if i < len(args):
        return args[i], args[i + 1 :]
    return None, []


def is_root_rm_target(target: str) -> bool:
    if not target.startswith("/"):
        return False
    stripped = target.lstrip("/")
    return stripped == "" or stripped == "*"


def extract_shell_c_command(args: List[str]) -> Optional[str]:
    """Return the inline command string when invoking `sh/bash/... -c ...` (never script files or `-n`)."""
    saw_c = False
    i = 0
    while i < len(args):
        t = args[i]
        if t == "--":
            i += 1
            break
        if t in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file") and i + 1 < len(args):
            i += 2
            continue
        if t.startswith("--") or t.startswith("+"):
            i += 1
            continue
        if t.startswith("-") and len(t) > 1:
            if "c" in t[1:]:
                saw_c = True
            i += 1
            continue
        break
    if saw_c and i < len(args):
        return args[i]
    return None


def check_segment(seg: str, cmd_line: str) -> Optional[Tuple[str, str]]:
    clean_seg = seg.lstrip("( \t")
    if not clean_seg:
        return None
    tokens = strip_redirections(tokenize_with_unquoted_prefix(clean_seg))
    tokens = strip_wrappers(tokens)
    if not tokens:
        return None

    tok0 = tokens[0].lstrip("(")
    if tok0.endswith(")") and "(" not in tok0:
        tok0 = tok0.rstrip(")")
    cmd = os.path.basename(tok0)
    args = [t.rstrip(")") if t.endswith(")") and "(" not in t else t for t in tokens[1:]]

    if cmd == "eval":
        idx = 1 if args and args[0] == "--" else 0
        if idx < len(args):
            return "unwrap", " ".join(args[idx:])
        return None

    if cmd in SHELL_CMDS:
        inline = extract_shell_c_command(args)
        if inline is not None:
            return "unwrap", inline
        return None

    if cmd in HOST_DENY_CMDS or cmd == "mkfs" or cmd.startswith("mkfs."):
        return "deny", DENY_REASON

    if cmd == "rm":
        has_r = False
        has_f = False
        no_preserve = False
        targets: List[str] = []
        stop_flags = False
        for t in args:
            if stop_flags:
                targets.append(t)
            elif t == "--":
                stop_flags = True
            elif t == "--no-preserve-root":
                no_preserve = True
            elif t == "--recursive":
                has_r = True
            elif t == "--force":
                has_f = True
            elif t.startswith("--"):
                continue
            elif t.startswith("-") and len(t) > 1:
                if "r" in t or "R" in t:
                    has_r = True
                if "f" in t:
                    has_f = True
            else:
                targets.append(t)
        if no_preserve or (has_r and has_f and any(is_root_rm_target(tgt) for tgt in targets)):
            return "deny", DENY_REASON
        return None

    if cmd == "git":
        sub, sub_args = find_subcommand_and_args(args, GIT_PRE_VALUE_FLAGS)
        if not sub:
            return None
        if sub == "push":
            pos_args: List[str] = []
            stop_flags = False
            skip_next = False
            for t in sub_args:
                if skip_next:
                    skip_next = False
                    continue
                if stop_flags:
                    pos_args.append(t)
                    continue
                if t == "--":
                    stop_flags = True
                elif t in ("-o", "--push-option", "--repo", "--receive-pack", "--exec"):
                    skip_next = True
                elif t in ("-f", "--force", "--force-with-lease") or t.startswith("--force-with-lease="):
                    return "deny", DENY_REASON
                elif t.startswith("-") and len(t) > 1:
                    if not t.startswith("--") and "f" in t:
                        return "deny", DENY_REASON
                else:
                    pos_args.append(t)
            for p in pos_args:
                if p.startswith("+"):
                    return "deny", DENY_REASON
                rhs = p.split(":", 1)[1].lstrip("+") if ":" in p else p
                if p.lstrip("+") in PROTECTED_BRANCHES or rhs in PROTECTED_BRANCHES:
                    return "deny", DENY_REASON
            return "ask", f"State-modifying command: {cmd_line}"
        if sub == "clean":
            for t in sub_args:
                if t == "--":
                    break
                if t == "--force" or (t.startswith("-") and not t.startswith("--") and "f" in t):
                    return "deny", DENY_REASON
            return None
        if sub in ("commit", "checkout"):
            return "ask", f"State-modifying command: {cmd_line}"
        return None

    if cmd == "terraform":
        pos = extract_positionals(args, TF_VALUE_FLAGS)
        if not pos:
            return None
        if pos[0] in ("apply", "destroy", "import", "taint"):
            return "deny", DENY_REASON
        if pos[0] == "state" and len(pos) >= 2 and pos[1] in ("rm", "mv", "push"):
            return "deny", DENY_REASON
        return None

    if cmd == "kubectl":
        pos = extract_positionals(args, KUBECTL_VALUE_FLAGS)
        if not pos:
            return None
        if pos[0] in KUBECTL_DENY_SUBS:
            return "deny", DENY_REASON
        if pos[0] == "rollout" and len(pos) >= 2 and pos[1] in ("restart", "undo"):
            return "deny", DENY_REASON
        return None

    if cmd == "helm":
        pos = extract_positionals(args, HELM_VALUE_FLAGS)
        if pos and pos[0] in HELM_DENY_SUBS:
            return "deny", DENY_REASON
        return None

    if cmd == "aws":
        pos = extract_positionals(args, AWS_VALUE_FLAGS)
        if len(pos) >= 2:
            op = pos[1]
            if op == "invoke" or op.startswith(AWS_DENY_PREFIXES):
                return "deny", DENY_REASON
        return None

    if cmd in ("pip", "pip3", "npm"):
        pos = extract_positionals(args, set())
        if pos and pos[0] == "install":
            return "ask", f"State-modifying command: {cmd_line}"
    elif cmd == "uv":
        pos = extract_positionals(args, set())
        if pos[:2] == ["pip", "install"] or (pos and pos[0] in ("sync", "lock")):
            return "ask", f"State-modifying command: {cmd_line}"
    elif cmd == "docker":
        pos = extract_positionals(args, {"-H", "--host", "--context", "-c", "--config"})
        if pos and pos[0] in ("run", "build"):
            return "ask", f"State-modifying command: {cmd_line}"
    return None


def evaluate_command(command: str, orig_cmd_line: str, max_depth: int = 8) -> Tuple[str, Optional[str]]:
    queue: List[Tuple[str, int]] = [(command, 0)]
    ask_reason: Optional[str] = None

    while queue:
        cur_cmd, depth = queue.pop(0)
        if FORK_BOMB_RE.search(strip_quoted_strings(cur_cmd)):
            return "deny", DENY_REASON

        segments, nested_bodies = collect_segments(cur_cmd)
        if depth < max_depth:
            for body in nested_bodies:
                if body.strip():
                    queue.append((body, depth + 1))

        for seg in segments:
            res = check_segment(seg, orig_cmd_line)
            if res is None:
                continue
            decision, detail = res
            if decision == "deny":
                return "deny", detail
            if decision == "unwrap":
                if depth < max_depth and detail.strip():
                    queue.append((detail, depth + 1))
            elif decision == "ask" and ask_reason is None:
                ask_reason = detail

    if ask_reason is not None:
        return "ask", ask_reason
    return "allow", None


def main() -> None:
    cmd_line = read_command_line()
    decision, reason = evaluate_command(cmd_line, cmd_line)
    if reason is not None:
        print(json.dumps({"decision": decision, "reason": reason}))
    else:
        print(json.dumps({"decision": decision}))


main()
PYEOF

exec python3 -c "${PY_SAFETY_EVAL}"
