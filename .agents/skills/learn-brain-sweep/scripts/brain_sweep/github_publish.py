"""GitHub Issue preflight and deduplicated publishing (re-exporting outbox helpers)."""

from __future__ import annotations

import argparse
import datetime
import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .github_dedup import (
    GH_TIMEOUT_S,
    _extract_body_fingerprint,
    _parse_created_issue_number,
    decide_issue_action,
    fetch_owner_issues,
    match_existing_issue,
    render_issue_body,
)
from .outbox import (
    REQUIRED_RETRY_FIELDS as REQUIRED_RETRY_FIELDS,
)
from .outbox import (
    _collect_started_isos as _collect_started_isos,
)
from .outbox import (
    _is_valid_retry_proposal as _is_valid_retry_proposal,
)
from .outbox import (
    _queue_and_collect_outbox_items as _queue_and_collect_outbox_items,
)
from .proposal_schema import ISSUE_REPO_RE
from .state import _fingerprint_state_key, _format_iso_utc, save_json_atomic, save_state_atomic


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


def _record_published_issue_state(
    action: str,
    gh_stdout: str,
    previous_issue_number: int | None,
    existing_issue: dict[str, Any] | None,
    previous_fp_state: Any,
    owner_login: str,
    owner_issues: list[dict[str, Any]],
    proposal: dict[str, Any],
    body: str,
    repo_fingerprint_key: str,
    state: dict[str, Any],
    now_utc: datetime.datetime,
) -> bool:
    """Update in-memory owner_issues and persisted fingerprint state after successful create/comment."""
    now_iso = _format_iso_utc(now_utc)
    last_session_count = int(proposal.get("distinct_root_sessions", 0))
    previous_comments = max(
        int((existing_issue or {}).get("comments", 0) or 0),
        int(previous_fp_state.get("comment_count", 0) or 0) if isinstance(previous_fp_state, dict) else 0,
    )
    if action == "create":
        issue_number = _parse_created_issue_number(gh_stdout)
        new_comments = 0
        if issue_number is not None:
            owner_issues.append(
                {
                    "number": issue_number,
                    "state": "open",
                    "comments": 0,
                    "user": {"login": owner_login},
                    "body": body,
                    "last_session_count": last_session_count,
                    "last_comment_at_iso": now_iso,
                }
            )
    else:
        issue_number = previous_issue_number
        new_comments = previous_comments + 1
        if existing_issue is not None:
            existing_issue["comments"] = new_comments
            existing_issue["last_comment_at_iso"] = now_iso
            existing_issue["last_session_count"] = last_session_count
    state["fingerprints"][repo_fingerprint_key] = {
        "issue_number": issue_number,
        "state": "open",
        "state_reason": None,
        "closed_at_iso": None,
        "comment_count": new_comments,
        "last_comment_at_iso": now_iso,
        "last_session_count": last_session_count,
    }
    return action == "create"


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

        if _record_published_issue_state(
            action,
            gh_result.stdout,
            previous_issue_number,
            existing_issue,
            previous_fp_state,
            owner_login,
            owner_issues,
            proposal,
            body,
            repo_fingerprint_key,
            state,
            now_utc,
        ):
            created_this_sweep += 1
            open_audit_count += 1

    return had_failure, had_deferred
