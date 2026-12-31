"""Tool call normalization, self-audit detection, and subagent session-tree collapsing."""

from __future__ import annotations

from typing import Any

from .constants import (
    _RETRO,
    ADDITIONAL_METADATA_BLOCK_RE,
    SELF_AUDIT_CMD_RE,
    SELF_AUDIT_MARKERS,
    SENTINEL_MARKER,
    SYSTEM_MESSAGE_BLOCK_RE,
    UUID_RE,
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
    """Return True when a transcript invokes a learn-brain-sweep or retro self-audit."""
    for record in records:
        record_type = record.get("type")
        content = record.get("content")
        if record_type == "USER_INPUT" and isinstance(content, str):
            user_text = SYSTEM_MESSAGE_BLOCK_RE.sub("", ADDITIONAL_METADATA_BLOCK_RE.sub("", content))
            if any(marker in user_text for marker in SELF_AUDIT_MARKERS):
                return True
        elif record_type == "SYSTEM_MESSAGE" and isinstance(content, str):
            if SENTINEL_MARKER in content:
                return True
        elif record_type == "PLANNER_RESPONSE":
            for tool_name, args in _iter_record_tool_calls(record):
                if tool_name == "run_command":
                    cmd = str(args.get("CommandLine") or "")
                    if SELF_AUDIT_CMD_RE.search(cmd):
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
