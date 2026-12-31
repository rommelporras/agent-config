"""Stage 3 privilege-separated publisher (local 0600 digest default or gated GitHub Issues)."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any

from .constants import DEFAULT_STATE_REL, LOCK_EXIT_CODE, SKILL_NAME, LockBusyError, resolve_repo_root
from .github_dedup import compute_fingerprint, render_issue_body
from .github_publish import _execute_github_publish, _preflight_github_target
from .outbox import _queue_and_collect_outbox_items
from .proposal_schema import validate_proposals_schema
from .sanitizer import (
    _load_ephemeral_blocklist_terms,
    _load_privacy_blocklist_entries,
    _load_tracked_files,
    build_auto_blocklist,
    load_runtime_terms,
    sanitize_proposal,
)
from .state import (
    _assert_not_symlink,
    _find_pending_outbox_count,
    _format_iso_utc,
    _inspect_outbox,
    _load_json_nofollow,
    _merge_cursor_preserving_quarantine,
    _outbox_filename,
    _quarantine_sessions,
    _unlink_if_regular,
    _write_text_atomic_0600,
    acquire_sweep_lock,
    load_state,
    open_state_dir,
    save_json_atomic,
    save_state_atomic,
)


def _persist_local_digest(
    state_dir: Path,
    sweep_id: str,
    now_utc: datetime.datetime,
    items: list[tuple[str, dict[str, Any], str]],
) -> Path:
    """Write 0600 local digest markdown and `held_local` outbox JSON records (validating symlinks first)."""
    reports_dir = state_dir / "reports"
    outbox_dir = state_dir / "outbox"
    open_state_dir(reports_dir)
    open_state_dir(outbox_dir)
    report_path = reports_dir / f"{now_utc.date().isoformat()}-{sweep_id}.md"
    _assert_not_symlink(report_path)
    for fingerprint, _, _ in items:
        _assert_not_symlink(outbox_dir / _outbox_filename(fingerprint, "local"))

    sections = [f"# {SKILL_NAME} Local Digest ({now_utc.date().isoformat()})", ""]
    for fingerprint, proposal, body in items:
        save_json_atomic(
            outbox_dir / _outbox_filename(fingerprint, "local"),
            {
                "fingerprint": fingerprint,
                "sweep_id": sweep_id,
                "proposal": proposal,
                "body": body,
                "status": "held_local",
                "updated_at_iso": _format_iso_utc(now_utc),
            },
        )
        sections.append(f"## `{proposal['topic_slug']}` (`{fingerprint}`)")
        sections.append(body)
    _write_text_atomic_0600(report_path, "\n".join(sections).rstrip() + "\n")
    return report_path


def _load_pending_cursors(pending_cursors_path: Path) -> tuple[bool, dict[str, dict[str, Any]]]:
    """Load ephemeral last-scan cursors; fail closed on symlink, corrupt JSON, or invalid types."""
    try:
        cursors_exist, loaded_data = _load_json_nofollow(pending_cursors_path)
    except (OSError, ValueError, json.JSONDecodeError):
        return False, {}
    if not cursors_exist:
        return True, {}
    if not isinstance(loaded_data, dict) or not all(
        isinstance(key, str) and isinstance(value, dict) for key, value in loaded_data.items()
    ):
        return False, {}
    return True, loaded_data


def _resolve_publish_paths(args: argparse.Namespace) -> tuple[Path, Path, Path, datetime.datetime]:
    """Resolve home, repository root, state directory, and current UTC timestamp for publish."""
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


def _load_proposals_payload(proposals_path: Path) -> dict[str, Any] | None:
    """Load staged proposals JSON object without following symlinks, emitting failure reason on error."""
    try:
        proposals_exist, raw_payload = _load_json_nofollow(proposals_path)
    except (OSError, ValueError, json.JSONDecodeError):
        sys.stdout.write("held back: schema_validation (invalid_json)\n")
        return None
    if not proposals_exist:
        sys.stdout.write("held back: schema_validation (invalid_json)\n")
        return None
    if not isinstance(raw_payload, dict):
        sys.stdout.write("held back: schema_validation (not_object)\n")
        return None
    return raw_payload


def _screen_proposals(
    proposals: list[dict[str, Any]],
    blocklist: set[str],
    tracked_files: set[str],
    runtime_terms: set[str],
) -> tuple[list[tuple[str, dict[str, Any], str]], list[str], set[str]]:
    """Run privacy sanitization across validated proposals and partition accepted vs rejected."""
    accepted: list[tuple[str, dict[str, Any], str]] = []
    rejected_categories: list[str] = []
    rejected_fingerprints: set[str] = set()
    for proposal in proposals:
        is_clean, category = sanitize_proposal(proposal, blocklist, tracked_files, runtime_terms)
        fingerprint = compute_fingerprint(
            proposal["target_path"], proposal["target_anchor"], proposal["topic_slug"]
        )
        if not is_clean:
            rejected_categories.append(category or "sanitizer_error")
            rejected_fingerprints.add(fingerprint)
            continue
        accepted.append((fingerprint, proposal, render_issue_body(proposal, fingerprint)))
    return accepted, rejected_categories, rejected_fingerprints


def _advance_cursors_if_clean(
    state: dict[str, Any],
    state_dir: Path,
    pending_cursors: dict[str, dict[str, Any]],
    pending_cursors_path: Path,
) -> None:
    """Merge pending cursors preserving quarantine state and clear ephemeral scan artifacts."""
    for session_key, cursor in pending_cursors.items():
        if isinstance(cursor, dict):
            state["sessions"][session_key] = _merge_cursor_preserving_quarantine(
                state["sessions"].get(session_key), cursor
            )
    _unlink_if_regular(pending_cursors_path)
    _unlink_if_regular(state_dir / "last-scan-blocklist.json")


def _publish_local_mode(
    state_dir: Path,
    sweep_id: str,
    now_utc: datetime.datetime,
    accepted: list[tuple[str, dict[str, Any], str]],
    rejected_categories: list[str],
    pending_cursors: dict[str, dict[str, Any]],
    pending_cursors_path: Path,
    state: dict[str, Any],
) -> int:
    """Persist local 0600 digest and advance cursors only on clean sweeps with empty outbox."""
    try:
        pending_count, outbox_errors = _inspect_outbox(state_dir)
    except (OSError, ValueError):
        sys.stdout.write("held back: outbox_state_error\n")
        save_state_atomic(state_dir, state)
        return 1
    if outbox_errors > 0:
        sys.stdout.write("held back: outbox_state_error\n")
        save_state_atomic(state_dir, state)
        return 1
    if accepted:
        _persist_local_digest(state_dir, sweep_id, now_utc, accepted)
    if not rejected_categories and pending_count == 0:
        _advance_cursors_if_clean(state, state_dir, pending_cursors, pending_cursors_path)
    save_state_atomic(state_dir, state)
    return 0


def _prepare_and_validate_run(
    args: argparse.Namespace,
    state: dict[str, Any],
    state_dir: Path,
    home: Path,
    repo_root: Path,
    now_utc: datetime.datetime,
) -> tuple[str, list[str], set[str], list[dict[str, Any]], set[str], set[str], bool] | None:
    """Load, schema-validate, and prepare blocklist/runtime terms; return None on early failure."""
    raw_payload = _load_proposals_payload(Path(args.proposals_file))
    if raw_payload is None:
        return None
    raw_contributing = raw_payload.get("contributing_sessions")
    contributing_sessions: list[str] = (
        list(dict.fromkeys(key for key in raw_contributing if isinstance(key, str) and ":" in key))
        if isinstance(raw_contributing, list)
        else []
    )
    sweep_id = str(raw_payload.get("sweep_id", now_utc.strftime("%Y%m%d-%H%M%S-00000000")))
    tracked_files: set[str] = (
        set(args.tracked_files)
        if getattr(args, "tracked_files", None) is not None
        else _load_tracked_files(repo_root)
    )
    try:
        proposals = validate_proposals_schema(raw_payload, tracked_files)
    except Exception as exc:
        if contributing_sessions:
            _quarantine_sessions(state, contributing_sessions, now_utc)
        save_state_atomic(state_dir, state)
        sys.stdout.write(f"held back: schema_validation ({type(exc).__name__})\n")
        return None

    blocklist = build_auto_blocklist(set(), home, repo_root)
    try:
        blocklist.update(_load_ephemeral_blocklist_terms(state_dir))
    except (OSError, ValueError, json.JSONDecodeError):
        sys.stdout.write("held back: ephemeral_blocklist_error\n")
        return None
    runtime_terms = load_runtime_terms(os.environ, repo_root)
    has_nonempty_blocklist = bool(_load_privacy_blocklist_entries(repo_root))
    return sweep_id, contributing_sessions, tracked_files, proposals, blocklist, runtime_terms, has_nonempty_blocklist


def run_publish(args: argparse.Namespace) -> int:
    """Validate, sanitize, and atomically publish proposals (local 0600 default or gated GitHub Issues)."""
    home, repo_root, state_dir, now_utc = _resolve_publish_paths(args)
    open_state_dir(state_dir)
    try:
        lock_fd = acquire_sweep_lock(state_dir)
    except LockBusyError:
        sys.stderr.write(f"Another {SKILL_NAME} sweep holds the state lock.\n")
        return LOCK_EXIT_CODE

    try:
        state = load_state(state_dir)
        prepared = _prepare_and_validate_run(args, state, state_dir, home, repo_root, now_utc)
        if prepared is None:
            return 1
        sweep_id, contributing_sessions, tracked_files, proposals, blocklist, runtime_terms, has_nonempty_blocklist = (
            prepared
        )
        accepted, rejected_categories, rejected_fingerprints = _screen_proposals(
            proposals, blocklist, tracked_files, runtime_terms
        )
        quarantined_this_run: set[str] = set()
        if rejected_categories:
            to_quarantine = [key for key in contributing_sessions if key not in quarantined_this_run]
            if to_quarantine:
                _quarantine_sessions(state, to_quarantine, now_utc)
                quarantined_this_run.update(to_quarantine)
            for category in rejected_categories:
                sys.stdout.write(f"held back: {category}\n")

        pending_cursors_path = state_dir / "last-scan-cursors.json"
        cursors_valid, pending_cursors = _load_pending_cursors(pending_cursors_path)
        if not cursors_valid:
            if rejected_categories:
                save_state_atomic(state_dir, state)
            sys.stdout.write("held back: ephemeral_cursors_error\n")
            return 1

        if args.publish_mode == "local":
            return _publish_local_mode(
                state_dir, sweep_id, now_utc, accepted, rejected_categories, pending_cursors, pending_cursors_path, state
            )

        def _persist_quarantine_if_needed() -> None:
            if rejected_categories:
                save_state_atomic(state_dir, state)

        early_exit, gh_bin, issue_repo, owner_login, owner_issues = _preflight_github_target(
            args,
            state_dir,
            sweep_id,
            now_utc,
            accepted,
            has_nonempty_blocklist,
            state,
            _persist_quarantine_if_needed,
            _persist_local_digest,
        )
        if early_exit is not None:
            return early_exit

        label = getattr(args, "label", "enhancement") or "enhancement"
        pending_items, had_outbox_error = _queue_and_collect_outbox_items(
            state_dir / "outbox",
            issue_repo,
            sweep_id,
            now_utc,
            contributing_sessions,
            accepted,
            pending_cursors,
            state,
            blocklist,
            tracked_files,
            runtime_terms,
            rejected_categories,
            rejected_fingerprints,
            quarantined_this_run,
        )
        had_failure, had_deferred = _execute_github_publish(
            args, gh_bin, issue_repo, label, owner_login, owner_issues, pending_items, pending_cursors, state, now_utc
        )

        if (
            not had_failure
            and not had_outbox_error
            and not had_deferred
            and not rejected_categories
            and _find_pending_outbox_count(state_dir) == 0
        ):
            _advance_cursors_if_clean(state, state_dir, pending_cursors, pending_cursors_path)
        save_state_atomic(state_dir, state)
        return 1 if (had_failure or had_outbox_error) else 0
    finally:
        os.close(lock_fd)
