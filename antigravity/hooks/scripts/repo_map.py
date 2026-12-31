#!/usr/bin/env python3
"""Emit a compact, single-line public symbol map for SessionStart context injection."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

MAX_FILES = 500
MAX_FILE_BYTES = 32768
DEFAULT_CHARS = 1500
MIN_CHARS = 200
MAX_CHARS = 4000
MAP_PREFIX = "Codebase map (reuse existing symbols; read files only when needed): "

IGNORED_DIRS = frozenset(
    {
        "node_modules",
        ".git",
        "dist",
        "build",
        "out",
        "vendor",
        "venv",
        ".venv",
        "__pycache__",
        "coverage",
        ".next",
        "target",
        "migrations",
        "versions",
        "fixtures",
        "tests",
        "test",
        "__tests__",
        "spec",
        ".local",
    }
)
IGNORED_FILE_GLOBS = (
    "test_*",
    "*_test.*",
    "*.test.*",
    "*.spec.*",
    "*.gen.*",
    "*.min.*",
    "*.d.ts",
)
PRIORITY_STEMS = (
    "util",
    "helper",
    "lib",
    "common",
    "shared",
    "service",
    "component",
    "hook",
    "core",
    "model",
    "schema",
    "api",
    "script",
)
SUPPORTED_EXTENSIONS = frozenset(
    {
        ".py",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".ts",
        ".tsx",
        ".go",
        ".rs",
        ".sh",
        ".rb",
        ".java",
        ".kt",
        ".swift",
        ".cs",
    }
)

_PY_RE = re.compile(r"^(?:async\s+)?(?:def|class)\s+([A-Za-z][A-Za-z0-9_]*)", re.MULTILINE)
_JS_DECL_RE = re.compile(
    r"^export\s+(?:default\s+)?(?:async\s+)?(?:function\*?|class|const|let|var|interface|type|enum)\s+([A-Za-z$][A-Za-z0-9_$]*)",
    re.MULTILINE,
)
_JS_NAMED_RE = re.compile(r"^export\s*\{([^}]+)\}", re.MULTILINE)
_GO_RE = re.compile(r"^(?:func\s+(?:\([^)]+\)\s+)?([A-Z][A-Za-z0-9_]*)|type\s+([A-Z][A-Za-z0-9_]*)\b)", re.MULTILINE)
_RS_RE = re.compile(
    r"^pub(?:\([^)]+\))?\s+(?:async\s+)?(?:fn|struct|enum|trait|type)\s+([A-Za-z][A-Za-z0-9_]*)",
    re.MULTILINE,
)
_SH_RE = re.compile(r"^(?:function\s+([A-Za-z][A-Za-z0-9_-]*)|([A-Za-z][A-Za-z0-9_-]*)\s*\(\s*\))", re.MULTILINE)
_RB_RE = re.compile(r"^(?:def|class|module)\s+([A-Za-z][A-Za-z0-9_:]*)", re.MULTILINE)
_JVM_RE = re.compile(
    r"^(?:(?:public|internal|open|final|abstract|sealed|data|static|partial)\s+)*(?:class|interface|enum|record)\s+([A-Za-z][A-Za-z0-9_]*)",
    re.MULTILINE,
)


def _get_char_budget() -> int:
    """Parse AGY_REPO_MAP_CHARS safely and clamp to [200, 4000]."""
    raw = os.environ.get("AGY_REPO_MAP_CHARS", "")
    try:
        val = int(raw) if raw.strip() else DEFAULT_CHARS
    except ValueError:
        val = DEFAULT_CHARS
    return max(MIN_CHARS, min(MAX_CHARS, val))


def _is_ignored_rel(rel_posix: str) -> bool:
    """Return True if any path segment is ignored or filename matches test/generated globs."""
    parts = rel_posix.split("/")
    if any(part in IGNORED_DIRS for part in parts[:-1]):
        return True
    name = parts[-1]
    return any(fnmatch.fnmatch(name, pat) for pat in IGNORED_FILE_GLOBS)


def extract_symbols(path: Path, text: str) -> list[str]:
    """Extract ordered, deduplicated public top-level symbols from source text."""
    ext = path.suffix.lower()
    raw_syms: list[str] = []
    if ext == ".py":
        raw_syms.extend(_PY_RE.findall(text))
    elif ext in (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"):
        raw_syms.extend(_JS_DECL_RE.findall(text))
        for grp in _JS_NAMED_RE.findall(text):
            for item in grp.split(","):
                tok = item.strip().split(" as ")[-1].strip()
                if tok and not tok.startswith("_"):
                    raw_syms.append(tok)
    elif ext == ".go":
        for func_name, type_name in _GO_RE.findall(text):
            raw_syms.append(func_name or type_name)
    elif ext == ".rs":
        raw_syms.extend(_RS_RE.findall(text))
    elif ext == ".sh":
        for kw_name, fn_name in _SH_RE.findall(text):
            raw_syms.append(kw_name or fn_name)
    elif ext == ".rb":
        raw_syms.extend(_RB_RE.findall(text))
    elif ext in (".java", ".kt", ".swift", ".cs"):
        raw_syms.extend(_JVM_RE.findall(text))

    seen: set[str] = set()
    out: list[str] = []
    for sym in raw_syms:
        if sym and not sym.startswith("_") and sym not in seen:
            seen.add(sym)
            out.append(sym)
    return out


def _dir_priority_key(dir_key: str) -> tuple[int, str]:
    """Sort shared/utility/hook/core/script directories ahead of alphabetical order."""
    if dir_key == "./":
        return (1, dir_key)
    parts = [part.lower() for part in dir_key.strip("/").split("/") if part]
    is_priority = any(stem in part for part in parts for stem in PRIORITY_STEMS)
    return (0 if is_priority else 1, dir_key)


def _list_git_tracked_paths(workspace: Path) -> tuple[Path, list[str]] | None:
    """Resolve `workspace` if it is an eligible Git repo and return its NUL-split tracked paths."""
    try:
        resolved = workspace.resolve()
        if not resolved.is_dir() or str(resolved) == "/":
            return None
        home_raw = os.environ.get("HOME", "")
        if home_raw and resolved == Path(home_raw).resolve():
            return None
    except OSError:
        return None

    try:
        inside = subprocess.run(
            ["git", "-C", str(resolved), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            timeout=1.0,
        )
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            return None
        listed = subprocess.run(
            ["git", "-C", str(resolved), "ls-files", "-z"],
            capture_output=True,
            timeout=1.5,
        )
        if listed.returncode != 0:
            return None
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None

    rel_paths = [item.decode("utf-8", errors="replace") for item in listed.stdout.split(b"\x00") if item]
    return resolved, rel_paths


def _group_supported_files(resolved: Path, rel_paths: list[str]) -> dict[str, list[Path]]:
    """Filter tracked paths to in-repo supported source files and group them by directory."""
    files_by_dir: dict[str, list[Path]] = {}
    inspected = 0
    for rel_posix in rel_paths:
        if inspected >= MAX_FILES:
            break
        if _is_ignored_rel(rel_posix) or Path(rel_posix).suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        full_path = resolved / rel_posix
        try:
            if not full_path.is_file() or not full_path.resolve().is_relative_to(resolved):
                continue
        except OSError:
            continue
        inspected += 1
        parent = Path(rel_posix).parent.as_posix()
        dir_key = "./" if parent in ("", ".") else f"{parent}/"
        files_by_dir.setdefault(dir_key, []).append(full_path)
    return files_by_dir


def _extract_dir_symbols(paths: list[Path]) -> list[str]:
    """Collect capped deduplicated public symbols across files in a single directory."""
    per_file_cap = 1 if len(paths) > 8 else 3
    dir_syms: list[str] = []
    seen_dir: set[str] = set()
    for file_path in paths:
        try:
            with file_path.open("r", encoding="utf-8", errors="replace") as handle:
                snippet = handle.read(MAX_FILE_BYTES)
        except OSError:
            continue
        added = 0
        for sym in extract_symbols(file_path, snippet):
            if sym in seen_dir:
                continue
            seen_dir.add(sym)
            dir_syms.append(sym)
            added += 1
            if added >= per_file_cap or len(dir_syms) >= 20:
                break
        if len(dir_syms) >= 20:
            break
    return dir_syms


def _collect_directory_entries(files_by_dir: dict[str, list[Path]]) -> list[str]:
    """Build prioritized `dir/: sym1, sym2` entries for directories with public symbols."""
    dir_entries: list[str] = []
    for dir_key in sorted(files_by_dir.keys(), key=_dir_priority_key):
        sorted_paths = sorted(files_by_dir[dir_key], key=lambda file_path: file_path.name)
        dir_syms = _extract_dir_symbols(sorted_paths)
        if dir_syms:
            dir_entries.append(f"{dir_key}: {', '.join(dir_syms)}")
    return dir_entries


def _format_budgeted_map(dir_entries: list[str], char_budget: int) -> str:
    """Pack directory symbol entries into a single line bounded by `char_budget`."""
    selected: list[str] = []
    for idx, entry in enumerate(dir_entries):
        remaining = len(dir_entries) - (idx + 1)
        candidate_body = " | ".join([*selected, entry])
        suffix = f" (+{remaining} dirs)" if remaining > 0 else ""
        if len(MAP_PREFIX) + len(candidate_body) + len(suffix) <= char_budget:
            selected.append(entry)
            continue
        if not selected:
            avail = max(0, char_budget - len(MAP_PREFIX) - len(f" (+{remaining} dirs)"))
            trimmed = entry[:avail].rstrip(", :")
            if trimmed:
                selected.append(trimmed)
        break

    remaining_after = len(dir_entries) - len(selected)
    output = MAP_PREFIX + " | ".join(selected) + (f" (+{remaining_after} dirs)" if remaining_after > 0 else "")
    return " ".join(output.split())


def build_repo_map(workspace: Path, char_budget: int) -> str:
    """Build single-line repo symbol map for an eligible Git repository workspace."""
    tracked = _list_git_tracked_paths(workspace)
    if tracked is None:
        return ""
    resolved, rel_paths = tracked
    files_by_dir = _group_supported_files(resolved, rel_paths)
    dir_entries = _collect_directory_entries(files_by_dir)
    if not dir_entries:
        return ""
    return _format_budgeted_map(dir_entries, char_budget)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for SessionStart codebase symbol map generation."""
    if os.environ.get("AGY_REPO_MAP", "1") == "0":
        return 0
    args = argv if argv is not None else sys.argv[1:]
    if not args or not args[0].strip():
        return 0
    text = build_repo_map(Path(args[0]), _get_char_budget())
    if text:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
