"""State directory confinement, locking, atomic JSON/text writes, outbox checks, and quarantine."""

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
from pathlib import Path
from typing import Any

from .constants import LockBusyError, SKILL_NAME, STATE_SCHEMA_VERSION


def _parse_iso_utc(raw_timestamp: Any) -> datetime.datetime | None:
    """Parse an ISO-8601 timestamp into a timezone-aware UTC datetime."""
    if not isinstance(raw_timestamp, str) or not raw_timestamp.strip():
        return None
    normalized_text = raw_timestamp.strip()
    if normalized_text.endswith("Z"):
        normalized_text = normalized_text[:-1] + "+00:00"
    try:
        parsed_dt = datetime.datetime.fromisoformat(normalized_text)
    except ValueError:
        return None
    if parsed_dt.tzinfo is None:
        return parsed_dt.replace(tzinfo=datetime.timezone.utc)
    return parsed_dt.astimezone(datetime.timezone.utc)


def _format_iso_utc(timestamp: datetime.datetime) -> str:
    """Format a datetime as UTC ISO-8601 with trailing Z."""
    return timestamp.astimezone(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def open_state_dir(state_dir: Path) -> Path:
    """Create or validate the private state directory (0700, rejecting symlinks)."""
    if state_dir.is_symlink():
        raise ValueError(f"State directory must not be a symlink: {state_dir}")
    if state_dir.exists():
        pre_stat = os.lstat(state_dir)
        if stat.S_ISLNK(pre_stat.st_mode) or not stat.S_ISDIR(pre_stat.st_mode):
            raise ValueError(f"State path is not a regular directory: {state_dir}")
        os.chmod(state_dir, 0o700)
    else:
        state_dir.mkdir(parents=True, mode=0o700)
        os.chmod(state_dir, 0o700)
    dir_stat = os.lstat(state_dir)
    if stat.S_ISLNK(dir_stat.st_mode) or not stat.S_ISDIR(dir_stat.st_mode):
        raise ValueError(f"State directory failed confinement check: {state_dir}")
    if stat.S_IMODE(dir_stat.st_mode) != 0o700:
        raise PermissionError(f"State directory must have mode 0700: {state_dir}")
    return state_dir


def _assert_not_symlink(path: Path) -> None:
    """Reject paths that are symbolic links."""
    try:
        path_stat = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(path_stat.st_mode):
        raise ValueError(f"State file must not be a symlink: {path}")


def acquire_sweep_lock(state_dir: Path) -> int:
    """Acquire a non-blocking exclusive flock on `<state_dir>/sweep.lock`."""
    open_state_dir(state_dir)
    lock_path = state_dir / "sweep.lock"
    _assert_not_symlink(lock_path)
    open_flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    try:
        lock_fd = os.open(lock_path, open_flags, 0o600)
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


def _load_json_nofollow(path: Path) -> tuple[bool, Any]:
    """Read a regular JSON file without following symlinks; return (False, None) only when absent."""
    no_follow = getattr(os, "O_NOFOLLOW", 0)
    if not no_follow and path.is_symlink():
        raise ValueError(f"State file must not be a symlink: {path}")
    open_flags = os.O_RDONLY | no_follow | getattr(os, "O_NONBLOCK", 0)
    try:
        file_fd = os.open(path, open_flags)
    except FileNotFoundError:
        return False, None
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError(f"State file must not be a symlink: {path}") from exc
        raise
    try:
        file_stat = os.fstat(file_fd)
        if not stat.S_ISREG(file_stat.st_mode):
            raise ValueError(f"State path is not a regular file: {path}")
        if hasattr(fcntl, "F_GETFL") and hasattr(fcntl, "F_SETFL"):
            current_flags = fcntl.fcntl(file_fd, fcntl.F_GETFL)
            fcntl.fcntl(file_fd, fcntl.F_SETFL, current_flags & ~getattr(os, "O_NONBLOCK", 0))
    except BaseException:
        os.close(file_fd)
        raise
    with os.fdopen(file_fd, "r", encoding="utf-8") as handle:
        return True, json.load(handle)


def _outbox_filename(fingerprint: str, target_scope: str) -> str:
    """Return a target-scoped outbox filename so repos and local mode never collide."""
    base_name = fingerprint.replace(":", "_")
    if target_scope == "local":
        return f"{base_name}-local.json"
    scope_hash = hashlib.sha256(target_scope.encode("utf-8")).hexdigest()[:8]
    return f"{base_name}-{scope_hash}.json"


def _fingerprint_state_key(fingerprint: str, issue_repo: str) -> str:
    """Return a repo-scoped key for state['fingerprints']."""
    return f"{issue_repo.lower()}|{fingerprint}"


def _unlink_if_regular(path: Path) -> None:
    """Unlink a regular non-symlink file if present."""
    try:
        path_stat = os.lstat(path)
    except FileNotFoundError:
        return
    if not stat.S_ISLNK(path_stat.st_mode) and stat.S_ISREG(path_stat.st_mode):
        path.unlink(missing_ok=True)


def load_state(state_dir: Path) -> dict[str, Any]:
    """Load `state.json` (0600, no symlink) or initialize a fresh schema v1 state dict."""
    open_state_dir(state_dir)
    state_path = state_dir / "state.json"
    exists, state_data = _load_json_nofollow(state_path)
    if not exists:
        return {
            "schema_version": STATE_SCHEMA_VERSION,
            "install_salt": secrets.token_hex(16),
            "sessions": {},
            "fingerprints": {},
        }
    if not isinstance(state_data, dict) or state_data.get("schema_version") != STATE_SCHEMA_VERSION:
        raise ValueError(f"Unsupported state.json schema in {state_path}")
    if not isinstance(state_data.get("install_salt"), str) or len(state_data["install_salt"]) < 16:
        raise ValueError("Invalid install_salt in state.json")
    state_data.setdefault("sessions", {})
    state_data.setdefault("fingerprints", {})
    return state_data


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
    temp_fd, temp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=target_path.parent)
    temp_path = Path(temp_name)
    try:
        os.chmod(temp_path, 0o600)
        with os.fdopen(temp_fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        _assert_not_symlink(target_path)
        os.replace(temp_path, target_path)
        _fsync_dir(target_path.parent)
    except BaseException:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def save_state_atomic(state_dir: Path, state: dict[str, Any]) -> None:
    """Atomically persist `<state_dir>/state.json` with mode 0600."""
    save_json_atomic(state_dir / "state.json", state)


def _write_text_atomic_0600(target_path: Path, text: str) -> None:
    """Atomically write UTF-8 text with mode 0600, fsync, and symlink rejection."""
    open_state_dir(target_path.parent)
    _assert_not_symlink(target_path)
    temp_fd, temp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".md", dir=target_path.parent)
    temp_path = Path(temp_name)
    try:
        os.chmod(temp_path, 0o600)
        with os.fdopen(temp_fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        _assert_not_symlink(target_path)
        os.replace(temp_path, target_path)
        _fsync_dir(target_path.parent)
    except BaseException:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def hash_session_key(surface: str, session_id: str, install_salt: str) -> str:
    """Return a salted SHA-256 session key so raw UUIDs are never written to state."""
    digest = hashlib.sha256(f"{install_salt}:{session_id}".encode("utf-8")).hexdigest()
    return f"{surface}:{digest}"


def _merge_cursor_preserving_quarantine(
    existing: dict[str, Any] | None,
    incoming: dict[str, Any],
) -> dict[str, Any]:
    """Advance cursor without ever downgrading quarantine_count or sticky skipped_unsanitizable."""
    merged = dict(incoming)
    if isinstance(existing, dict):
        old_count = int(existing.get("quarantine_count", 0))
        new_count = int(incoming.get("quarantine_count", 0))
        merged["quarantine_count"] = max(old_count, new_count)
        if existing.get("status") == "skipped_unsanitizable" or merged["quarantine_count"] >= 2:
            merged["status"] = "skipped_unsanitizable"
    return merged


def _inspect_outbox(state_dir: Path) -> tuple[int, int]:
    """Return (pending_count, error_count) for outbox/*.json; reject symlinked/non-dir outbox."""
    outbox_dir = state_dir / "outbox"
    try:
        dir_stat = os.lstat(outbox_dir)
    except FileNotFoundError:
        return 0, 0
    if stat.S_ISLNK(dir_stat.st_mode) or not stat.S_ISDIR(dir_stat.st_mode):
        raise ValueError(f"Outbox path is not a regular directory: {outbox_dir}")
    pending_count = 0
    error_count = 0
    try:
        with os.scandir(outbox_dir) as scanner:
            entry_paths = sorted(
                (Path(entry.path) for entry in scanner if entry.name.endswith(".json")),
                key=lambda item: item.name,
            )
    except OSError:
        return 0, 1
    for entry_path in entry_paths:
        try:
            exists, record = _load_json_nofollow(entry_path)
        except (OSError, ValueError, json.JSONDecodeError):
            error_count += 1
            continue
        if not exists:
            continue
        if not isinstance(record, dict):
            error_count += 1
            continue
        if record.get("status") == "pending_publish":
            pending_count += 1
    return pending_count, error_count


def _find_pending_outbox_count(state_dir: Path) -> int:
    """Count pending or unreadable outbox JSON files so clean sweeps/unlinks fail closed."""
    pending_count, error_count = _inspect_outbox(state_dir)
    return pending_count + error_count


def _quarantine_sessions(state: dict[str, Any], session_keys: list[str], now_utc: datetime.datetime) -> None:
    """Increment quarantine_count for sessions; transition to skipped_unsanitizable on 2nd strike."""
    sessions = state.setdefault("sessions", {})
    now_iso = _format_iso_utc(now_utc)
    for session_key in dict.fromkeys(session_keys):
        entry = sessions.get(session_key)
        if not isinstance(entry, dict):
            entry = {
                "last_line_index": 0,
                "byte_offset": 0,
                "head_len": 0,
                "head_hash": "",
                "started_at_iso": None,
                "ended_at_iso": None,
                "status": "swept",
                "quarantine_count": 0,
                "updated_at_iso": now_iso,
            }
            sessions[session_key] = entry
        strike_count = int(entry.get("quarantine_count", 0)) + 1
        entry["quarantine_count"] = strike_count
        entry["updated_at_iso"] = now_iso
        if strike_count >= 2:
            entry["status"] = "skipped_unsanitizable"
