"""Fingerprint generation, sanitized issue body rendering, and owner-filtered GitHub dedup."""

from __future__ import annotations

import datetime
import hashlib
import json
import re
import subprocess
from typing import Any

from .constants import SKILL_NAME
from .state import _parse_iso_utc

FINGERPRINT_COMMENT_RE = re.compile(r"<!--\s*learn-brain-sweep:fp=(v1:[0-9a-f]{16})\s*-->")
FINGERPRINT_VISIBLE_RE = re.compile(r"Fingerprint:\s*`fp:(v1:[0-9a-f]{16})`")
TARGET_LINE_RE = re.compile(
    r"^Target:\s*(?:`([^`\n]+)`|([^\s`\n(]+))(?:\s+\([^)\n]*\))?\s*$",
    re.MULTILINE,
)
TOPIC_LINE_RE = re.compile(r"^Topic:\s*`?([^`\n]+)`?\s*$", re.MULTILINE)
GH_TIMEOUT_S = 30
MAX_OPEN_COMMENTS = 3
COMMENT_COOLDOWN_DAYS = 7
COMMENT_MIN_SESSION_DELTA = 3


def compute_fingerprint(target_path: str, target_anchor: str, topic_slug: str) -> str:
    """Compute stable dedup fingerprint `fp:v1:<16-hex>`."""
    raw_bytes = f"v1:{target_path}:{target_anchor}:{topic_slug}".encode("utf-8")
    return f"fp:v1:{hashlib.sha256(raw_bytes).hexdigest()[:16]}"


def render_issue_body(proposal: dict[str, Any], fingerprint: str, prev_issue_number: int | None = None) -> str:
    """Render sanitized GitHub Issue/digest body with visible fingerprint and zero granular timestamps."""
    fingerprint_token = fingerprint.removeprefix("fp:")
    surfaces = ", ".join(sorted(set(proposal.get("surfaces_seen", []))))
    lines = [
        f"Target: `{proposal['target_path']}` (anchor: `{proposal['target_anchor']}`)",
        f"Topic: `{proposal['topic_slug']}`",
        f"Fingerprint: `{fingerprint}`",
        f"Signal: `{proposal['signal_class']}` · Enforcement: `{proposal['enforcement_level']}` · "
        f"Distinct root sessions (30d window): `{proposal['distinct_root_sessions']}` · Surfaces: `{surfaces}`",
    ]
    if prev_issue_number is not None:
        lines.append(f"Follow-up regression referencing #{prev_issue_number}.")
    lines.extend(
        [
            "",
            "### Pattern Summary",
            str(proposal["pattern_summary"]),
            "",
            "### Root Cause",
            str(proposal["root_cause"]),
            "",
            "### Proposed Change",
            str(proposal["proposed_change"]),
            "",
            "### Verification",
            f"`{proposal['verification_cmd']}`",
            "",
            f"<!-- {SKILL_NAME}:fp={fingerprint_token} -->",
        ]
    )
    return "\n".join(lines) + "\n"


def _parse_concatenated_json_arrays(stdout: str) -> list[dict[str, Any]]:
    """Parse one or more concatenated JSON arrays emitted by `gh api --paginate`."""
    items: list[dict[str, Any]] = []
    decoder = json.JSONDecoder()
    index = 0
    length = len(stdout)
    while index < length:
        while index < length and stdout[index].isspace():
            index += 1
        if index >= length:
            break
        decoded, end_index = decoder.raw_decode(stdout, index)
        index = end_index
        if isinstance(decoded, list):
            for entry in decoded:
                if isinstance(entry, dict):
                    items.append(entry)
        elif isinstance(decoded, dict):
            items.append(decoded)
    return items


def fetch_owner_issues(gh_bin: str, owner_repo: str) -> tuple[str, list[dict[str, Any]]]:
    """Fetch paginated issues authored strictly by the authenticated owner, excluding PRs."""
    user_result = subprocess.run(
        [gh_bin, "api", "user", "--jq", ".login"],
        capture_output=True,
        text=True,
        shell=False,
        timeout=GH_TIMEOUT_S,
        check=False,
    )
    if user_result.returncode != 0 or not user_result.stdout.strip():
        raise RuntimeError(f"Failed to resolve authenticated GitHub login (exit {user_result.returncode})")
    owner_login = user_result.stdout.strip()

    issues_result = subprocess.run(
        [gh_bin, "api", f"repos/{owner_repo}/issues?state=all&creator={owner_login}&per_page=100", "--paginate"],
        capture_output=True,
        text=True,
        shell=False,
        timeout=GH_TIMEOUT_S,
        check=False,
    )
    if issues_result.returncode != 0:
        raise RuntimeError(f"Failed to list owner issues (exit {issues_result.returncode})")

    raw_items = _parse_concatenated_json_arrays(issues_result.stdout)
    owner_issues: list[dict[str, Any]] = []
    for item in raw_items:
        if "pull_request" in item:
            continue
        author = item.get("user", {})
        if not isinstance(author, dict) or author.get("login") != owner_login:
            continue
        owner_issues.append(item)
    return owner_login, owner_issues


def _extract_body_fingerprint(body: str) -> str | None:
    """Extract `fp:v1:<hex>` from HTML comment or visible metadata row."""
    comment_match = FINGERPRINT_COMMENT_RE.search(body)
    if comment_match:
        return f"fp:{comment_match.group(1)}"
    visible_match = FINGERPRINT_VISIBLE_RE.search(body)
    if visible_match:
        return f"fp:{visible_match.group(1)}"
    return None


def match_existing_issue(
    proposal: dict[str, Any],
    fingerprint: str,
    issues: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Match an owner-authored issue by fingerprint or (Target, Topic), ranking open/newest first."""
    expected_target = str(proposal["target_path"]).strip().lower()
    expected_topic = str(proposal["topic_slug"]).strip().lower()
    matches: list[dict[str, Any]] = []
    seen_object_ids: set[int] = set()
    for issue in issues:
        body = str(issue.get("body") or "")
        is_match = _extract_body_fingerprint(body) == fingerprint
        if not is_match:
            target_match = TARGET_LINE_RE.search(body)
            topic_match = TOPIC_LINE_RE.search(body)
            if target_match and topic_match:
                target_field = (target_match.group(1) or target_match.group(2) or "").strip().lower()
                topic_field = topic_match.group(1).strip().lower()
                is_match = target_field == expected_target and topic_field == expected_topic
        if is_match and id(issue) not in seen_object_ids:
            seen_object_ids.add(id(issue))
            matches.append(issue)
    if not matches:
        return None
    return max(
        matches,
        key=lambda candidate: (
            1 if str(candidate.get("state") or "").lower() == "open" else 0,
            1
            if str(candidate.get("state") or "").lower() == "closed"
            and candidate.get("state_reason") == "not_planned"
            else 0,
            int(candidate.get("number", 0) or 0),
        ),
    )


def decide_issue_action(
    proposal: dict[str, Any],
    fingerprint: str,
    existing: dict[str, Any] | None,
    open_audit_count: int,
    options: dict[str, Any],
) -> str:
    """Return one of: create, comment, suppress, skip_open_cap, skip_sweep_cap."""
    _ = fingerprint
    max_per_sweep = int(options.get("max_issues_per_sweep", 3))
    max_open = int(options.get("max_open_issues", 10))
    created_count = int(options.get("created_this_sweep", 0))
    now_utc: datetime.datetime = options.get("now_utc") or datetime.datetime.now(datetime.timezone.utc)

    if existing is None:
        if open_audit_count >= max_open:
            return "skip_open_cap"
        if created_count >= max_per_sweep:
            return "skip_sweep_cap"
        return "create"

    issue_state = str(existing.get("state") or "").lower()
    state_reason = existing.get("state_reason")
    if issue_state == "closed":
        if state_reason == "not_planned":
            return "suppress"
        closed_dt = _parse_iso_utc(existing.get("closed_at") or existing.get("closed_at_iso"))
        started_isos: list[str] = list(options.get("qualifying_session_started_isos", []))
        if closed_dt is None or not started_isos:
            return "suppress"
        has_new_post_fix = any(
            (started_dt := _parse_iso_utc(raw_iso)) is not None and started_dt > closed_dt
            for raw_iso in started_isos
        )
        if not has_new_post_fix:
            return "suppress"
        if open_audit_count >= max_open:
            return "skip_open_cap"
        if created_count >= max_per_sweep:
            return "skip_sweep_cap"
        return "create"

    if issue_state == "open":
        last_session_count = int(existing.get("last_session_count", 0))
        github_comments = int(existing.get("comments", 0) or 0)
        tracked_comments = int(existing.get("comment_count", 0) or 0)
        comment_count = max(github_comments, tracked_comments)
        if comment_count >= MAX_OPEN_COMMENTS:
            return "suppress"
        if int(proposal.get("distinct_root_sessions", 0)) < last_session_count + COMMENT_MIN_SESSION_DELTA:
            return "suppress"
        last_comment_dt = _parse_iso_utc(existing.get("last_comment_at_iso"))
        if last_comment_dt is not None:
            if (now_utc - last_comment_dt) < datetime.timedelta(days=COMMENT_COOLDOWN_DAYS):
                return "suppress"
        return "comment"

    return "suppress"


def _parse_created_issue_number(stdout: str) -> int | None:
    """Extract the numeric issue ID from `gh issue create` URL stdout."""
    from .sanitizer import ISSUE_URL_NUM_RE

    match = ISSUE_URL_NUM_RE.search(stdout.strip())
    return int(match.group(1)) if match else None
