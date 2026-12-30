"""Surface discovery, sandbox virtualization detection, and incremental JSONL cursor reading."""

from __future__ import annotations

import datetime
import errno
import hashlib
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .constants import HEAD_HASH_BYTES, HEAD_HASH_HEX_LEN
from .state import _format_iso_utc, _parse_iso_utc


def _classify_surface_name(path: Path) -> str:
    """Infer surface label (`desktop`, `cli`, `ide`, or `custom`) from a brain root path."""
    lowered_parts = [part.lower() for part in path.parts]
    if "antigravity-cli" in lowered_parts:
        return "cli"
    if "antigravity-ide" in lowered_parts:
        return "ide"
    if "antigravity" in lowered_parts:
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
        for brain_path in brain_dirs:
            targets.append((_classify_surface_name(brain_path), brain_path))
    elif env.get("LEARN_AUDIT_BRAIN_DIRS"):
        for raw_dir in env["LEARN_AUDIT_BRAIN_DIRS"].split(os.pathsep):
            if raw_dir.strip():
                brain_path = Path(raw_dir.strip())
                targets.append((_classify_surface_name(brain_path), brain_path))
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

    for surface_name, brain_path in targets:
        try:
            entries = list(brain_path.iterdir())
        except FileNotFoundError:
            missing_surfaces.append(str(brain_path))
            continue
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                unreadable_surfaces.append(str(brain_path))
                continue
            if exc.errno == errno.ENOENT:
                missing_surfaces.append(str(brain_path))
                continue
            unreadable_surfaces.append(str(brain_path))
            continue

        surfaces.append((surface_name, brain_path))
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
        head_bytes = handle.read(length)
    return hashlib.sha256(head_bytes).hexdigest()[:HEAD_HASH_HEX_LEN]


def read_incremental_transcript(
    path: Path,
    cursor: dict[str, Any] | None,
    min_age_minutes: int,
    days: int,
    now_utc: datetime.datetime,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Read newly appended JSONL records with rewrite reset, trailing-line tolerance, and ended_at windowing."""
    file_stat = path.stat()
    now_timestamp = now_utc.timestamp()
    if min_age_minutes > 0 and file_stat.st_mtime > now_timestamp - (min_age_minutes * 60):
        return [], None
    cutoff_dt = now_utc - datetime.timedelta(days=days)
    if file_stat.st_mtime < cutoff_dt.timestamp():
        return [], None

    prev_offset = cursor.get("byte_offset") if isinstance(cursor, dict) else None
    prev_head_len = cursor.get("head_len") if isinstance(cursor, dict) else None
    can_resume = False
    if (
        isinstance(cursor, dict)
        and isinstance(prev_offset, int)
        and 0 < prev_offset <= file_stat.st_size
        and isinstance(prev_head_len, int)
        and 0 < prev_head_len <= file_stat.st_size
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
            position_before = handle.tell()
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
                byte_offset = position_before
                break
            if not isinstance(record, dict):
                byte_offset = handle.tell()
                line_index += 1
                continue
            new_records.append(record)
            byte_offset = handle.tell()
            line_index += 1
            record_dt = _parse_iso_utc(record.get("created_at"))
            if record_dt is not None:
                if started_dt is None or record_dt < started_dt:
                    started_dt = record_dt
                if ended_dt is None or record_dt > ended_dt:
                    ended_dt = record_dt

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


def _read_all_records(path: Path) -> list[dict[str, Any]]:
    """Read complete JSONL records from `transcript.jsonl` for full-session classification."""
    records: list[dict[str, Any]] = []
    with path.open("rb") as handle:
        for raw_line in handle:
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
    return records
