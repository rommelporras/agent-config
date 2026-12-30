#!/usr/bin/env python3
"""Cross-surface transcript sweep and privilege-separated publisher for learn-brain-sweep."""

from __future__ import annotations

import argparse
import datetime
import errno
import fcntl
import hashlib
import importlib.util
import json
import math
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any


SKILL_NAME = "learn-brain-sweep"
DEFAULT_STATE_REL = Path("agent-config") / SKILL_NAME
LOCK_EXIT_CODE = 75
STATE_SCHEMA_VERSION = "1"
HEAD_HASH_BYTES = 4096
HEAD_HASH_HEX_LEN = 16
MAX_SINGLE_SESSION_PROPOSALS = 2
ABNORMAL_STATUSES = frozenset({"CANCELED", "CANCELLED", "REJECTED", "ERROR", "INVALID"})
SELF_AUDIT_MARKERS = (
    "scan_brain_sessions.py",
    "analyze_usage.py",
    "/learn-brain-sweep",
    "/retro",
    "<!-- learn-brain-sweep:sentinel -->",
)
REPO_RELATIVE_PREFIXES = ("shared/", "antigravity/", ".agents/", "claude/", "codex/", "tests/")
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
DIRECTIVE_RE = re.compile(r"\b(?:always|never|from now on|in all repos)\b", re.IGNORECASE)
CORRECTION_RE = re.compile(
    r"\b(?:no\b|stop\b|wrong\b|don't\b|do not\b|undo\b|revert\b|instead\b|not what|always\b|never\b)",
    re.IGNORECASE,
)
REJECTION_RE = re.compile(
    r"\b(?:no\b|reject|skip|don't apply|do not apply|cancel|never mind|drop this|ignore this)\b",
    re.IGNORECASE,
)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
SYSTEM_MESSAGE_BLOCK_RE = re.compile(r"<SYSTEM_MESSAGE>.*?</SYSTEM_MESSAGE>", re.DOTALL | re.IGNORECASE)
FENCED_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
WRITE_TOOL_NAMES = frozenset({"edit_file", "write_file"})
CONFIG_CMD_RE = re.compile(r"(?:^|\s)(?:\./)?(?:antigravity/)?setup\.sh\b|\bgit\s+commit\b")


def _load_retro_helpers() -> Any:
    """Import read-only parsing/metric helpers from retro without modifying retro."""
    repo_root = Path(__file__).resolve().parents[4]
    retro_script = repo_root / "antigravity" / "skills" / "retro" / "scripts" / "analyze_usage.py"
    spec = importlib.util.spec_from_file_location("retro_analyze_usage", retro_script)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load retro helper script: {retro_script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_RETRO = _load_retro_helpers()


class LockBusyError(RuntimeError):
    """Raised when another sweep already holds the non-blocking state lock."""


def _parse_iso_utc(raw_ts: Any) -> datetime.datetime | None:
    """Parse an ISO-8601 timestamp into a timezone-aware UTC datetime."""
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        return None
    text = raw_ts.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.astimezone(datetime.timezone.utc)


def _format_iso_utc(dt: datetime.datetime) -> str:
    """Format a datetime as UTC ISO-8601 with trailing Z."""
    return dt.astimezone(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def open_state_dir(state_dir: Path) -> Path:
    """Create or validate the private state directory (0700, rejecting symlinks)."""
    if state_dir.is_symlink():
        raise ValueError(f"State directory must not be a symlink: {state_dir}")
    if state_dir.exists():
        if not state_dir.is_dir():
            raise ValueError(f"State path is not a directory: {state_dir}")
        os.chmod(state_dir, 0o700)
    else:
        state_dir.mkdir(parents=True, mode=0o700)
        os.chmod(state_dir, 0o700)
    # Reject symlinked entries in immediate state subdirectories after validation.
    st = os.lstat(state_dir)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise ValueError(f"State directory failed confinement check: {state_dir}")
    if stat.S_IMODE(st.st_mode) != 0o700:
        raise PermissionError(f"State directory must have mode 0700: {state_dir}")
    return state_dir


def _assert_not_symlink(path: Path) -> None:
    """Reject paths that are symbolic links."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(st.st_mode):
        raise ValueError(f"State file must not be a symlink: {path}")


def acquire_sweep_lock(state_dir: Path) -> int:
    """Acquire a non-blocking exclusive flock on `<state_dir>/sweep.lock`."""
    open_state_dir(state_dir)
    lock_path = state_dir / "sweep.lock"
    _assert_not_symlink(lock_path)
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    try:
        lock_fd = os.open(lock_path, flags, 0o600)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError(f"Lock file must not be a symlink: {lock_path}") from exc
        raise
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        os.close(lock_fd)
        if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
            raise LockBusyError(f"Another {SKILL_NAME} sweep holds {lock_path}") from exc
        raise
    return lock_fd


def load_state(state_dir: Path) -> dict[str, Any]:
    """Load `state.json` (0600, no symlink) or initialize a fresh schema v1 state dict."""
    open_state_dir(state_dir)
    state_path = state_dir / "state.json"
    _assert_not_symlink(state_path)
    if not state_path.exists():
        return {
            "schema_version": STATE_SCHEMA_VERSION,
            "install_salt": secrets.token_hex(16),
            "sessions": {},
            "fingerprints": {},
        }
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(state_path, flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError(f"State file must not be a symlink: {state_path}") from exc
        raise
    with os.fdopen(fd, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or data.get("schema_version") != STATE_SCHEMA_VERSION:
        raise ValueError(f"Unsupported state.json schema in {state_path}")
    if not isinstance(data.get("install_salt"), str) or len(data["install_salt"]) < 16:
        raise ValueError("Invalid install_salt in state.json")
    data.setdefault("sessions", {})
    data.setdefault("fingerprints", {})
    return data


def _fsync_dir(directory: Path) -> None:
    """Flush directory metadata after atomic rename when supported by OS."""
    try:
        dir_fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(dir_fd)
    except OSError:
        pass
    finally:
        os.close(dir_fd)


def save_json_atomic(target_path: Path, payload: dict[str, Any]) -> None:
    """Atomically write JSON with mode 0600, fsync, and symlink rejection."""
    open_state_dir(target_path.parent)
    _assert_not_symlink(target_path)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=target_path.parent)
    tmp_path = Path(tmp_name)
    try:
        os.chmod(tmp_path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        _assert_not_symlink(target_path)
        os.replace(tmp_path, target_path)
        _fsync_dir(target_path.parent)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def save_state_atomic(state_dir: Path, state: dict[str, Any]) -> None:
    """Atomically persist `<state_dir>/state.json` with mode 0600."""
    save_json_atomic(state_dir / "state.json", state)


def hash_session_key(surface: str, session_id: str, install_salt: str) -> str:
    """Return a salted SHA-256 session key so raw UUIDs are never written to state."""
    digest = hashlib.sha256(f"{install_salt}:{session_id}".encode("utf-8")).hexdigest()
    return f"{surface}:{digest}"


def _classify_surface_name(path: Path) -> str:
    """Infer surface label (`desktop`, `cli`, `ide`, or `custom`) from a brain root path."""
    parts = [part.lower() for part in path.parts]
    if "antigravity-cli" in parts:
        return "cli"
    if "antigravity-ide" in parts:
        return "ide"
    if "antigravity" in parts:
        return "desktop"
    return "custom"


def discover_surfaces(
    brain_dirs: list[Path] | None,
    env: Mapping[str, str],
    home: Path,
) -> dict[str, Any]:
    """Discover readable brain surfaces, separating ENOENT, EACCES, and sandbox virtualization."""
    targets: list[tuple[str, Path]] = []
    used_default_roots = False
    if brain_dirs:
        for path in brain_dirs:
            targets.append((_classify_surface_name(path), path))
    elif env.get("LEARN_AUDIT_BRAIN_DIRS"):
        for raw in env["LEARN_AUDIT_BRAIN_DIRS"].split(os.pathsep):
            if raw.strip():
                path = Path(raw.strip())
                targets.append((_classify_surface_name(path), path))
    else:
        used_default_roots = True
        targets = [
            ("desktop", home / ".gemini" / "antigravity" / "brain"),
            ("cli", home / ".gemini" / "antigravity-cli" / "brain"),
            ("ide", home / ".gemini" / "antigravity-ide" / "brain"),
        ]

    surfaces: list[tuple[str, Path]] = []
    missing_surfaces: list[str] = []
    unreadable_surfaces: list[str] = []
    sandbox_reasons: list[str] = []

    for surface_name, path in targets:
        try:
            entries = list(path.iterdir())
        except FileNotFoundError:
            missing_surfaces.append(str(path))
            continue
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                unreadable_surfaces.append(str(path))
                continue
            if exc.errno == errno.ENOENT:
                missing_surfaces.append(str(path))
                continue
            unreadable_surfaces.append(str(path))
            continue

        surfaces.append((surface_name, path))
        if used_default_roots and surface_name == "desktop":
            session_dirs = [entry for entry in entries if entry.is_dir()]
            if len(session_dirs) <= 1:
                sandbox_reasons.append(
                    f"desktop brain root exposes only {len(session_dirs)} session dir (possible single-session sandbox mount)"
                )

    if used_default_roots:
        cli_root = home / ".gemini" / "antigravity-cli"
        cli_brain = cli_root / "brain"
        if cli_root.is_dir() and str(cli_brain) in missing_surfaces:
            sandbox_reasons.append(
                "antigravity-cli directory exists but antigravity-cli/brain is ENOENT (possible sandbox virtualization)"
            )

    return {
        "surfaces": surfaces,
        "missing_surfaces": missing_surfaces,
        "unreadable_surfaces": unreadable_surfaces,
        "sandbox_suspected": bool(sandbox_reasons),
        "sandbox_reasons": sandbox_reasons,
    }


def _compute_head_hash(path: Path, length: int) -> str:
    """Hash the leading `length` bytes of a transcript to detect in-place rewrites."""
    with path.open("rb") as handle:
        head = handle.read(length)
    return hashlib.sha256(head).hexdigest()[:HEAD_HASH_HEX_LEN]


def read_incremental_transcript(
    path: Path,
    cursor: dict[str, Any] | None,
    min_age_minutes: int,
    days: int,
    now_utc: datetime.datetime,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Read newly appended JSONL records with rewrite reset, trailing-line tolerance, and ended_at windowing."""
    st = path.stat()
    now_ts = now_utc.timestamp()
    if min_age_minutes > 0 and st.st_mtime > now_ts - (min_age_minutes * 60):
        return [], None
    cutoff_dt = now_utc - datetime.timedelta(days=days)
    if st.st_mtime < cutoff_dt.timestamp():
        return [], None

    prev_offset = cursor.get("byte_offset") if isinstance(cursor, dict) else None
    prev_head_len = cursor.get("head_len") if isinstance(cursor, dict) else None
    can_resume = False
    if (
        isinstance(cursor, dict)
        and isinstance(prev_offset, int)
        and 0 < prev_offset <= st.st_size
        and isinstance(prev_head_len, int)
        and 0 < prev_head_len <= st.st_size
    ):
        can_resume = _compute_head_hash(path, prev_head_len) == cursor.get("head_hash")
    elif (
        isinstance(cursor, dict)
        and isinstance(prev_offset, int)
        and prev_offset == 0
    ):
        can_resume = True

    byte_offset = int(prev_offset) if can_resume and prev_offset is not None else 0
    line_index = int(cursor.get("last_line_index", 0)) if can_resume and cursor else 0
    started_dt = _parse_iso_utc(cursor.get("started_at_iso")) if can_resume and cursor else None
    ended_dt = _parse_iso_utc(cursor.get("ended_at_iso")) if can_resume and cursor else None
    prev_status = str(cursor.get("status", "swept")) if isinstance(cursor, dict) else "swept"
    quarantine_count = int(cursor.get("quarantine_count", 0)) if isinstance(cursor, dict) else 0

    new_records: list[dict[str, Any]] = []
    with path.open("rb") as handle:
        handle.seek(byte_offset)
        while True:
            pos_before = handle.tell()
            raw_line = handle.readline()
            if not raw_line:
                break
            stripped = raw_line.strip()
            if not stripped:
                byte_offset = handle.tell()
                continue
            try:
                record = json.loads(stripped.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                # Keep cursor at the start of an incomplete/malformed trailing line so resume retries it.
                byte_offset = pos_before
                break
            if not isinstance(record, dict):
                byte_offset = handle.tell()
                line_index += 1
                continue
            new_records.append(record)
            byte_offset = handle.tell()
            line_index += 1
            rec_dt = _parse_iso_utc(record.get("created_at"))
            if rec_dt is not None:
                if started_dt is None or rec_dt < started_dt:
                    started_dt = rec_dt
                if ended_dt is None or rec_dt > ended_dt:
                    ended_dt = rec_dt

    # Reject touched/migrated old files whose actual transcript ended_at falls outside the window.
    if ended_dt is not None and ended_dt < cutoff_dt:
        return [], None

    new_head_len = min(HEAD_HASH_BYTES, byte_offset)
    new_head_hash = _compute_head_hash(path, new_head_len) if new_head_len > 0 else ""

    updated_cursor: dict[str, Any] = {
        "last_line_index": line_index,
        "byte_offset": byte_offset,
        "head_len": new_head_len,
        "head_hash": new_head_hash,
        "started_at_iso": _format_iso_utc(started_dt) if started_dt else None,
        "ended_at_iso": _format_iso_utc(ended_dt) if ended_dt else None,
        "status": prev_status,
        "quarantine_count": quarantine_count,
        "updated_at_iso": _format_iso_utc(now_utc),
    }
    return new_records, updated_cursor


def normalize_tool_call(tool_call: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Normalize CLI, Desktop, and legacy IDE tool names and argument keys."""
    raw_name = str(tool_call.get("name") or tool_call.get("tool_name") or "unknown")
    args = _RETRO.unwrap_args(tool_call.get("args") or tool_call.get("arguments"))

    name_map = {
        "view_file": "read_file",
        "replace_file_content": "edit_file",
        "multi_replace_file_content": "edit_file",
        "write_to_file": "write_file",
    }
    norm_name = name_map.get(raw_name, raw_name)
    norm_args = dict(args)

    if "Path" not in norm_args:
        for alt_key in ("AbsolutePath", "TargetFile", "path", "target_file", "file_path"):
            if alt_key in norm_args and isinstance(norm_args[alt_key], str):
                norm_args["Path"] = norm_args[alt_key]
                break
    if "ByteOffset" not in norm_args and "ContentOffset" in norm_args:
        raw_offset = norm_args["ContentOffset"]
        if isinstance(raw_offset, int) and not isinstance(raw_offset, bool):
            norm_args["ByteOffset"] = raw_offset
        elif isinstance(raw_offset, str) and raw_offset.strip().isdigit():
            norm_args["ByteOffset"] = int(raw_offset.strip())
    return norm_name, norm_args


def _iter_record_tool_calls(record: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Extract normalized (tool_name, args) pairs from a transcript record."""
    raw_calls = record.get("tool_calls")
    if not isinstance(raw_calls, list):
        return []
    return [normalize_tool_call(call) for call in raw_calls if isinstance(call, dict)]


def is_self_audit_session(records: list[dict[str, Any]]) -> bool:
    """Return True when a transcript appears to be a learn-brain-sweep or retro self-audit."""
    for record in records:
        content = record.get("content")
        if isinstance(content, str) and any(marker in content for marker in SELF_AUDIT_MARKERS):
            return True
        for _, args in _iter_record_tool_calls(record):
            for value in args.values():
                if isinstance(value, str) and any(marker in value for marker in SELF_AUDIT_MARKERS):
                    return True
    return False


def _extract_linked_child_uuids(records: list[dict[str, Any]], own_id: str) -> set[str]:
    """Find child subagent/swarm session UUIDs referenced anywhere in a parent transcript."""
    own_lower = own_id.lower()
    linked: set[str] = set()
    for record in records:
        rec_type = record.get("type")
        if rec_type == "GENERIC":
            content = record.get("content")
            if isinstance(content, str) and (
                "conversationid" in content.lower()
                or "conversation_id" in content.lower()
                or "subagent" in content.lower()
                or "swarm" in content.lower()
            ):
                for match in UUID_RE.findall(content):
                    candidate = match.lower()
                    if candidate != own_lower:
                        linked.add(candidate)
        for tool_name, args in _iter_record_tool_calls(record):
            if tool_name in ("swarm", "send_message", "post_message"):
                for value in args.values():
                    if isinstance(value, str):
                        for match in UUID_RE.findall(value):
                            candidate = match.lower()
                            if candidate != own_lower:
                                linked.add(candidate)
    return linked


def collapse_root_sessions(sessions: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Collapse subagent and swarm child trajectories under their parent root session."""
    by_surface_id: dict[tuple[str, str], str] = {}
    for key, bundle in sessions.items():
        by_surface_id[(bundle["surface"], bundle["session_id"].lower())] = key

    parent_of: dict[str, str] = {}
    for key, bundle in sessions.items():
        surface = bundle["surface"]
        child_uuids = _extract_linked_child_uuids(bundle["records"], bundle["session_id"])
        for child_uuid in child_uuids:
            child_key = by_surface_id.get((surface, child_uuid))
            if child_key and child_key != key and child_key not in parent_of:
                parent_of[child_key] = key

    def find_root(session_key: str) -> str:
        seen: set[str] = set()
        current = session_key
        while current in parent_of and current not in seen:
            seen.add(current)
            current = parent_of[current]
        return current

    children_by_root: dict[str, list[str]] = {key: [] for key in sessions}
    for key in sessions:
        root_key = find_root(key)
        if root_key != key:
            children_by_root[root_key].append(key)

    result: dict[str, dict[str, Any]] = {}
    for key, bundle in sessions.items():
        has_parent = find_root(key) != key
        records = bundle["records"]
        has_user_input = any(rec.get("type") == "USER_INPUT" for rec in records)
        first_type = records[0].get("type") if records else None
        is_orphan_worker = (not has_parent) and (not has_user_input) and first_type == "SYSTEM_MESSAGE"
        enriched = dict(bundle)
        enriched["is_root_session"] = (not has_parent) and (not is_orphan_worker)
        enriched["child_keys"] = sorted(children_by_root[key])
        result[key] = enriched
    return result


def clean_user_input_text(raw: str, max_bytes: int = 4096) -> str:
    """Strip HTML comments and Markdown link/image targets, then cap safely on a UTF-8 boundary."""
    text = HTML_COMMENT_RE.sub("", raw)
    text = MD_IMAGE_RE.sub("", text)
    text = MD_LINK_RE.sub(r"\1", text)
    text = text.strip()
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def strip_for_pushback_check(raw: str) -> str:
    """Remove code blocks, blockquotes, system messages, comments, and links before length checks."""
    text = SYSTEM_MESSAGE_BLOCK_RE.sub("", raw)
    text = FENCED_BLOCK_RE.sub("", text)
    text = HTML_COMMENT_RE.sub("", text)
    text = MD_IMAGE_RE.sub("", text)
    text = MD_LINK_RE.sub(r"\1", text)
    kept_lines = [line for line in text.splitlines() if not line.lstrip().startswith(">")]
    return "\n".join(kept_lines).strip()


def _is_agent_config_path(raw_path: str, repo_root: Path) -> bool:
    """Return True if a write target belongs to agent-config (absolute or repo-relative)."""
    normalized = raw_path.replace("\\", "/").strip()
    if not normalized:
        return False
    repo_norm = str(repo_root.resolve()).replace("\\", "/").rstrip("/")
    if repo_norm and (normalized == repo_norm or normalized.startswith(repo_norm + "/")):
        return True
    if "/agent-config/" in normalized or normalized.startswith("agent-config/"):
        return True
    if not normalized.startswith("/") and not re.match(r"^[A-Za-z]:/", normalized):
        return any(normalized.startswith(prefix) for prefix in REPO_RELATIVE_PREFIXES)
    return False


def _is_gemini_config_path(raw_path: str) -> bool:
    """Return True if a write target mutates live `~/.gemini/config/` directly."""
    normalized = raw_path.replace("\\", "/")
    return "/.gemini/config/" in normalized or normalized.endswith("/.gemini/config")


def classify_learning_proposal(
    session_dir: Path,
    records: list[dict[str, Any]],
    repo_root: Path,
) -> str | None:
    """Classify a session's learning_proposal.md outcome into APPLIED_IN_REPO, REJECTED_BY_USER, or UNAPPLIED_OR_LIVE_DRIFT."""
    if not (session_dir / "learning_proposal.md").is_file():
        return None

    proposal_idx: int | None = None
    for idx, rec in enumerate(records):
        for tool_name, args in _iter_record_tool_calls(record=rec):
            if tool_name in WRITE_TOOL_NAMES:
                target = str(args.get("Path") or "").replace("\\", "/")
                if target.endswith("/learning_proposal.md") or target == "learning_proposal.md":
                    proposal_idx = idx

    post_records = records[proposal_idx + 1 :] if proposal_idx is not None else records
    has_repo_apply = False
    has_live_drift = False
    has_user_rejection = False

    for rec in post_records:
        if rec.get("type") == "USER_INPUT":
            content = rec.get("content")
            if isinstance(content, str):
                stripped = strip_for_pushback_check(content)
                if stripped and len(stripped) <= 300 and REJECTION_RE.search(stripped):
                    has_user_rejection = True
        for tool_name, args in _iter_record_tool_calls(rec):
            if tool_name in WRITE_TOOL_NAMES:
                target = str(args.get("Path") or "")
                if _is_agent_config_path(target, repo_root):
                    has_repo_apply = True
                elif _is_gemini_config_path(target):
                    has_live_drift = True
            elif tool_name == "run_command":
                cmd = str(args.get("CommandLine") or "")
                if CONFIG_CMD_RE.search(cmd):
                    has_repo_apply = True

    if has_repo_apply:
        return "APPLIED_IN_REPO"
    if has_live_drift:
        return "UNAPPLIED_OR_LIVE_DRIFT"
    if has_user_rejection:
        return "REJECTED_BY_USER"
    return "UNAPPLIED_OR_LIVE_DRIFT"


def _command_class(raw_cmd: str) -> str:
    """Bucket a shell command into a stable non-sensitive head token for retry detection."""
    parts = raw_cmd.strip().split()
    return parts[0].lower() if parts else "unknown"


def _is_abnormal_record(record: dict[str, Any]) -> bool:
    """Return True for abnormal step statuses or ERROR_MESSAGE records."""
    status = str(record.get("status") or "").upper()
    return status in ABNORMAL_STATUSES or record.get("type") == "ERROR_MESSAGE"


def detect_root_signals(root_bundle: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    """Detect structured friction and learning signals across a root session and its children."""
    records: list[dict[str, Any]] = list(root_bundle.get("records", []))
    session_dir = Path(root_bundle["session_dir"])
    lp_state = classify_learning_proposal(session_dir, records, repo_root)

    error_steps = 0
    user_corrections = 0
    explicit_directives_count = 0
    repeated_errors = 0
    permission_denials = 0
    duplicate_reads = 0
    serial_read_turns = 0
    cache_miss_spikes = 0
    flagged_user_snippets: list[str] = []

    model_turn_idx = 0
    prev_was_model_or_abnormal = False
    pending_tool_class: str | None = None
    consecutive_error_class: str | None = None
    consecutive_error_count = 0
    cluster_failures = 0
    seen_reads: dict[str, int] = {}
    serial_run = 0
    prev_input_tokens: int | None = None

    for record in records:
        rec_type = record.get("type")
        is_abnormal = _is_abnormal_record(record)
        if is_abnormal:
            error_steps += 1
            cluster_failures += 1
            content = str(record.get("content") or "") + " " + str(record.get("error") or "")
            if any(tok in content.lower() for tok in ("permission denied", "eacces", "sandbox", "not allowed")):
                permission_denials += 1

        if rec_type == "CHECKPOINT":
            # Exclude CHECKPOINT from Turn-0 model_turn_idx counting per local probe.
            continue

        if rec_type == "USER_INPUT":
            serial_run = 0
            raw_content = record.get("content")
            if isinstance(raw_content, str) and model_turn_idx > 0:
                stripped = strip_for_pushback_check(raw_content)
                if stripped and len(stripped) <= 600 and prev_was_model_or_abnormal:
                    if DIRECTIVE_RE.search(stripped):
                        explicit_directives_count += 1
                        flagged_user_snippets.append(clean_user_input_text(raw_content))
                    elif CORRECTION_RE.search(stripped):
                        user_corrections += 1
                        flagged_user_snippets.append(clean_user_input_text(raw_content))
            prev_was_model_or_abnormal = False
            continue

        if rec_type == "PLANNER_RESPONSE":
            in_tok = record.get("input_tokens")
            cr_tok = record.get("cache_read_tokens")
            if (
                model_turn_idx > 0
                and isinstance(in_tok, int)
                and isinstance(cr_tok, int)
                and (in_tok + cr_tok) > 0
            ):
                hit_pct = _RETRO._calc_cache_hit_pct(in_tok, cr_tok)
                if hit_pct is not None and hit_pct < 60.0:
                    cache_miss_spikes += 1
            elif model_turn_idx > 0 and isinstance(in_tok, int) and prev_input_tokens is not None and in_tok >= 5000 and cr_tok == 0:
                cache_miss_spikes += 1
            if isinstance(in_tok, int):
                prev_input_tokens = in_tok

            calls = _iter_record_tool_calls(record)
            if len(calls) == 1 and calls[0][0] == "read_file":
                serial_run += 1
                if serial_run == 2:
                    serial_read_turns += 1
            else:
                serial_run = 0

            for tool_name, args in calls:
                if tool_name in WRITE_TOOL_NAMES:
                    # Source edit resets TDD Red-Green retry state.
                    consecutive_error_class = None
                    consecutive_error_count = 0
                    pending_tool_class = None
                elif tool_name == "read_file":
                    offset = args.get("ByteOffset")
                    if not (isinstance(offset, int) and offset > 0):
                        path_key = str(args.get("Path") or "")
                        if path_key:
                            seen_reads[path_key] = seen_reads.get(path_key, 0) + 1
                            if seen_reads[path_key] == 2:
                                duplicate_reads += 1
                elif tool_name == "run_command":
                    pending_tool_class = f"run_command:{_command_class(str(args.get('CommandLine') or ''))}"
                else:
                    pending_tool_class = tool_name

            model_turn_idx += 1
            prev_was_model_or_abnormal = True
            continue

        if is_abnormal:
            err_cls = pending_tool_class or "unknown"
            if err_cls == consecutive_error_class:
                consecutive_error_count += 1
            else:
                consecutive_error_class = err_cls
                consecutive_error_count = 1
            if consecutive_error_count == 2:
                repeated_errors += 1
            prev_was_model_or_abnormal = True
        elif rec_type == "GENERIC" and pending_tool_class is not None:
            consecutive_error_class = None
            consecutive_error_count = 0
            pending_tool_class = None

    if cluster_failures >= 3 and repeated_errors == 0:
        repeated_errors = 1

    signal_classes: list[str] = []
    if lp_state == "UNAPPLIED_OR_LIVE_DRIFT":
        signal_classes.append("learning_proposal_rescue")
    if explicit_directives_count > 0:
        signal_classes.append("explicit_directive")
    if user_corrections > 0:
        signal_classes.append("user_correction")
    if repeated_errors > 0:
        signal_classes.append("repeated_error")
    if permission_denials > 0:
        signal_classes.append("permission_friction")
    if duplicate_reads > 0 or serial_read_turns > 0 or cache_miss_spikes > 0:
        signal_classes.append("passive_waste")

    return {
        "learning_proposal_state": lp_state,
        "error_steps": error_steps,
        "user_corrections": user_corrections,
        "explicit_directives_count": explicit_directives_count,
        "repeated_errors": repeated_errors,
        "permission_denials": permission_denials,
        "duplicate_reads": duplicate_reads,
        "serial_read_turns": serial_read_turns,
        "cache_miss_spikes": cache_miss_spikes,
        "signal_classes": signal_classes,
        "user_snippets": flagged_user_snippets[:5],
    }


def _find_pending_outbox_count(state_dir: Path) -> int:
    """Count outbox JSON files awaiting retry publish."""
    outbox_dir = state_dir / "outbox"
    if not outbox_dir.is_dir() or outbox_dir.is_symlink():
        return 0
    count = 0
    for item in outbox_dir.glob("*.json"):
        if item.is_symlink():
            continue
        try:
            data = json.loads(item.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("status") == "pending_publish":
            count += 1
    return count


def run_scan(args: argparse.Namespace) -> int:
    """Execute deterministic read-only Stage 1 transcript scan (never opens transcript_full.jsonl)."""
    home = Path(getattr(args, "home", None) or Path.home())
    repo_root = Path(getattr(args, "repo_root", None) or Path.cwd()).resolve()
    now_utc: datetime.datetime = getattr(args, "now_utc", None) or datetime.datetime.now(datetime.timezone.utc)
    if getattr(args, "state_dir", None):
        state_dir = Path(args.state_dir)
    else:
        xdg_state = Path(os.environ.get("XDG_STATE_HOME", str(home / ".local" / "state")))
        state_dir = xdg_state / DEFAULT_STATE_REL

    open_state_dir(state_dir)
    state = load_state(state_dir)
    discovery = discover_surfaces(args.brain_dir, os.environ, home)

    sessions: dict[str, dict[str, Any]] = {}
    scanned_workspaces: set[str] = set()
    skipped_self_audit = 0
    unreadable_sessions = 0

    for surface_name, brain_path in discovery["surfaces"]:
        try:
            entries = sorted(brain_path.iterdir())
        except OSError:
            discovery["unreadable_surfaces"].append(str(brain_path))
            continue
        for entry in entries:
            if not entry.is_dir():
                continue
            tx_path = entry / ".system_generated" / "logs" / "transcript.jsonl"
            if not tx_path.is_file():
                continue
            salted_key = hash_session_key(surface_name, entry.name, state["install_salt"])
            prior_cursor = state["sessions"].get(salted_key)
            if isinstance(prior_cursor, dict) and prior_cursor.get("status") == "skipped_unsanitizable":
                continue
            try:
                records, cursor = read_incremental_transcript(
                    tx_path,
                    prior_cursor,
                    min_age_minutes=args.min_age_minutes,
                    days=args.days,
                    now_utc=now_utc,
                )
            except PermissionError:
                unreadable_sessions += 1
                continue
            if cursor is None:
                continue
            if is_self_audit_session(records):
                skipped_self_audit += 1
                continue
            raw_key = f"{surface_name}:{entry.name}"
            sessions[raw_key] = {
                "surface": surface_name,
                "session_id": entry.name,
                "salted_key": salted_key,
                "session_dir": entry,
                "records": records,
                "cursor": cursor,
            }
            for rec in records:
                for _, call_args in _iter_record_tool_calls(rec):
                    for pk in ("Path", "Cwd"):
                        val = call_args.get(pk)
                        if isinstance(val, str) and val.startswith("/"):
                            scanned_workspaces.add(val)

    collapsed = collapse_root_sessions(sessions)
    root_entries: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    for key, bundle in collapsed.items():
        if not bundle["is_root_session"]:
            continue
        combined_records = list(bundle["records"])
        for child_key in bundle["child_keys"]:
            child = collapsed.get(child_key)
            if child:
                combined_records.extend(child["records"])
        merged_bundle = dict(bundle)
        merged_bundle["records"] = combined_records
        signals = detect_root_signals(merged_bundle, repo_root)
        root_entries.append((key, bundle, signals))

    # Count distinct root sessions per signal class for >= 2 recurrence threshold.
    class_counts: dict[str, int] = {}
    for _, _, signals in root_entries:
        for sig_cls in set(signals["signal_classes"]):
            class_counts[sig_cls] = class_counts.get(sig_cls, 0) + 1

    single_session_candidates: list[dict[str, Any]] = []
    flagged_sessions: list[dict[str, Any]] = []
    for _, bundle, signals in root_entries:
        qualifying_classes: list[str] = []
        is_single_rescue = False
        for sig_cls in signals["signal_classes"]:
            if sig_cls in ("learning_proposal_rescue", "explicit_directive"):
                qualifying_classes.append(sig_cls)
                is_single_rescue = True
            elif class_counts.get(sig_cls, 0) >= 2:
                qualifying_classes.append(sig_cls)
        if not qualifying_classes:
            continue
        item = {
            "session_key": bundle["salted_key"],
            "surface": bundle["surface"],
            "started_at_iso": bundle["cursor"].get("started_at_iso"),
            "ended_at_iso": bundle["cursor"].get("ended_at_iso"),
            "signal_classes": qualifying_classes,
            "learning_proposal_state": signals["learning_proposal_state"],
            "user_snippets": signals["user_snippets"],
            "metrics": {
                "error_steps": signals["error_steps"],
                "repeated_errors": signals["repeated_errors"],
                "permission_denials": signals["permission_denials"],
                "duplicate_reads": signals["duplicate_reads"],
                "serial_read_turns": signals["serial_read_turns"],
                "cache_miss_spikes": signals["cache_miss_spikes"],
            },
        }
        if is_single_rescue and len(single_session_candidates) < MAX_SINGLE_SESSION_PROPOSALS:
            single_session_candidates.append(item)
            flagged_sessions.append(item)
        elif not is_single_rescue:
            flagged_sessions.append(item)

    max_flagged = max(0, int(args.max_flagged_sessions))
    flagged_sessions = flagged_sessions[:max_flagged]
    pending_outbox = _find_pending_outbox_count(state_dir)

    if not flagged_sessions and not discovery["sandbox_suspected"] and pending_outbox == 0:
        sys.stdout.write(
            f"Clean sweep — {len(root_entries)} root sessions checked (Desktop/CLI/IDE), no config changes needed.\n"
        )
        return 0

    output = {
        "schema_version": STATE_SCHEMA_VERSION,
        "root_sessions_checked": len(root_entries),
        "skipped_self_audit": skipped_self_audit,
        "unreadable_sessions": unreadable_sessions,
        "missing_surfaces": discovery["missing_surfaces"],
        "unreadable_surfaces": discovery["unreadable_surfaces"],
        "sandbox_suspected": discovery["sandbox_suspected"],
        "sandbox_reasons": discovery["sandbox_reasons"],
        "pending_outbox_count": pending_outbox,
        "flagged_count": len(flagged_sessions),
        "single_session_candidates": single_session_candidates,
        "flagged_sessions": flagged_sessions,
    }
    sys.stdout.write(json.dumps(output, indent=2) + "\n")
    return 0


TOP_LEVEL_PROPOSAL_KEYS = frozenset(
    {"schema_version", "sweep_id", "contributing_sessions", "proposals"}
)
PROPOSAL_KEYS = frozenset(
    {
        "target_path",
        "target_anchor",
        "topic_slug",
        "signal_class",
        "enforcement_level",
        "estimated_always_on_token_delta",
        "ablation_offset_target",
        "distinct_root_sessions",
        "surfaces_seen",
        "pattern_summary",
        "root_cause",
        "proposed_change",
        "verification_cmd",
        "blind_verifier",
    }
)
ALLOWED_SIGNAL_CLASSES = frozenset(
    {
        "learning_proposal_rescue",
        "explicit_directive",
        "user_correction",
        "repeated_error",
        "permission_friction",
        "passive_waste",
    }
)
ALLOWED_ENFORCEMENT_LEVELS = frozenset(
    {"mechanical_check", "skill", "model_decision_rule", "always_on_rule"}
)
ALLOWED_SURFACES = frozenset({"desktop", "cli", "ide"})
ALLOWED_VERIFICATION_PREFIXES = (
    "python3 -m unittest",
    "./antigravity/setup.sh --validate",
    "./antigravity/tests/run_tests.sh",
    "bash -n ",
    "shellcheck ",
    "git diff --stat",
)
SHELL_META_RE = re.compile(r"(?:;|&&|\|\||\||`|\$\(|>|<|\n|\r)")
TOPIC_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,47}$")
ALLOWED_NEW_TARGET_RES = (
    re.compile(r"^(?:antigravity/skills|shared/skills|\.agents/skills)/[a-z0-9-]+/SKILL\.md$"),
    re.compile(r"^antigravity/\.agents/rules/[a-z0-9-]+\.md$"),
)
URL_RE = re.compile(r"(?:https?://|ssh://|\bgit@)", re.IGNORECASE)
GRANULAR_TS_RE = re.compile(r"(?:\b[0-2]\d:[0-5]\d\b|T\d{2}:\d{2})")
LONG_QUOTE_RE = re.compile(r'(?:"[^"]{32,}"|\'[^\']{32,}\')')
CODE_FENCE_BLOCK_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
GENERIC_WORKSPACE_DIRS = frozenset(
    {
        "home",
        "users",
        "work",
        "src",
        "repos",
        "repo",
        "code",
        "projects",
        "project",
        "personal",
        "agent-config",
        "antigravity",
        "shared",
        "claude",
        "codex",
        "tests",
        "docs",
        "scripts",
        "skills",
        "config",
        "local",
        "main",
    }
)

# Split fragments avoid triggering literal secret or FORBIDDEN_LOCAL_PATTERNS scans in this repo.
_SANITIZER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(r"-----BEGIN (?:[A-Z0-9_-]+ )?PRIVATE KEY-----")),
    ("cloud_token", re.compile(r"\b(?:AK" + r"IA|AS" + r"IA)[0-9A-Z]{16}\b")),
    ("vcs_token", re.compile(r"\b(?:gh" + r"[pousr]_[A-Za-z0-9_]{20,}|gl" + r"pat-[0-9a-zA-Z\-_]{20,})")),
    ("api_token", re.compile(r"\b(?:sk" + r"-[A-Za-z0-9_\-]{20,}|xox" + r"[baprs]-[0-9a-zA-Z\-]{10,})")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_\-]{5,}\.eyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}\b")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{16,}", re.IGNORECASE)),
    ("env_assignment", re.compile(r"(?:^|\s)[A-Z][A-Z0-9_]{2,}=\S+")),
    ("secret_uri", re.compile(r"(?:" + r"op://|arn:aws:secretsmanager:|sm://)", re.IGNORECASE)),
    ("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("url", URL_RE),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("ipv6", re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){3,}[0-9a-fA-F]{1,4}\b")),
    ("aws_arn", re.compile(r"\barn:aws:[a-z0-9\-]+:[a-z0-9\-]*:\d{12}:", re.IGNORECASE)),
    ("aws_account_id", re.compile(r"\b\d{12}\b")),
    ("raw_uuid", UUID_RE),
    ("local_home_path", re.compile(r"(?:/ho" + r"me/|/Us" + r"ers/|C:\\Us" + r"ers\\|/mnt/[a-zA-Z]/Us" + r"ers/)")),
    ("forbidden_local_term", re.compile(r"\b(?:Aurora\s+DX|W" + r"SL2|Distrobox|1Password|self-hosted\s+GitLab|glab)\b", re.IGNORECASE)),
    ("ai_attribution", re.compile(r"(?:Co-" + r"Authored-By:|Gen" + r"erated by\b)", re.IGNORECASE)),
)
_ENTROPY_TOKEN_RE = re.compile(r"[A-Za-z0-9!@#$%^&*_\-+=:/?.~]{20,}")


def _validate_text_field(field_name: str, value: Any, max_len: int) -> str:
    """Validate string proposal field length and forbid raw quotes, long fences, URLs, HTML comments, and clock times."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Proposal field {field_name} must be a non-empty string")
    if len(value) > max_len:
        raise ValueError(f"Proposal field {field_name} exceeds {max_len} chars")
    if any(line.lstrip().startswith(">") for line in value.splitlines()):
        raise ValueError(f"Proposal field {field_name} contains a blockquote")
    if LONG_QUOTE_RE.search(value):
        raise ValueError(f"Proposal field {field_name} contains a quoted span >= 32 chars")
    for match in CODE_FENCE_BLOCK_RE.finditer(value):
        if len(match.group(1).splitlines()) > 4:
            raise ValueError(f"Proposal field {field_name} contains a code fence > 4 lines")
    if URL_RE.search(value):
        raise ValueError(f"Proposal field {field_name} contains a URL")
    if "<!--" in value or "-->" in value:
        raise ValueError(f"Proposal field {field_name} contains an HTML comment")
    if GRANULAR_TS_RE.search(value):
        raise ValueError(f"Proposal field {field_name} contains a granular timestamp")
    return value


def validate_proposals_schema(payload: dict[str, Any], tracked_files: set[str]) -> list[dict[str, Any]]:
    """Validate Stage 2A/2V closed-schema proposals payload and return validated proposals."""
    if not isinstance(payload, dict):
        raise ValueError("Proposals payload must be a JSON object")
    if set(payload.keys()) != TOP_LEVEL_PROPOSAL_KEYS:
        raise ValueError("Proposals payload keys do not match closed schema")
    if payload.get("schema_version") != STATE_SCHEMA_VERSION:
        raise ValueError("Unsupported proposals schema_version")
    sweep_id = payload.get("sweep_id")
    if not isinstance(sweep_id, str) or not re.match(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{8}$", sweep_id):
        raise ValueError("Invalid sweep_id")
    contributing = payload.get("contributing_sessions")
    if not isinstance(contributing, list) or not all(isinstance(s, str) and ":" in s for s in contributing):
        raise ValueError("contributing_sessions must be a list of salted session keys")
    proposals = payload.get("proposals")
    if not isinstance(proposals, list):
        raise ValueError("proposals must be a list")

    validated: list[dict[str, Any]] = []
    for raw in proposals:
        if not isinstance(raw, dict) or set(raw.keys()) != PROPOSAL_KEYS:
            raise ValueError("Proposal keys do not match closed schema")
        if raw.get("blind_verifier") != "PASS":
            raise ValueError("Proposal did not pass blind verifier")
        target_path = raw.get("target_path")
        if not isinstance(target_path, str):
            raise ValueError("target_path must be a string")
        is_allowed_new = any(pat.match(target_path) for pat in ALLOWED_NEW_TARGET_RES)
        if target_path not in tracked_files and not is_allowed_new:
            raise ValueError("target_path is outside tracked files and allowed new skill/rule patterns")
        target_anchor = raw.get("target_anchor")
        if not isinstance(target_anchor, str) or not re.match(r"^[a-z0-9][a-z0-9_-]{0,63}$", target_anchor):
            raise ValueError("Invalid target_anchor")
        topic_slug = raw.get("topic_slug")
        if not isinstance(topic_slug, str) or not TOPIC_SLUG_RE.match(topic_slug):
            raise ValueError("Invalid topic_slug")
        if raw.get("signal_class") not in ALLOWED_SIGNAL_CLASSES:
            raise ValueError("Invalid signal_class")
        if raw.get("enforcement_level") not in ALLOWED_ENFORCEMENT_LEVELS:
            raise ValueError("Invalid enforcement_level")
        delta = raw.get("estimated_always_on_token_delta")
        if isinstance(delta, bool) or not isinstance(delta, int) or delta < 0:
            raise ValueError("estimated_always_on_token_delta must be a non-negative integer")
        offset_target = raw.get("ablation_offset_target")
        if not isinstance(offset_target, str):
            raise ValueError("ablation_offset_target must be a string")
        if delta > 0 and offset_target not in tracked_files:
            raise ValueError("ablation_offset_target must name a tracked file when token delta > 0")
        distinct_roots = raw.get("distinct_root_sessions")
        if isinstance(distinct_roots, bool) or not isinstance(distinct_roots, int) or distinct_roots < 1:
            raise ValueError("distinct_root_sessions must be an integer >= 1")
        surfaces = raw.get("surfaces_seen")
        if not isinstance(surfaces, list) or not surfaces or not set(surfaces).issubset(ALLOWED_SURFACES):
            raise ValueError("Invalid surfaces_seen")

        _validate_text_field("pattern_summary", raw.get("pattern_summary"), 280)
        _validate_text_field("root_cause", raw.get("root_cause"), 280)
        _validate_text_field("proposed_change", raw.get("proposed_change"), 500)

        ver_cmd = raw.get("verification_cmd")
        if not isinstance(ver_cmd, str) or not any(ver_cmd.startswith(prefix) for prefix in ALLOWED_VERIFICATION_PREFIXES):
            raise ValueError("verification_cmd does not start with an allowlisted prefix")
        if SHELL_META_RE.search(ver_cmd):
            raise ValueError("verification_cmd contains forbidden shell metacharacters")
        validated.append(dict(raw))
    return validated


def _extract_workspace_slugs(raw_path: str, repo_root_name: str) -> set[str]:
    """Extract non-generic >= 4-char workspace directory slugs from a path string."""
    slugs: set[str] = set()
    normalized = raw_path.replace("\\", "/")
    if repo_root_name and f"/{repo_root_name}" in normalized:
        return slugs
    for segment in normalized.split("/"):
        cleaned = segment.strip().lower()
        if len(cleaned) >= 4 and cleaned not in GENERIC_WORKSPACE_DIRS and re.match(r"^[a-z0-9][a-z0-9._-]+$", cleaned):
            if not re.match(r"^[a-z0-9_-]+\.(?:py|md|json|sh|ts|tsx|go|yml|yaml|txt)$", cleaned):
                slugs.add(cleaned)
    return slugs


def _load_privacy_blocklist_entries(repo_root: Path) -> set[str]:
    """Read optional gitignored `.local/privacy-blocklist.txt` terms (blank/# lines skipped)."""
    bl_path = repo_root / ".local" / "privacy-blocklist.txt"
    if not bl_path.is_file() or bl_path.is_symlink():
        return set()
    entries: set[str] = set()
    try:
        for line in bl_path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if len(stripped) >= 4:
                entries.add(stripped.lower())
    except OSError:
        return set()
    return entries


def build_auto_blocklist(scanned_workspaces: set[str], home: Path, repo_root: Path) -> set[str]:
    """Build an in-memory-only blocklist of sibling workspace slugs and optional local blocklist terms."""
    repo_name = repo_root.name.lower()
    terms: set[str] = set()

    for raw_ws in scanned_workspaces:
        terms.update(_extract_workspace_slugs(raw_ws, repo_name))

    # Non-fatal when antigravity-cli/settings.json is ENOENT (Windows or terminal sandbox).
    cli_settings = home / ".gemini" / "antigravity-cli" / "settings.json"
    if cli_settings.is_file():
        try:
            data = json.loads(cli_settings.read_text(encoding="utf-8"))
            for ws in data.get("trustedWorkspaces", []):
                if isinstance(ws, str):
                    terms.update(_extract_workspace_slugs(ws, repo_name))
        except (OSError, json.JSONDecodeError, AttributeError):
            pass

    env_local = repo_root / ".env.local"
    if env_local.is_file() and not env_local.is_symlink():
        try:
            for line in env_local.read_text(encoding="utf-8", errors="replace").splitlines():
                stripped = line.strip()
                if stripped.startswith("#") or "=" not in stripped:
                    continue
                key, val = stripped.split("=", 1)
                if "WORKSPACE" in key.upper():
                    for item in val.strip().strip('"').strip("'").split(os.pathsep):
                        terms.update(_extract_workspace_slugs(item, repo_name))
        except OSError:
            pass

    mcp_local = repo_root / ".local" / "mcp_config.json"
    if mcp_local.is_file() and not mcp_local.is_symlink():
        try:
            mcp_data = json.loads(mcp_local.read_text(encoding="utf-8"))
            servers = mcp_data.get("mcpServers", {})
            if isinstance(servers, dict):
                for srv in servers.values():
                    if isinstance(srv, dict):
                        for arg in srv.get("args", []):
                            if isinstance(arg, str) and ("/" in arg or "\\" in arg):
                                terms.update(_extract_workspace_slugs(arg, repo_name))
        except (OSError, json.JSONDecodeError):
            pass

    terms.update(_load_privacy_blocklist_entries(repo_root))
    return terms


def load_runtime_terms(env: Mapping[str, str], repo_root: Path) -> set[str]:
    """Load dynamic runtime identity terms (len >= 4) from env and git config."""
    terms: set[str] = set()
    for key in ("USER", "LOGNAME", "HOSTNAME"):
        val = env.get(key, "").strip().lower()
        if len(val) >= 4:
            terms.add(val)
    home_val = env.get("HOME", "").strip()
    if home_val:
        base = Path(home_val).name.lower()
        if len(base) >= 4:
            terms.add(base)
    for cfg_key in ("user.name", "user.email"):
        try:
            res = subprocess.run(
                ["git", "config", cfg_key],
                cwd=repo_root,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0:
                val = res.stdout.strip().lower()
                if len(val) >= 4:
                    terms.add(val)
        except (OSError, subprocess.SubprocessError):
            pass
    return terms


def _shannon_entropy(token: str) -> float:
    """Compute Shannon entropy in bits per character."""
    if not token:
        return 0.0
    counts: dict[str, int] = {}
    for ch in token:
        counts[ch] = counts.get(ch, 0) + 1
    length = len(token)
    return -sum((cnt / length) * math.log2(cnt / length) for cnt in counts.values())


def _is_high_entropy_secret(token: str) -> bool:
    """Return True for >= 20-char mixed-class (>= 3 classes) tokens with entropy >= 4.0 bits/char."""
    if len(token) < 20:
        return False
    classes = 0
    if any(ch.islower() for ch in token):
        classes += 1
    if any(ch.isupper() for ch in token):
        classes += 1
    if any(ch.isdigit() for ch in token):
        classes += 1
    if any(not ch.isalnum() for ch in token):
        classes += 1
    return classes >= 3 and _shannon_entropy(token) >= 4.0


def sanitize_proposal(
    proposal: dict[str, Any],
    blocklist: set[str],
    tracked_files: set[str],
    runtime_terms: set[str],
) -> tuple[bool, str | None]:
    """Deterministically screen a proposal for secrets, PII, entropy, attribution, and blocklisted terms."""
    try:
        fields = [
            str(proposal.get("topic_slug", "")),
            str(proposal.get("target_anchor", "")),
            str(proposal.get("pattern_summary", "")),
            str(proposal.get("root_cause", "")),
            str(proposal.get("proposed_change", "")),
            str(proposal.get("verification_cmd", "")),
        ]
        combined = "\n".join(fields)
        for category, pattern in _SANITIZER_PATTERNS:
            if pattern.search(combined):
                return False, category

        lowered = combined.lower()
        for rterm in runtime_terms:
            if len(rterm) >= 4 and rterm.lower() in lowered:
                return False, "runtime_identity"

        for bterm in blocklist:
            if len(bterm) >= 4 and bterm.lower() in lowered:
                return False, "blocklist_term"

        for match in _ENTROPY_TOKEN_RE.findall(combined):
            if match in tracked_files or any(match.startswith(t) for t in tracked_files):
                continue
            if _is_high_entropy_secret(match):
                return False, "high_entropy_token"
        return True, None
    except Exception:
        return False, "sanitizer_error"
