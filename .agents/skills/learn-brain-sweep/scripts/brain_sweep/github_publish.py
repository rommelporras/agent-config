"""GitHub Issue preflight, repo-scoped outbox queueing, and deduplicated publishing."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from collections.abc import Callable

from .github_dedup import (
    GH_TIMEOUT_S,
    _extract_body_fingerprint,
    _parse_created_issue_number,
    decide_issue_action,
    fetch_owner_issues,
    match_existing_issue,
    render_issue_body,
)
from .sanitizer import ALLOWED_SURFACES, ISSUE_REPO_RE, sanitize_proposal
from .state import (
    _fingerprint_state_key,
    _format_iso_utc,
    _load_json_nofollow,
    _outbox_filename,
    _quarantine_sessions,
    open_state_dir,
    save_json_atomic,
    save_state_atomic,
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


def _preflight_github_target(
    args: argparse.Namespace,
    state_dir: Path,
    sweep_id: str,
    now_utc: datetime.datetime,
    accepted: list[tuple[str, dict[str, Any], str]],
    has_nonempty_blocklist: bool,
    state: dict[str, Any],
    persist_quarantine: Callable[[], None],
    persist_local_digest: Callable[[Path, str, datetime.datetime, list[tuple[str, dict[str, Any], str]]], Path],
) -> tuple[int | None, str, str, str, list[dict[str, Any]]]:
    """Validate repo visibility, label existence, and fetch owner-authored issues before mutating."""
    issue_repo = getattr(args, "issue_repo", None)
    if not isinstance(issue_repo, str) or not ISSUE_REPO_RE.match(issue_repo):
        persist_quarantine()
        sys.stderr.write("Missing valid --issue-repo <owner>/<repo> for github-issue mode.\n")
        return 1, "", "", "", []
    label = getattr(args, "label", "enhancement") or "enhancement"
    if not isinstance(label, str) or label.startswith("-"):
        persist_quarantine()
        sys.stderr.write("Invalid --label value (must not start with '-').\n")
        return 1, "", "", "", []
    gh_bin = shutil.which("gh")
    if not gh_bin:
        persist_quarantine()
        sys.stderr.write("gh CLI not found on PATH.\n")
        return 1, "", "", "", []

    try:
        repo_result = subprocess.run(
            [gh_bin, "repo", "view", issue_repo, "--json", "isPrivate,owner"],
            capture_output=True,
            text=True,
            shell=False,
            timeout=GH_TIMEOUT_S,
            check=False,
        )
        if repo_result.returncode != 0:
            persist_quarantine()
            sys.stderr.write(f"Failed to inspect repository visibility (exit {repo_result.returncode}).\n")
            return 1, "", "", "", []
        try:
            repo_info = json.loads(repo_result.stdout)
        except json.JSONDecodeError:
            persist_quarantine()
            sys.stderr.write("Invalid JSON returned from gh repo view.\n")
            return 1, "", "", "", []
        is_private = isinstance(repo_info, dict) and repo_info.get("isPrivate") is True
        if not is_private:
            approved_public = bool(getattr(args, "allow_public_repo", False)) and (
                has_nonempty_blocklist or bool(getattr(args, "confirm_empty_blocklist", False))
            )
            if not approved_public:
                if accepted:
                    persist_local_digest(state_dir, sweep_id, now_utc, accepted)
                sys.stdout.write("held back: public_repo_requires_opt_in\n")
                save_state_atomic(state_dir, state)
                return 0, "", "", "", []

        label_result = subprocess.run(
            [gh_bin, "label", "list", "--repo", issue_repo, "--limit", "1000", "--json", "name"],
            capture_output=True,
            text=True,
            shell=False,
            timeout=GH_TIMEOUT_S,
            check=False,
        )
        if label_result.returncode != 0:
            persist_quarantine()
            sys.stderr.write(f"Failed to list labels (exit {label_result.returncode}).\n")
            return 1, "", "", "", []
        try:
            label_rows = json.loads(label_result.stdout)
        except json.JSONDecodeError:
            persist_quarantine()
            sys.stderr.write("Invalid JSON returned from gh label list.\n")
            return 1, "", "", "", []
        if not isinstance(label_rows, list):
            persist_quarantine()
            sys.stderr.write("Invalid JSON array returned from gh label list.\n")
            return 1, "", "", "", []
        existing_labels = {entry.get("name") for entry in label_rows if isinstance(entry, dict)}
        if label not in existing_labels:
            persist_quarantine()
            sys.stderr.write(f"Required label {label!r} not found in {issue_repo}; refusing to create labels.\n")
            return 1, "", "", "", []

        owner_login, owner_issues = fetch_owner_issues(gh_bin, issue_repo)
    except Exception:
        persist_quarantine()
        raise

    return None, gh_bin, issue_repo, owner_login, owner_issues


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


def _queue_and_collect_outbox_items(  # noqa: C901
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
    pending_items: list[tuple[Path, dict[str, Any]]] = []
    seen_fingerprints: set[str] = set()
    had_outbox_error = False
    reported_error_paths: set[Path] = set()
    issue_repo_lower = issue_repo.lower()
    repo_scope = f"repo:{issue_repo_lower}"

    def _report_outbox_error(path: Path) -> None:
        nonlocal had_outbox_error
        if path not in reported_error_paths:
            sys.stdout.write("held back: outbox_state_error\n")
            reported_error_paths.add(path)
        had_outbox_error = True

    for fingerprint, proposal, body in accepted:
        if fingerprint in seen_fingerprints:
            continue
        seen_fingerprints.add(fingerprint)
        outbox_path = outbox_dir / _outbox_filename(fingerprint, repo_scope)
        prior_started_isos: Any = None
        try:
            exists, previous_record = _load_json_nofollow(outbox_path)
        except (OSError, ValueError, json.JSONDecodeError):
            _report_outbox_error(outbox_path)
            continue
        if exists and not isinstance(previous_record, dict):
            _report_outbox_error(outbox_path)
            continue
        if exists:
            # Skip only retries of the same sweep_id; new sweeps must still evaluate recurrence.
            if (
                previous_record.get("status") == "published"
                and previous_record.get("sweep_id") == sweep_id
                and str(previous_record.get("issue_repo") or "").lower() == issue_repo_lower
            ):
                continue
            if (
                previous_record.get("status") == "pending_publish"
                and str(previous_record.get("issue_repo") or "").lower() == issue_repo_lower
            ):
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

    try:
        with os.scandir(outbox_dir) as scanner:
            retry_paths = sorted(
                (Path(entry.path) for entry in scanner if entry.name.endswith(".json")),
                key=lambda item: item.name,
            )
    except OSError:
        sys.stdout.write("held back: outbox_state_error\n")
        return pending_items, True

    for outbox_path in retry_paths:
        try:
            exists, previous_record = _load_json_nofollow(outbox_path)
        except (OSError, ValueError, json.JSONDecodeError):
            _report_outbox_error(outbox_path)
            continue
        if exists and not isinstance(previous_record, dict):
            _report_outbox_error(outbox_path)
            continue
        if not (
            exists
            and previous_record.get("status") == "pending_publish"
            and isinstance(previous_record.get("fingerprint"), str)
            and str(previous_record.get("issue_repo") or "").lower() == issue_repo_lower
            and previous_record.get("fingerprint") not in seen_fingerprints
        ):
            continue
        retry_proposal = previous_record.get("proposal")
        if _is_valid_retry_proposal(retry_proposal):
            is_clean, retry_category = sanitize_proposal(retry_proposal, blocklist, tracked_files, runtime_terms)
        else:
            is_clean, retry_category = False, "schema_validation"
        if not is_clean:
            category = retry_category or "sanitizer_error"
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
            continue
        pending_items.append((outbox_path, previous_record))
        seen_fingerprints.add(str(previous_record.get("fingerprint")))

    return pending_items, had_outbox_error


def _execute_github_publish(
    args: argparse.Namespace,
    gh_bin: str,
    issue_repo: str,
    label: str,
    owner_login: str,
    owner_issues: list[dict[str, Any]],
    pending_items: list[tuple[Path, dict[str, Any]]],
    pending_cursors: dict[str, dict[str, Any]],
    state: dict[str, Any],
    now_utc: datetime.datetime,
) -> tuple[bool, bool]:
    """Execute deduplicated GitHub Issue create/comment actions for queued outbox items."""
    open_audit_count = sum(
        1
        for issue in owner_issues
        if str(issue.get("state", "")).lower() == "open"
        and _extract_body_fingerprint(str(issue.get("body") or "")) is not None
    )
    created_this_sweep = 0
    had_failure = False
    had_deferred = False

    for outbox_path, record in pending_items:
        fingerprint = str(record["fingerprint"])
        repo_fingerprint_key = _fingerprint_state_key(fingerprint, issue_repo)
        proposal = record["proposal"]
        existing_issue = match_existing_issue(proposal, fingerprint, owner_issues)
        existing_meta = existing_issue
        previous_fp_state = state["fingerprints"].get(repo_fingerprint_key)
        if previous_fp_state is None:
            previous_fp_state = state["fingerprints"].get(fingerprint, {})
        if existing_issue is not None and isinstance(previous_fp_state, dict) and previous_fp_state:
            existing_meta = {**previous_fp_state, **existing_issue}

        record_sessions = record.get("contributing_sessions")
        allowed_keys = (
            [key for key in record_sessions if isinstance(key, str) and ":" in key]
            if isinstance(record_sessions, list)
            else []
        )
        started_isos = _collect_started_isos(
            allowed_keys, pending_cursors, state, extra=record.get("started_isos")
        )
        action = decide_issue_action(
            proposal,
            fingerprint,
            existing_meta,
            open_audit_count,
            {
                "max_issues_per_sweep": getattr(args, "max_issues_per_sweep", 3),
                "max_open_issues": getattr(args, "max_open_issues", 10),
                "created_this_sweep": created_this_sweep,
                "now_utc": now_utc,
                "qualifying_session_started_isos": started_isos,
            },
        )
        if action in ("skip_open_cap", "skip_sweep_cap"):
            # Keep cap-deferred items pending_publish so later sweeps pick them up.
            record["status"] = "pending_publish"
            record["action"] = action
            record["started_isos"] = started_isos
            record["updated_at_iso"] = _format_iso_utc(now_utc)
            save_json_atomic(outbox_path, record)
            had_deferred = True
            continue
        if action == "suppress":
            record["status"] = "published"
            record["action"] = action
            record["updated_at_iso"] = _format_iso_utc(now_utc)
            save_json_atomic(outbox_path, record)
            continue

        previous_issue_number = int(existing_issue["number"]) if existing_issue and "number" in existing_issue else None
        body = render_issue_body(
            proposal, fingerprint, prev_issue_number=previous_issue_number if action == "create" else None
        )
        title = f"[learn-brain-sweep] {proposal['topic_slug']}"
        if action == "create":
            gh_result = subprocess.run(
                [gh_bin, "issue", "create", "--repo", issue_repo, "--title", title, "--label", label, "--body-file", "-"],
                input=body,
                capture_output=True,
                text=True,
                shell=False,
                timeout=GH_TIMEOUT_S,
                check=False,
            )
        else:
            if previous_issue_number is None:
                had_failure = True
                break
            gh_result = subprocess.run(
                [gh_bin, "issue", "comment", str(previous_issue_number), "--repo", issue_repo, "--body-file", "-"],
                input=body,
                capture_output=True,
                text=True,
                shell=False,
                timeout=GH_TIMEOUT_S,
                check=False,
            )
        if gh_result.returncode != 0:
            had_failure = True
            break

        record["status"] = "published"
        record["action"] = action
        record["updated_at_iso"] = _format_iso_utc(now_utc)
        save_json_atomic(outbox_path, record)

        previous_comments = max(
            int((existing_issue or {}).get("comments", 0) or 0),
            int((previous_fp_state or {}).get("comment_count", 0) or 0) if isinstance(previous_fp_state, dict) else 0,
        )
        if action == "create":
            issue_number = _parse_created_issue_number(gh_result.stdout)
            created_this_sweep += 1
            open_audit_count += 1
            new_comments = 0
            if issue_number is not None:
                owner_issues.append(
                    {
                        "number": issue_number,
                        "state": "open",
                        "comments": 0,
                        "user": {"login": owner_login},
                        "body": body,
                        "last_session_count": int(proposal.get("distinct_root_sessions", 0)),
                        "last_comment_at_iso": _format_iso_utc(now_utc),
                    }
                )
        else:
            issue_number = previous_issue_number
            new_comments = previous_comments + 1
            if existing_issue is not None:
                existing_issue["comments"] = new_comments
                existing_issue["last_comment_at_iso"] = _format_iso_utc(now_utc)
                existing_issue["last_session_count"] = int(proposal.get("distinct_root_sessions", 0))
        state["fingerprints"][repo_fingerprint_key] = {
            "issue_number": issue_number,
            "state": "open",
            "state_reason": None,
            "closed_at_iso": None,
            "comment_count": new_comments,
            "last_comment_at_iso": _format_iso_utc(now_utc),
            "last_session_count": int(proposal.get("distinct_root_sessions", 0)),
        }

    return had_failure, had_deferred
