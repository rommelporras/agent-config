#!/usr/bin/env python3
"""Cross-surface transcript sweep and privilege-separated publisher for learn-brain-sweep."""

from __future__ import annotations

import datetime
import errno
import fcntl
import hashlib
import json
import os
import secrets
import stat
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
