"""Repo-scoped outbox persistence, retry validation, and re-sanitized retry collection."""

from __future__ import annotations

import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any

from .proposal_schema import ALLOWED_SURFACES
from .sanitizer import sanitize_proposal
from .state import (
    _format_iso_utc,
    _load_json_nofollow,
    _outbox_filename,
    _quarantine_sessions,
    open_state_dir,
    save_json_atomic,
)

REQUIRED_RETRY_FIELDS = (
    "target_path",
    "target_anchor",
    "topic_slug",
    "signal_class",
    "enforcement_level",
    "pattern_summary",
    "root_cause",
    "proposed_change",
    "verification_cmd",
)


def _collect_started_isos(
    session_keys: list[str],
    pending_cursors: dict[str, dict[str, Any]],
    state: dict[str, Any],
    extra: Any = None,
) -> list[str]:
    """Collect deduplicated session start timestamps for post-fix regression checks."""
    started_isos: list[str] = []
    seen_isos: set[str] = set()
    for session_key in session_keys:
        for source in (pending_cursors, state.get("sessions", {})):
            cursor = source.get(session_key) if isinstance(source, dict) else None
            raw_iso = cursor.get("started_at_iso") if isinstance(cursor, dict) else None
            if isinstance(raw_iso, str) and raw_iso and raw_iso not in seen_isos:
                seen_isos.add(raw_iso)
                started_isos.append(raw_iso)
    if isinstance(extra, list):
        for raw_iso in extra:
            if isinstance(raw_iso, str) and raw_iso and raw_iso not in seen_isos:
                seen_isos.add(raw_iso)
                started_isos.append(raw_iso)
    return started_isos


def _is_valid_retry_proposal(proposal: Any) -> bool:
    """Validate minimal structural invariants for retried pending_publish outbox records."""
    if not isinstance(proposal, dict) or proposal.get("blind_verifier") != "PASS":
        return False
    if not all(isinstance((field_value := proposal.get(key)), str) and field_value.strip() for key in REQUIRED_RETRY_FIELDS):
        return False
    distinct_roots = proposal.get("distinct_root_sessions")
    if isinstance(distinct_roots, bool) or not isinstance(distinct_roots, int) or distinct_roots < 1:
        return False
    surfaces = proposal.get("surfaces_seen")
    return (
        isinstance(surfaces, list)
        and bool(surfaces)
        and all(isinstance(item, str) for item in surfaces)
        and set(surfaces).issubset(ALLOWED_SURFACES)
    )


def _report_outbox_error(path: Path, reported_error_paths: set[Path]) -> None:
    """Emit `held back: outbox_state_error` at most once per failing outbox path."""
    if path not in reported_error_paths:
        sys.stdout.write("held back: outbox_state_error\n")
        reported_error_paths.add(path)


def _load_outbox_record_dict(outbox_path: Path, reported_error_paths: set[Path]) -> tuple[bool, bool, dict[str, Any]]:
    """Load an outbox JSON record without following symlinks; returns (had_error, exists, record)."""
    try:
        exists, loaded = _load_json_nofollow(outbox_path)
    except (OSError, ValueError, json.JSONDecodeError):
        _report_outbox_error(outbox_path, reported_error_paths)
        return True, False, {}
    if exists and not isinstance(loaded, dict):
        _report_outbox_error(outbox_path, reported_error_paths)
        return True, False, {}
    return False, exists, loaded if isinstance(loaded, dict) else {}


def _enqueue_accepted_proposals(
    outbox_dir: Path,
    issue_repo: str,
    sweep_id: str,
    now_utc: datetime.datetime,
    contributing_sessions: list[str],
    accepted: list[tuple[str, dict[str, Any], str]],
    pending_cursors: dict[str, dict[str, Any]],
    state: dict[str, Any],
    seen_fingerprints: set[str],
    reported_error_paths: set[Path],
) -> tuple[list[tuple[Path, dict[str, Any]]], bool]:
    """Persist accepted proposals to the repo-scoped outbox before calling `gh`."""
    issue_repo_lower = issue_repo.lower()
    repo_scope = f"repo:{issue_repo_lower}"
    pending_items: list[tuple[Path, dict[str, Any]]] = []
    had_outbox_error = False

    for fingerprint, proposal, body in accepted:
        if fingerprint in seen_fingerprints:
            continue
        seen_fingerprints.add(fingerprint)
        outbox_path = outbox_dir / _outbox_filename(fingerprint, repo_scope)
        prior_started_isos: Any = None
        load_error, exists, previous_record = _load_outbox_record_dict(outbox_path, reported_error_paths)
        if load_error:
            had_outbox_error = True
            continue
        if exists:
            previous_repo = str(previous_record.get("issue_repo") or "").lower()
            # Skip only retries of the same sweep_id; new sweeps must still evaluate recurrence.
            if (
                previous_record.get("status") == "published"
                and previous_record.get("sweep_id") == sweep_id
                and previous_repo == issue_repo_lower
            ):
                continue
            if previous_record.get("status") == "pending_publish" and previous_repo == issue_repo_lower:
                prior_started_isos = previous_record.get("started_isos")
        record = {
            "fingerprint": fingerprint,
            "sweep_id": sweep_id,
            "issue_repo": issue_repo,
            "contributing_sessions": contributing_sessions,
            "started_isos": _collect_started_isos(
                contributing_sessions, pending_cursors, state, extra=prior_started_isos
            ),
            "proposal": proposal,
            "body": body,
            "status": "pending_publish",
            "updated_at_iso": _format_iso_utc(now_utc),
        }
        save_json_atomic(outbox_path, record)
        pending_items.append((outbox_path, record))
    return pending_items, had_outbox_error


def _reject_retry_outbox_record(
    outbox_path: Path,
    previous_record: dict[str, Any],
    category: str,
    now_utc: datetime.datetime,
    state: dict[str, Any],
    rejected_categories: list[str],
    rejected_fingerprints: set[str],
    quarantined_this_run: set[str],
) -> None:
    """Quarantine contributing sessions and mark an unsafe retried outbox item as rejected_retry."""
    previous_fingerprint = str(previous_record.get("fingerprint"))
    rejected_categories.append(category)
    previous_sessions = previous_record.get("contributing_sessions")
    if isinstance(previous_sessions, list):
        valid_keys = [
            key
            for key in previous_sessions
            if isinstance(key, str) and ":" in key and key not in quarantined_this_run
        ]
        if valid_keys:
            _quarantine_sessions(state, valid_keys, now_utc)
            quarantined_this_run.update(valid_keys)
    previous_record["status"] = "rejected_retry"
    previous_record["updated_at_iso"] = _format_iso_utc(now_utc)
    save_json_atomic(outbox_path, previous_record)
    if previous_fingerprint not in rejected_fingerprints:
        sys.stdout.write(f"held back: {category}\n")


def _collect_retry_outbox_items(
    outbox_dir: Path,
    issue_repo_lower: str,
    now_utc: datetime.datetime,
    state: dict[str, Any],
    blocklist: set[str],
    tracked_files: set[str],
    runtime_terms: set[str],
    seen_fingerprints: set[str],
    reported_error_paths: set[Path],
    rejected_categories: list[str],
    rejected_fingerprints: set[str],
    quarantined_this_run: set[str],
) -> tuple[list[tuple[Path, dict[str, Any]]], bool]:
    """Scan existing outbox JSON records and return re-sanitized pending_publish retries for this repo."""
    try:
        with os.scandir(outbox_dir) as scanner:
            retry_paths = sorted(
                (Path(entry.path) for entry in scanner if entry.name.endswith(".json")),
                key=lambda item: item.name,
            )
    except OSError:
        sys.stdout.write("held back: outbox_state_error\n")
        return [], True

    retry_items: list[tuple[Path, dict[str, Any]]] = []
    had_outbox_error = False
    for outbox_path in retry_paths:
        load_error, exists, previous_record = _load_outbox_record_dict(outbox_path, reported_error_paths)
        if load_error:
            had_outbox_error = True
            continue
        previous_fingerprint = previous_record.get("fingerprint")
        if not (
            exists
            and previous_record.get("status") == "pending_publish"
            and isinstance(previous_fingerprint, str)
            and str(previous_record.get("issue_repo") or "").lower() == issue_repo_lower
            and previous_fingerprint not in seen_fingerprints
        ):
            continue
        retry_proposal = previous_record.get("proposal")
        if _is_valid_retry_proposal(retry_proposal):
            assert isinstance(retry_proposal, dict)
            is_clean, retry_category = sanitize_proposal(retry_proposal, blocklist, tracked_files, runtime_terms)
        else:
            is_clean, retry_category = False, "schema_validation"
        if not is_clean:
            _reject_retry_outbox_record(
                outbox_path,
                previous_record,
                retry_category or "sanitizer_error",
                now_utc,
                state,
                rejected_categories,
                rejected_fingerprints,
                quarantined_this_run,
            )
            continue
        retry_items.append((outbox_path, previous_record))
        seen_fingerprints.add(previous_fingerprint)
    return retry_items, had_outbox_error


def _queue_and_collect_outbox_items(
    outbox_dir: Path,
    issue_repo: str,
    sweep_id: str,
    now_utc: datetime.datetime,
    contributing_sessions: list[str],
    accepted: list[tuple[str, dict[str, Any], str]],
    pending_cursors: dict[str, dict[str, Any]],
    state: dict[str, Any],
    blocklist: set[str],
    tracked_files: set[str],
    runtime_terms: set[str],
    rejected_categories: list[str],
    rejected_fingerprints: set[str],
    quarantined_this_run: set[str],
) -> tuple[list[tuple[Path, dict[str, Any]]], bool]:
    """Persist new items to outbox before calling gh, then collect re-sanitized repo-scoped retries."""
    open_state_dir(outbox_dir)
    seen_fingerprints: set[str] = set()
    reported_error_paths: set[Path] = set()
    pending_items, enqueue_error = _enqueue_accepted_proposals(
        outbox_dir,
        issue_repo,
        sweep_id,
        now_utc,
        contributing_sessions,
        accepted,
        pending_cursors,
        state,
        seen_fingerprints,
        reported_error_paths,
    )
    retry_items, retry_error = _collect_retry_outbox_items(
        outbox_dir,
        issue_repo.lower(),
        now_utc,
        state,
        blocklist,
        tracked_files,
        runtime_terms,
        seen_fingerprints,
        reported_error_paths,
        rejected_categories,
        rejected_fingerprints,
        quarantined_this_run,
    )
    return pending_items + retry_items, (enqueue_error or retry_error)
