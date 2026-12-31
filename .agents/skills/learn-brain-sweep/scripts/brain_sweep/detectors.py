"""Learning-proposal classification, user-text cleanup, and root friction signal detectors."""

from __future__ import annotations

import re
from collections import deque
from pathlib import Path
from typing import Any

from .constants import (
    ABNORMAL_STATUSES,
    ADDITIONAL_METADATA_BLOCK_RE,
    CONFIG_CMD_RE,
    CORRECTION_RE,
    DIRECTIVE_RE,
    FAILED_EXIT_CODE_RE,
    FENCED_BLOCK_RE,
    HOME_PREFIX_RE,
    HTML_COMMENT_RE,
    MD_IMAGE_RE,
    MD_LINK_RE,
    REJECTION_RE,
    REPO_RELATIVE_PREFIXES,
    STRONG_PUSHBACK_RE,
    SYSTEM_MESSAGE_BLOCK_RE,
    TASK_PROMPT_START_RE,
    USER_REQUEST_TAG_RE,
    WRITE_TOOL_NAMES,
    _RETRO,
)
from .sessions import _iter_record_tool_calls

_ABNORMAL_PERMISSION_TOKENS = (
    "permission denied", "eacces", "sandbox", "not allowed", "read-only file system", "deny rule",
)
_GENERIC_PERMISSION_TOKENS = (
    "permission denied", "eacces", "read-only file system", "sandbox error", "sandbox:", "bwrap", "not allowed",
)


def clean_user_input_text(raw_text: str, max_bytes: int = 4096) -> str:
    """Strip XML metadata/wrappers, HTML comments, Markdown link/image targets, and home prefixes."""
    text = ADDITIONAL_METADATA_BLOCK_RE.sub("", raw_text)
    text = USER_REQUEST_TAG_RE.sub("", text)
    text = HTML_COMMENT_RE.sub("", text)
    text = MD_IMAGE_RE.sub("", text)
    text = MD_LINK_RE.sub(r"\1", text)
    text = HOME_PREFIX_RE.sub("~", text)
    text = text.strip()
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def strip_for_pushback_check(raw_text: str) -> str:
    """Remove metadata, code blocks, blockquotes, system messages, comments, and links before length checks."""
    text = ADDITIONAL_METADATA_BLOCK_RE.sub("", raw_text)
    text = USER_REQUEST_TAG_RE.sub("", text)
    text = SYSTEM_MESSAGE_BLOCK_RE.sub("", text)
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


def _find_last_proposal_write_index(records: list[dict[str, Any]]) -> int | None:
    """Return the index of the last tool call writing `learning_proposal.md`, if present."""
    proposal_index: int | None = None
    for index, record in enumerate(records):
        for tool_name, args in _iter_record_tool_calls(record=record):
            if tool_name in WRITE_TOOL_NAMES:
                target = str(args.get("Path") or "").replace("\\", "/")
                if target.endswith("/learning_proposal.md") or target == "learning_proposal.md":
                    proposal_index = index
    return proposal_index


def _inspect_post_proposal_records(
    post_records: list[dict[str, Any]],
    repo_root: Path,
) -> tuple[bool, bool, bool]:
    """Inspect records following proposal creation for repo apply, live drift, or user rejection."""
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
            elif tool_name == "run_command" and CONFIG_CMD_RE.search(str(args.get("CommandLine") or "")):
                has_repo_apply = True
    return has_repo_apply, has_live_drift, has_user_rejection


def classify_learning_proposal(
    session_dir: Path,
    records: list[dict[str, Any]],
    repo_root: Path,
) -> str | None:
    """Classify a session's learning_proposal.md outcome into APPLIED_IN_REPO, REJECTED_BY_USER, or UNAPPLIED_OR_LIVE_DRIFT."""
    if not (session_dir / "learning_proposal.md").is_file():
        return None
    proposal_index = _find_last_proposal_write_index(records)
    post_records = records[proposal_index + 1 :] if proposal_index is not None else records
    has_repo_apply, has_live_drift, has_user_rejection = _inspect_post_proposal_records(post_records, repo_root)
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


def _is_abnormal_permission_denial(record: dict[str, Any]) -> bool:
    """Return True when an abnormal record reports sandbox or permission denial tokens."""
    content = (str(record.get("content") or "") + " " + str(record.get("error") or "")).lower()
    return any(token in content for token in _ABNORMAL_PERMISSION_TOKENS)


def _classify_user_pushback(
    raw_content: Any,
    model_turn_index: int,
    prev_was_model_or_abnormal: bool,
) -> str | None:
    """Classify a post-Turn-0 USER_INPUT as `directive`, `correction`, or None."""
    if not isinstance(raw_content, str) or model_turn_index <= 0 or not prev_was_model_or_abnormal:
        return None
    stripped = strip_for_pushback_check(raw_content)
    if not stripped or len(stripped) > 600:
        return None
    if DIRECTIVE_RE.search(stripped):
        return "directive"
    if CORRECTION_RE.search(stripped) and not (
        len(stripped) > 160
        and TASK_PROMPT_START_RE.match(stripped)
        and not STRONG_PUSHBACK_RE.search(stripped)
    ):
        return "correction"
    return None


def _is_cache_miss_spike(
    record: dict[str, Any],
    model_turn_index: int,
    prev_input_tokens: int | None,
) -> bool:
    """Return True when a post-Turn-0 model response shows low cache hit or zero-cache large input."""
    if model_turn_index <= 0:
        return False
    input_tokens = record.get("input_tokens")
    cache_read_tokens = record.get("cache_read_tokens")
    if isinstance(input_tokens, int) and isinstance(cache_read_tokens, int) and (input_tokens + cache_read_tokens) > 0:
        hit_pct = _RETRO._calc_cache_hit_pct(input_tokens, cache_read_tokens)
        return hit_pct is not None and hit_pct < 60.0
    return (
        isinstance(input_tokens, int)
        and prev_input_tokens is not None
        and input_tokens >= 5000
        and cache_read_tokens == 0
    )


def _record_read_file_range(args: dict[str, Any], reads_by_path: dict[str, list[tuple[int, int | float]]]) -> None:
    """Record a non-continuation read_file line range for overlapping duplicate-read detection."""
    offset = args.get("ByteOffset")
    if isinstance(offset, int) and offset > 0:
        return
    path_key = str(args.get("Path") or "")
    if not path_key:
        return
    start_line = _RETRO._coerce_int(args.get("StartLine")) or 1
    end_val = _RETRO._coerce_int(args.get("EndLine"))
    end_line: int | float = end_val if end_val is not None else float("inf")
    reads_by_path.setdefault(path_key, []).append((start_line, end_line))


def _is_generic_permission_denial(content_lower: str) -> bool:
    """Return True when a non-read GENERIC tool output indicates sandbox or permission denial."""
    if "there were sandbox errors" in content_lower or "matches user-configured deny rule" in content_lower:
        return True
    is_failed_cmd = bool(
        FAILED_EXIT_CODE_RE.search(content_lower) or "encountered error in tool execution" in content_lower
    )
    return is_failed_cmd and any(token in content_lower for token in _GENERIC_PERMISSION_TOKENS)


def _count_overlapping_read_paths(reads_by_path: dict[str, list[tuple[int, int | float]]]) -> int:
    """Count distinct file paths whose recorded read ranges overlap at least once."""
    duplicate_reads = 0
    for ranges in reads_by_path.values():
        if len(ranges) < 2:
            continue
        if any(
            ranges[i][0] <= ranges[j][1] and ranges[j][0] <= ranges[i][1]
            for i in range(len(ranges))
            for j in range(i + 1, len(ranges))
        ):
            duplicate_reads += 1
    return duplicate_reads


def _build_signal_classes(proposal_state: str | None, metrics: dict[str, int]) -> list[str]:
    """Derive ordered signal_classes from computed root friction metrics."""
    signal_classes: list[str] = []
    if proposal_state == "UNAPPLIED_OR_LIVE_DRIFT":
        signal_classes.append("learning_proposal_rescue")
    for metric_key, signal_class in (
        ("explicit_directives_count", "explicit_directive"),
        ("user_corrections", "user_correction"),
        ("repeated_errors", "repeated_error"),
        ("permission_denials", "permission_friction"),
    ):
        if metrics[metric_key] > 0:
            signal_classes.append(signal_class)
    if metrics["duplicate_reads"] > 0 or metrics["serial_read_turns"] > 0 or metrics["cache_miss_spikes"] > 0:
        signal_classes.append("passive_waste")
    return signal_classes


def _enqueue_planner_tool_calls(
    tool_calls: list[tuple[str, dict[str, Any]]],
    pending_tool_classes: deque[str | None],
    reads_by_path: dict[str, list[tuple[int, int | float]]],
    last_error_class: str | None,
) -> tuple[bool, str | None]:
    """Queue tool classes for a PLANNER_RESPONSE and report whether a write reset retry state."""
    saw_write = False
    pending_tool_classes.clear()
    for tool_name, args in tool_calls:
        if tool_name in WRITE_TOOL_NAMES:
            # Source edit resets TDD Red-Green retry state without dropping queued non-write classes.
            saw_write = True
            pending_tool_classes.append(None)
        elif tool_name == "read_file":
            pending_tool_classes.append("read_file")
            _record_read_file_range(args, reads_by_path)
        elif tool_name == "run_command":
            cmd_class = f"run_command:{_command_class(str(args.get('CommandLine') or ''))}"
            pending_tool_classes.append(cmd_class)
            last_error_class = cmd_class
        else:
            pending_tool_classes.append(tool_name)
            last_error_class = tool_name
    return saw_write, last_error_class


def _build_detector_result(
    proposal_state: str | None,
    metrics: dict[str, int],
    reads_by_path: dict[str, list[tuple[int, int | float]]],
    max_cluster_failures: int,
    flagged_user_snippets: list[str],
) -> dict[str, Any]:
    """Finalize duplicate-read, cluster-failure fallback, and signal_classes into result dict."""
    metrics["duplicate_reads"] = _count_overlapping_read_paths(reads_by_path)
    if max_cluster_failures >= 3 and metrics["repeated_errors"] == 0:
        metrics["repeated_errors"] = 1
    return {
        "learning_proposal_state": proposal_state,
        **metrics,
        "signal_classes": _build_signal_classes(proposal_state, metrics),
        "user_snippets": flagged_user_snippets[:5],
    }


def _update_error_retry_state(
    pending_tool_classes: deque[str | None],
    last_error_class: str | None,
    consecutive_error_class: str | None,
    consecutive_error_count: int,
) -> tuple[str, int, bool]:
    """Update consecutive error retry state for an abnormal record and return whether repeated_errors fired."""
    error_class = (pending_tool_classes.popleft() if pending_tool_classes else last_error_class) or "unknown"
    next_count = consecutive_error_count + 1 if error_class == consecutive_error_class else 1
    return error_class, next_count, (next_count == 2)


def detect_root_signals(root_bundle: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    """Detect structured friction and learning signals across a root session and its children."""
    records: list[dict[str, Any]] = list(root_bundle.get("records", []))
    proposal_state = classify_learning_proposal(Path(root_bundle["session_dir"]), records, repo_root)
    metrics = {
        "error_steps": 0,
        "user_corrections": 0,
        "explicit_directives_count": 0,
        "repeated_errors": 0,
        "permission_denials": 0,
        "duplicate_reads": 0,
        "serial_read_turns": 0,
        "cache_miss_spikes": 0,
    }
    flagged_user_snippets: list[str] = []

    model_turn_index = 0
    prev_was_model_or_abnormal = False
    pending_tool_classes: deque[str | None] = deque()
    last_error_class: str | None = None
    consecutive_error_class: str | None = None
    consecutive_error_count = 0
    cluster_failures = max_cluster_failures = serial_run = 0
    reads_by_path: dict[str, list[tuple[int, int | float]]] = {}
    prev_input_tokens: int | None = None

    for record in records:
        record_type = record.get("type")
        is_abnormal = _is_abnormal_record(record)
        if is_abnormal:
            metrics["error_steps"] += 1
            cluster_failures += 1
            max_cluster_failures = max(max_cluster_failures, cluster_failures)
            metrics["permission_denials"] += int(_is_abnormal_permission_denial(record))

        if record_type == "CHECKPOINT":
            # Exclude CHECKPOINT from Turn-0 model_turn_index counting per local probe.
            continue

        if record_type == "USER_INPUT":
            serial_run = cluster_failures = consecutive_error_count = 0
            consecutive_error_class = last_error_class = None
            pending_tool_classes.clear()
            pushback_kind = _classify_user_pushback(record.get("content"), model_turn_index, prev_was_model_or_abnormal)
            if pushback_kind in ("directive", "correction"):
                flagged_user_snippets.append(clean_user_input_text(str(record["content"])))
                metrics["explicit_directives_count"] += int(pushback_kind == "directive")
                metrics["user_corrections"] += int(pushback_kind == "correction")
            prev_was_model_or_abnormal = False
            continue

        if record_type == "PLANNER_RESPONSE":
            metrics["cache_miss_spikes"] += int(_is_cache_miss_spike(record, model_turn_index, prev_input_tokens))
            if isinstance(record.get("input_tokens"), int):
                prev_input_tokens = record["input_tokens"]

            tool_calls = _iter_record_tool_calls(record)
            serial_run = serial_run + 1 if (len(tool_calls) == 1 and tool_calls[0][0] == "read_file") else 0
            metrics["serial_read_turns"] += int(serial_run == 2)
            saw_write, last_error_class = _enqueue_planner_tool_calls(
                tool_calls, pending_tool_classes, reads_by_path, last_error_class
            )
            if saw_write:
                consecutive_error_class = None
                consecutive_error_count = cluster_failures = 0
            model_turn_index += 1
            prev_was_model_or_abnormal = True
            continue

        if is_abnormal:
            consecutive_error_class, consecutive_error_count, is_repeat = _update_error_retry_state(
                pending_tool_classes, last_error_class, consecutive_error_class, consecutive_error_count
            )
            metrics["repeated_errors"] += int(is_repeat)
            prev_was_model_or_abnormal = True
        elif record_type == "GENERIC" and pending_tool_classes:
            tool_class = pending_tool_classes.popleft()
            if (
                tool_class is not None
                and tool_class != "read_file"
                and _is_generic_permission_denial(str(record.get("content") or "").lower())
            ):
                metrics["permission_denials"] += 1
            consecutive_error_class = None
            consecutive_error_count = 0

    return _build_detector_result(proposal_state, metrics, reads_by_path, max_cluster_failures, flagged_user_snippets)
