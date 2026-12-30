"""Tool call normalization, session tree collapsing, and root friction signal detectors."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .constants import (
    ABNORMAL_STATUSES,
    CONFIG_CMD_RE,
    CORRECTION_RE,
    DIRECTIVE_RE,
    FENCED_BLOCK_RE,
    HTML_COMMENT_RE,
    MD_IMAGE_RE,
    MD_LINK_RE,
    REJECTION_RE,
    REPO_RELATIVE_PREFIXES,
    SELF_AUDIT_MARKERS,
    SYSTEM_MESSAGE_BLOCK_RE,
    UUID_RE,
    WRITE_TOOL_NAMES,
    _RETRO,
)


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
    normalized_name = name_map.get(raw_name, raw_name)
    normalized_args = dict(args)

    if "Path" not in normalized_args:
        for alt_key in ("AbsolutePath", "TargetFile", "path", "target_file", "file_path"):
            if alt_key in normalized_args and isinstance(normalized_args[alt_key], str):
                normalized_args["Path"] = normalized_args[alt_key]
                break
    if "ByteOffset" not in normalized_args and "ContentOffset" in normalized_args:
        raw_offset = normalized_args["ContentOffset"]
        if isinstance(raw_offset, int) and not isinstance(raw_offset, bool):
            normalized_args["ByteOffset"] = raw_offset
        elif isinstance(raw_offset, str) and raw_offset.strip().isdigit():
            normalized_args["ByteOffset"] = int(raw_offset.strip())
    return normalized_name, normalized_args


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
        record_type = record.get("type")
        if record_type == "GENERIC":
            content = record.get("content")
            if isinstance(content, str) and (
                "conversationid" in content.lower()
                or "conversation_id" in content.lower()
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
    for session_key, bundle in sessions.items():
        by_surface_id[(bundle["surface"], bundle["session_id"].lower())] = session_key

    parent_of: dict[str, str] = {}
    for session_key, bundle in sessions.items():
        surface = bundle["surface"]
        child_uuids = _extract_linked_child_uuids(bundle["records"], bundle["session_id"])
        for child_uuid in child_uuids:
            child_key = by_surface_id.get((surface, child_uuid))
            if child_key and child_key != session_key and child_key not in parent_of:
                parent_of[child_key] = session_key

    def find_root(session_key: str) -> str:
        seen_keys: set[str] = set()
        current_key = session_key
        while current_key in parent_of and current_key not in seen_keys:
            seen_keys.add(current_key)
            current_key = parent_of[current_key]
        return current_key

    children_by_root: dict[str, list[str]] = {key: [] for key in sessions}
    for session_key in sessions:
        root_key = find_root(session_key)
        if root_key != session_key:
            children_by_root[root_key].append(session_key)

    collapsed: dict[str, dict[str, Any]] = {}
    for session_key, bundle in sessions.items():
        has_parent = find_root(session_key) != session_key
        records = bundle["records"]
        has_user_input = any(record.get("type") == "USER_INPUT" for record in records)
        first_type = records[0].get("type") if records else None
        is_orphan_worker = (not has_parent) and (not has_user_input) and first_type == "SYSTEM_MESSAGE"
        enriched = dict(bundle)
        enriched["is_root_session"] = (not has_parent) and (not is_orphan_worker)
        enriched["child_keys"] = sorted(children_by_root[session_key])
        collapsed[session_key] = enriched
    return collapsed


def clean_user_input_text(raw_text: str, max_bytes: int = 4096) -> str:
    """Strip HTML comments and Markdown link/image targets, then cap safely on a UTF-8 boundary."""
    text = HTML_COMMENT_RE.sub("", raw_text)
    text = MD_IMAGE_RE.sub("", text)
    text = MD_LINK_RE.sub(r"\1", text)
    text = text.strip()
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def strip_for_pushback_check(raw_text: str) -> str:
    """Remove code blocks, blockquotes, system messages, comments, and links before length checks."""
    text = SYSTEM_MESSAGE_BLOCK_RE.sub("", raw_text)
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
    repo_normalized = str(repo_root.resolve()).replace("\\", "/").rstrip("/")
    if repo_normalized and (normalized == repo_normalized or normalized.startswith(repo_normalized + "/")):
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


def classify_learning_proposal(  # noqa: C901
    session_dir: Path,
    records: list[dict[str, Any]],
    repo_root: Path,
) -> str | None:
    """Classify a session's learning_proposal.md outcome into APPLIED_IN_REPO, REJECTED_BY_USER, or UNAPPLIED_OR_LIVE_DRIFT."""
    if not (session_dir / "learning_proposal.md").is_file():
        return None

    proposal_index: int | None = None
    for index, record in enumerate(records):
        for tool_name, args in _iter_record_tool_calls(record=record):
            if tool_name in WRITE_TOOL_NAMES:
                target = str(args.get("Path") or "").replace("\\", "/")
                if target.endswith("/learning_proposal.md") or target == "learning_proposal.md":
                    proposal_index = index

    post_records = records[proposal_index + 1 :] if proposal_index is not None else records
    has_repo_apply = False
    has_live_drift = False
    has_user_rejection = False

    for record in post_records:
        if record.get("type") == "USER_INPUT":
            content = record.get("content")
            if isinstance(content, str):
                stripped = strip_for_pushback_check(content)
                if stripped and len(stripped) <= 300 and REJECTION_RE.search(stripped):
                    has_user_rejection = True
        for tool_name, args in _iter_record_tool_calls(record):
            if tool_name in WRITE_TOOL_NAMES:
                target = str(args.get("Path") or "")
                if _is_agent_config_path(target, repo_root):
                    has_repo_apply = True
                elif _is_gemini_config_path(target):
                    has_live_drift = True
            elif tool_name == "run_command":
                command_line = str(args.get("CommandLine") or "")
                if CONFIG_CMD_RE.search(command_line):
                    has_repo_apply = True

    if has_repo_apply:
        return "APPLIED_IN_REPO"
    if has_live_drift:
        return "UNAPPLIED_OR_LIVE_DRIFT"
    if has_user_rejection:
        return "REJECTED_BY_USER"
    return "UNAPPLIED_OR_LIVE_DRIFT"


def _command_class(raw_command: str) -> str:
    """Bucket a shell command into a stable non-sensitive head token for retry detection."""
    parts = raw_command.strip().split()
    return parts[0].lower() if parts else "unknown"


def _is_abnormal_record(record: dict[str, Any]) -> bool:
    """Return True for abnormal step statuses or ERROR_MESSAGE records."""
    status = str(record.get("status") or "").upper()
    return status in ABNORMAL_STATUSES or record.get("type") == "ERROR_MESSAGE"


def detect_root_signals(root_bundle: dict[str, Any], repo_root: Path) -> dict[str, Any]:  # noqa: C901
    """Detect structured friction and learning signals across a root session and its children."""
    records: list[dict[str, Any]] = list(root_bundle.get("records", []))
    session_dir = Path(root_bundle["session_dir"])
    proposal_state = classify_learning_proposal(session_dir, records, repo_root)

    error_steps = 0
    user_corrections = 0
    explicit_directives_count = 0
    repeated_errors = 0
    permission_denials = 0
    duplicate_reads = 0
    serial_read_turns = 0
    cache_miss_spikes = 0
    flagged_user_snippets: list[str] = []

    model_turn_index = 0
    prev_was_model_or_abnormal = False
    pending_tool_class: str | None = None
    consecutive_error_class: str | None = None
    consecutive_error_count = 0
    cluster_failures = 0
    seen_reads: dict[str, int] = {}
    serial_run = 0
    prev_input_tokens: int | None = None

    for record in records:
        record_type = record.get("type")
        is_abnormal = _is_abnormal_record(record)
        if is_abnormal:
            error_steps += 1
            cluster_failures += 1
            content = str(record.get("content") or "") + " " + str(record.get("error") or "")
            if any(token in content.lower() for token in ("permission denied", "eacces", "sandbox", "not allowed")):
                permission_denials += 1

        if record_type == "CHECKPOINT":
            # Exclude CHECKPOINT from Turn-0 model_turn_index counting per local probe.
            continue

        if record_type == "USER_INPUT":
            serial_run = 0
            raw_content = record.get("content")
            if isinstance(raw_content, str) and model_turn_index > 0:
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

        if record_type == "PLANNER_RESPONSE":
            input_tokens = record.get("input_tokens")
            cache_read_tokens = record.get("cache_read_tokens")
            if (
                model_turn_index > 0
                and isinstance(input_tokens, int)
                and isinstance(cache_read_tokens, int)
                and (input_tokens + cache_read_tokens) > 0
            ):
                hit_pct = _RETRO._calc_cache_hit_pct(input_tokens, cache_read_tokens)
                if hit_pct is not None and hit_pct < 60.0:
                    cache_miss_spikes += 1
            elif (
                model_turn_index > 0
                and isinstance(input_tokens, int)
                and prev_input_tokens is not None
                and input_tokens >= 5000
                and cache_read_tokens == 0
            ):
                cache_miss_spikes += 1
            if isinstance(input_tokens, int):
                prev_input_tokens = input_tokens

            tool_calls = _iter_record_tool_calls(record)
            if len(tool_calls) == 1 and tool_calls[0][0] == "read_file":
                serial_run += 1
                if serial_run == 2:
                    serial_read_turns += 1
            else:
                serial_run = 0

            for tool_name, args in tool_calls:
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

            model_turn_index += 1
            prev_was_model_or_abnormal = True
            continue

        if is_abnormal:
            error_class = pending_tool_class or "unknown"
            if error_class == consecutive_error_class:
                consecutive_error_count += 1
            else:
                consecutive_error_class = error_class
                consecutive_error_count = 1
            if consecutive_error_count == 2:
                repeated_errors += 1
            prev_was_model_or_abnormal = True
        elif record_type == "GENERIC" and pending_tool_class is not None:
            consecutive_error_class = None
            consecutive_error_count = 0
            pending_tool_class = None

    if cluster_failures >= 3 and repeated_errors == 0:
        repeated_errors = 1

    signal_classes: list[str] = []
    if proposal_state == "UNAPPLIED_OR_LIVE_DRIFT":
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
        "learning_proposal_state": proposal_state,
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
