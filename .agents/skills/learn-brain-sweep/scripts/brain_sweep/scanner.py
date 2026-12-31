"""Stage 1 deterministic read-only transcript scanner (never opens transcript_full.jsonl)."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any

from .constants import (
    DEFAULT_STATE_REL,
    HOME_INTERNAL_DIR_RE,
    INTERNAL_PATH_PREFIXES,
    LOCK_EXIT_CODE,
    MAX_SINGLE_SESSION_PROPOSALS,
    SKILL_NAME,
    STATE_SCHEMA_VERSION,
    LockBusyError,
    resolve_repo_root,
)
from .detectors import detect_root_signals
from .discovery import _read_all_records, discover_surfaces, read_incremental_transcript
from .sanitizer import _load_ephemeral_blocklist_terms, build_auto_blocklist
from .sessions import _iter_record_tool_calls, collapse_root_sessions, is_self_audit_session
from .state import (
    _find_pending_outbox_count,
    _parse_iso_utc,
    _unlink_if_regular,
    acquire_sweep_lock,
    hash_session_key,
    load_state,
    open_state_dir,
    save_json_atomic,
    save_state_atomic,
)


def _resolve_scan_paths(args: argparse.Namespace) -> tuple[Path, Path, Path, datetime.datetime]:
    """Resolve home, repository root, state directory, and current UTC timestamp for scan."""
    home = Path(getattr(args, "home", None) or Path.home())
    raw_repo_root = getattr(args, "repo_root", None)
    repo_root = Path(
        raw_repo_root if (raw_repo_root is not None and str(raw_repo_root).strip()) else resolve_repo_root()
    ).resolve()
    now_utc: datetime.datetime = getattr(args, "now_utc", None) or datetime.datetime.now(datetime.UTC)
    if getattr(args, "state_dir", None):
        state_dir = Path(args.state_dir)
    else:
        xdg_state = Path(os.environ.get("XDG_STATE_HOME", str(home / ".local" / "state")))
        state_dir = xdg_state / DEFAULT_STATE_REL
    return home, repo_root, state_dir, now_utc


def _merge_child_signals(
    root_bundle: dict[str, Any],
    collapsed_sessions: dict[str, dict[str, Any]],
    repo_root: Path,
) -> tuple[dict[str, Any], bool]:
    """Aggregate friction metrics from a root session and all linked child sessions."""
    root_signals = detect_root_signals(root_bundle, repo_root)
    root_has_new = bool(root_bundle.get("has_new_records"))
    for child_key in root_bundle["child_keys"]:
        child_bundle = collapsed_sessions.get(child_key)
        if not child_bundle:
            continue
        if child_bundle.get("has_new_records"):
            root_has_new = True
        child_signals = detect_root_signals(child_bundle, repo_root)
        for metric_key in (
            "error_steps",
            "repeated_errors",
            "permission_denials",
            "duplicate_reads",
            "serial_read_turns",
            "cache_miss_spikes",
        ):
            root_signals[metric_key] += child_signals[metric_key]
        for signal_class in child_signals["signal_classes"]:
            if (
                signal_class in ("repeated_error", "permission_friction", "passive_waste")
                and signal_class not in root_signals["signal_classes"]
            ):
                root_signals["signal_classes"].append(signal_class)
    return root_signals, root_has_new


def _collect_session_workspaces(full_records: list[dict[str, Any]]) -> set[str]:
    """Extract non-internal absolute Path/Cwd values referenced by tool calls in a session."""
    workspaces: set[str] = set()
    for record in full_records:
        for _, call_args in _iter_record_tool_calls(record):
            for path_key in ("Path", "Cwd"):
                raw_value = call_args.get(path_key)
                if isinstance(raw_value, str) and raw_value.startswith("/"):
                    normalized_path = raw_value.replace("\\", "/")
                    if normalized_path.startswith(INTERNAL_PATH_PREFIXES) or HOME_INTERNAL_DIR_RE.search(
                        normalized_path
                    ):
                        continue
                    workspaces.add(raw_value)
    return workspaces


def _is_recent_quarantined_session(
    prior_cursor: Any,
    transcript_path: Path,
    cutoff_utc: datetime.datetime,
) -> tuple[bool, bool]:
    """Return (should_skip, counts_as_recent) for sessions marked skipped_unsanitizable."""
    if not isinstance(prior_cursor, dict) or prior_cursor.get("status") != "skipped_unsanitizable":
        return False, False
    prior_ended = _parse_iso_utc(prior_cursor.get("ended_at_iso"))
    if prior_ended is None:
        prior_ended = datetime.datetime.fromtimestamp(transcript_path.stat().st_mtime, tz=datetime.UTC)
    return True, (prior_ended >= cutoff_utc)


def _collect_surface_sessions(
    discovery: dict[str, Any],
    state: dict[str, Any],
    args: argparse.Namespace,
    now_utc: datetime.datetime,
) -> tuple[dict[str, dict[str, Any]], set[str], int, int, int]:
    """Read incremental transcripts across discovered surfaces while preserving scanner patch hooks."""
    sessions: dict[str, dict[str, Any]] = {}
    scanned_workspaces: set[str] = set()
    skipped_self_audit = 0
    skipped_unsanitizable = 0
    unreadable_sessions = 0
    cutoff_utc = now_utc - datetime.timedelta(days=args.days)

    for surface_name, brain_path in discovery["surfaces"]:
        try:
            session_entries = sorted(brain_path.iterdir())
        except OSError:
            discovery["unreadable_surfaces"].append(str(brain_path))
            continue
        for session_entry in session_entries:
            transcript_path = session_entry / ".system_generated" / "logs" / "transcript.jsonl"
            try:
                if not session_entry.is_dir() or not transcript_path.is_file():
                    continue
                salted_key = hash_session_key(surface_name, session_entry.name, state["install_salt"])
                prior_cursor = state["sessions"].get(salted_key)
                is_quarantined, is_recent = _is_recent_quarantined_session(prior_cursor, transcript_path, cutoff_utc)
                if is_quarantined:
                    if is_recent:
                        skipped_unsanitizable += 1
                    continue
                new_records, cursor = read_incremental_transcript(
                    transcript_path,
                    prior_cursor,
                    min_age_minutes=args.min_age_minutes,
                    days=args.days,
                    now_utc=now_utc,
                )
                if cursor is None:
                    continue
                # Analyze full transcript.jsonl for root collapsing, self-audit, and learning_proposal.md state.
                full_records = new_records if prior_cursor is None else _read_all_records(transcript_path)
            except OSError:
                unreadable_sessions += 1
                continue
            if is_self_audit_session(full_records):
                skipped_self_audit += 1
                continue
            raw_key = f"{surface_name}:{session_entry.name}"
            sessions[raw_key] = {
                "surface": surface_name,
                "session_id": session_entry.name,
                "salted_key": salted_key,
                "session_dir": session_entry,
                "records": full_records,
                "cursor": cursor,
                "has_new_records": bool(new_records) or (prior_cursor is None),
            }
            scanned_workspaces.update(_collect_session_workspaces(full_records))

    return sessions, scanned_workspaces, skipped_self_audit, skipped_unsanitizable, unreadable_sessions


def _build_flagged_summary_item(bundle: dict[str, Any], signals: dict[str, Any], qualifying_classes: list[str]) -> dict[str, Any]:
    """Assemble the Stage 1 summary dictionary emitted for a flagged root session."""
    return {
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


def _select_flagged_sessions(
    root_entries: list[tuple[str, dict[str, Any], dict[str, Any], bool]],
    max_flagged_sessions: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Filter qualifying root sessions using single-rescue and >= 2 recurrence thresholds."""
    # Count distinct root sessions per signal class for >= 2 recurrence threshold.
    signal_class_counts: dict[str, int] = {}
    for _, _, signals, _ in root_entries:
        for signal_class in set(signals["signal_classes"]):
            signal_class_counts[signal_class] = signal_class_counts.get(signal_class, 0) + 1

    single_session_candidates: list[dict[str, Any]] = []
    flagged_sessions: list[dict[str, Any]] = []
    for _, bundle, signals, root_has_new in root_entries:
        if not root_has_new:
            continue
        qualifying_classes = [
            signal_class
            for signal_class in signals["signal_classes"]
            if signal_class in ("learning_proposal_rescue", "explicit_directive")
            or signal_class_counts.get(signal_class, 0) >= 2
        ]
        if not qualifying_classes:
            continue
        is_single_rescue = any(
            cls in ("learning_proposal_rescue", "explicit_directive") for cls in qualifying_classes
        )
        has_recurring = any(
            cls not in ("learning_proposal_rescue", "explicit_directive") for cls in qualifying_classes
        )
        summary_item = _build_flagged_summary_item(bundle, signals, qualifying_classes)
        if is_single_rescue and len(single_session_candidates) < MAX_SINGLE_SESSION_PROPOSALS:
            single_session_candidates.append(summary_item)
            flagged_sessions.append(summary_item)
        elif has_recurring:
            flagged_sessions.append(summary_item)

    had_qualifying_sessions = bool(flagged_sessions)
    flagged_sessions = flagged_sessions[: max(0, max_flagged_sessions)]
    flagged_keys = {item["session_key"] for item in flagged_sessions}
    single_session_candidates = [
        item for item in single_session_candidates if item["session_key"] in flagged_keys
    ]
    return flagged_sessions, single_session_candidates, had_qualifying_sessions


def _persist_ephemeral_scan_artifacts(
    state_dir: Path,
    root_entries: list[tuple[str, dict[str, Any], dict[str, Any], bool]],
    collapsed: dict[str, dict[str, Any]],
    flagged_keys: set[str],
    scanned_workspaces: set[str],
    home: Path,
    repo_root: Path,
    pending_outbox: int,
    had_qualifying_sessions: bool,
) -> dict[str, dict[str, Any]]:
    """Save ephemeral 0600 cursor and derived workspace blocklist artifacts for publish-time checks."""
    ephemeral_cursors: dict[str, dict[str, Any]] = {}
    for _, bundle, _, _ in root_entries:
        if bundle["salted_key"] in flagged_keys:
            ephemeral_cursors[bundle["salted_key"]] = bundle["cursor"]
            for child_key in bundle["child_keys"]:
                child_bundle = collapsed.get(child_key)
                if child_bundle:
                    ephemeral_cursors[child_bundle["salted_key"]] = child_bundle["cursor"]
    if ephemeral_cursors:
        save_json_atomic(state_dir / "last-scan-cursors.json", ephemeral_cursors)

    # Save ephemeral derived workspace slugs (0600, NOT in state.json) for publish-time blocking.
    slug_set = set(build_auto_blocklist(scanned_workspaces, home, repo_root))
    preserve_corrupt_blocklist = False
    if pending_outbox > 0:
        try:
            slug_set.update(_load_ephemeral_blocklist_terms(state_dir))
        except (OSError, ValueError, json.JSONDecodeError):
            preserve_corrupt_blocklist = True
    if not preserve_corrupt_blocklist:
        if slug_set:
            save_json_atomic(state_dir / "last-scan-blocklist.json", {"terms": sorted(slug_set)})
        elif pending_outbox == 0 and not had_qualifying_sessions:
            _unlink_if_regular(state_dir / "last-scan-blocklist.json")
    return ephemeral_cursors


def run_scan(args: argparse.Namespace) -> int:
    """Execute deterministic read-only Stage 1 transcript scan (never opens transcript_full.jsonl)."""
    home, repo_root, state_dir, now_utc = _resolve_scan_paths(args)
    open_state_dir(state_dir)
    try:
        lock_fd = acquire_sweep_lock(state_dir)
    except LockBusyError:
        sys.stderr.write(f"Another {SKILL_NAME} sweep holds the state lock.\n")
        return LOCK_EXIT_CODE

    try:
        state_existed = (state_dir / "state.json").exists()
        state = load_state(state_dir)
        # Persist fresh install_salt immediately so consecutive scans share stable session hashes.
        if not state_existed:
            save_state_atomic(state_dir, state)

        discovery = discover_surfaces(args.brain_dir, os.environ, home)
        sessions, scanned_workspaces, skipped_self_audit, skipped_unsanitizable, unreadable_sessions = (
            _collect_surface_sessions(discovery, state, args, now_utc)
        )
        collapsed = collapse_root_sessions(sessions)
        root_entries = [
            (session_key, bundle, *_merge_child_signals(bundle, collapsed, repo_root))
            for session_key, bundle in collapsed.items()
            if bundle["is_root_session"]
        ]
        flagged_sessions, single_session_candidates, had_qualifying_sessions = _select_flagged_sessions(
            root_entries, int(args.max_flagged_sessions)
        )
        flagged_keys = {item["session_key"] for item in flagged_sessions}
        pending_outbox = _find_pending_outbox_count(state_dir)

        if (
            not had_qualifying_sessions
            and not discovery["sandbox_suspected"]
            and not discovery["unreadable_surfaces"]
            and unreadable_sessions == 0
            and skipped_unsanitizable == 0
            and pending_outbox == 0
        ):
            _unlink_if_regular(state_dir / "last-scan-cursors.json")
            _unlink_if_regular(state_dir / "last-scan-blocklist.json")
            sys.stdout.write(
                f"Clean sweep — {len(root_entries)} root sessions checked (Desktop/CLI/IDE), no config changes needed.\n"
            )
            return 0

        ephemeral_cursors = _persist_ephemeral_scan_artifacts(
            state_dir,
            root_entries,
            collapsed,
            flagged_keys,
            scanned_workspaces,
            home,
            repo_root,
            pending_outbox,
            had_qualifying_sessions,
        )
        output = {
            "schema_version": STATE_SCHEMA_VERSION,
            "root_sessions_checked": len(root_entries),
            "skipped_self_audit": skipped_self_audit,
            "skipped_unsanitizable": skipped_unsanitizable,
            "unreadable_sessions": unreadable_sessions,
            "missing_surfaces": discovery["missing_surfaces"],
            "unreadable_surfaces": discovery["unreadable_surfaces"],
            "sandbox_suspected": discovery["sandbox_suspected"],
            "sandbox_reasons": discovery["sandbox_reasons"],
            "pending_outbox_count": pending_outbox,
            "flagged_count": len(flagged_sessions),
            "single_session_candidates": single_session_candidates,
            "flagged_sessions": flagged_sessions,
            "session_cursors": ephemeral_cursors,
        }
        sys.stdout.write(json.dumps(output, indent=2) + "\n")
        return 0
    finally:
        os.close(lock_fd)
