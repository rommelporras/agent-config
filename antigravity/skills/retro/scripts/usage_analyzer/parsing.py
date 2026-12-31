"""Constants, redaction, parsing, and tool-classification helpers for transcript analysis."""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
CSV_COLUMNS = [
    "session_id",
    "started_at",
    "duration_s",
    "turns",
    "turn0_input",
    "input_tokens",
    "cache_read_tokens",
    "cache_hit_pct",
    "output_tokens",
    "thinking_chars",
    "error_steps",
    "retry_clusters",
    "duplicate_reads",
    "serial_read_turns",
    "models",
]
_READ_ONLY_CMD_RE = re.compile(
    r"^(?:git\s+(?:status|diff|log|show|branch|ls-files|rev-parse)\b|rg\b|grep\b|ls\b|find\b|wc\b|stat\b|head\b|tail\b)"
)
_MUTATING_FIND_FLAG_RE = re.compile(r"\s-(?:exec(?:dir)?|ok(?:dir)?|delete|fprint(?:0|f)?|fls)(?:\s|$)")
_USER_HOME_RE = re.compile(r"/(?:home|Users)/[^/\s\"']+")


def _redact_path(raw_path: str, strict_privacy: bool = False) -> str:
    """Redact local home prefixes to `~` and optionally mask project directories."""
    if not raw_path:
        return ""
    home = os.environ.get("HOME", "").rstrip("/")
    path = raw_path
    if home and home != "/" and (path == home or path.startswith(home + "/")):
        path = "~" + path[len(home) :]
    path = _USER_HOME_RE.sub("~", path)

    if strict_privacy:
        parts = path.split("/")
        if parts[0] == "~" and len(parts) >= 2 and parts[1]:
            if len(parts) == 2:
                proj_hash = hashlib.sha256(path.encode("utf-8")).hexdigest()[:6]
                return f"~/proj-{proj_hash}"
            mid_hash = hashlib.sha256("/".join(parts[:-1]).encode("utf-8")).hexdigest()[:6]
            return f"~/proj-{mid_hash}/{parts[-1]}"
        if path.startswith("/") and len(parts) >= 2:
            if len(parts) == 2:
                proj_hash = hashlib.sha256(path.encode("utf-8")).hexdigest()[:6]
                return f"/proj-{proj_hash}"
            mid_hash = hashlib.sha256("/".join(parts[:-1]).encode("utf-8")).hexdigest()[:6]
            return f"/proj-{mid_hash}/{parts[-1]}"
        if len(parts) >= 2:
            mid_hash = hashlib.sha256("/".join(parts[:-1]).encode("utf-8")).hexdigest()[:6]
            return f"proj-{mid_hash}/{parts[-1]}"
    return path


def _mask_session_id(session_id: str, strict_privacy: bool) -> str:
    """Return raw session ID or an 8-char SHA-256 prefix under strict privacy."""
    if not strict_privacy:
        return session_id
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:8]


def _unwrap_scalar(raw_value: Any) -> Any:
    """Decode JSON-encoded scalar strings emitted by compact `transcript.jsonl`."""
    if not isinstance(raw_value, str):
        return raw_value
    stripped = raw_value.strip()
    if not stripped:
        return raw_value
    if stripped[0] in ('"', "-", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9") or stripped in (
        "true",
        "false",
        "null",
    ):
        try:
            decoded = json.loads(stripped)
        except json.JSONDecodeError:
            return raw_value
        if isinstance(decoded, (str, int, float, bool)):
            return decoded
    return raw_value


def unwrap_args(raw_args: Any) -> dict[str, Any]:
    """Normalize tool call `args` dictionary across compact and full transcript formats."""
    if not isinstance(raw_args, dict):
        return {}
    return {str(arg_key): _unwrap_scalar(arg_value) for arg_key, arg_value in raw_args.items()}


def _coerce_int(raw_value: Any) -> int | None:
    """Safely coerce numeric or numeric-string line bounds to int while rejecting booleans."""
    if isinstance(raw_value, bool) or raw_value is None:
        return None
    if isinstance(raw_value, int):
        return raw_value
    if isinstance(raw_value, float) and raw_value.is_integer():
        return int(raw_value)
    if isinstance(raw_value, str):
        stripped_text = raw_value.strip()
        if stripped_text.lstrip("-").isdigit():
            try:
                return int(stripped_text)
            except ValueError:
                return None
    return None


def _parse_ts(raw_ts: Any) -> datetime | None:
    """Parse ISO-8601 timestamps (including trailing `Z`) into UTC-aware datetimes."""
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        return None
    text = raw_ts.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed_dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed_dt.tzinfo is None:
        return parsed_dt.replace(tzinfo=UTC)
    return parsed_dt


def _extract_session_id(path: Path) -> str:
    """Derive conversation/session ID from standard brain layout or direct file paths."""
    resolved = path.resolve()
    if resolved.parent.name == "logs" and len(resolved.parents) >= 3 and resolved.parents[1].name == ".system_generated":
        return resolved.parents[2].name
    if resolved.stem in ("transcript", "transcript_full") and resolved.parent.name:
        return resolved.parent.name
    return resolved.stem


def _is_model_step(record: dict[str, Any]) -> bool:
    """Return True when a transcript record represents a model turn rather than a tool result."""
    record_type = record.get("type")
    if record_type == "PLANNER_RESPONSE":
        return True
    if record_type in ("GENERIC", "USER_INPUT", "SYSTEM_MESSAGE"):
        return False
    return "model" in record or "input_tokens" in record or "cache_read_tokens" in record


def _calc_cache_hit_pct(input_tokens: int, cache_read_tokens: int) -> float | None:
    """Compute cache hit percentage rounded to 2 decimals, or None when denominator is zero."""
    denominator = input_tokens + cache_read_tokens
    if denominator <= 0:
        return None
    return round((cache_read_tokens / denominator) * 100.0, 2)


def _tool_signature(tool_call: dict[str, Any], strict_privacy: bool) -> tuple[str, str]:
    """Build a privacy-safe (tool_name, target_or_command) signature for retry analysis."""
    name = str(tool_call.get("name") or "unknown")
    args = unwrap_args(tool_call.get("args"))
    if name == "read_file":
        byte_offset = _coerce_int(args.get("ByteOffset"))
        if byte_offset is not None and byte_offset > 0:
            return (name, "")
        target = _redact_path(str(args.get("Path") or args.get("path") or ""), strict_privacy=strict_privacy)
        if not target:
            return (name, "")
        start_line = _coerce_int(args.get("StartLine")) or 1
        end_line = _coerce_int(args.get("EndLine"))
        span = f"{start_line}-{end_line if end_line is not None else 'eof'}"
        return (name, f"{target}:{span}")
    if name in ("write_file", "edit_file"):
        target = _redact_path(str(args.get("Path") or args.get("path") or ""), strict_privacy=strict_privacy)
        return (name, target)
    if name == "run_command":
        cmd = _redact_path(str(args.get("CommandLine") or ""), strict_privacy=False).strip()
        if not cmd:
            return (name, "")
        if strict_privacy:
            head = cmd.split()[0]
            digest = hashlib.sha256(cmd.encode("utf-8")).hexdigest()[:6]
            return (name, f"{head} #{digest}")
        return (name, cmd[:120])
    return (name, "")


def _is_read_only_call(tool_call: dict[str, Any]) -> bool:
    """Return True when a tool call is a single read-only file or shell inspection."""
    name = str(tool_call.get("name") or "")
    if name == "read_file":
        return True
    if name == "run_command":
        args = unwrap_args(tool_call.get("args"))
        cmd = str(args.get("CommandLine") or "").strip()
        if any(sep in cmd for sep in ("&&", "||", "&", ";", "|", ">", "<", "$(", "`", "\n", "\r")):
            return False
        if re.match(r"^find\b", cmd) and _MUTATING_FIND_FLAG_RE.search(cmd):
            return False
        return bool(_READ_ONLY_CMD_RE.match(cmd))
    return False
