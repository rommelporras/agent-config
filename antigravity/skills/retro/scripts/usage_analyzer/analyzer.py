"""Core transcript analysis, multi-session collection, and report assembly."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .parsing import (
    SCHEMA_VERSION,
    _calc_cache_hit_pct,
    _coerce_int,
    _extract_session_id,
    _is_model_step,
    _is_read_only_call,
    _mask_session_id,
    _parse_ts,
    _redact_path,
    _tool_signature,
    unwrap_args,
)


def _load_transcript_records(path: Path) -> tuple[list[dict[str, Any]], int]:
    """Read JSON object records from `transcript.jsonl`, counting malformed lines."""
    malformed_lines = 0
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                decoded = json.loads(stripped)
            except json.JSONDecodeError:
                malformed_lines += 1
                continue
            if not isinstance(decoded, dict):
                malformed_lines += 1
                continue
            records.append(decoded)
    return records, malformed_lines


def _classify_cache_miss_cause(
    model_name: str,
    prev_model_name: str | None,
    cur_dt: datetime | None,
    prev_model_dt: datetime | None,
    intervening_records: list[dict[str, Any]],
    idle_gap_minutes: float,
    heavy_output_chars: int,
) -> str:
    """Attribute a cache-miss spike to model_switch, idle_ttl_gap, heavy_tool_output, or context_shift."""
    has_heavy_output = any(
        (isinstance(step.get("content"), str) and len(step["content"]) >= heavy_output_chars)
        or (isinstance(step.get("truncated_fields"), (list, tuple)) and "content" in step["truncated_fields"])
        for step in intervening_records
    )
    idle_gap = cur_dt is not None and prev_model_dt is not None and (cur_dt - prev_model_dt).total_seconds() >= idle_gap_minutes * 60.0
    if prev_model_name is not None and model_name != prev_model_name:
        return "model_switch"
    if idle_gap:
        return "idle_ttl_gap"
    return "heavy_tool_output" if has_heavy_output else "context_shift"


def _record_duplicate_read_ranges(
    tool_calls: list[dict[str, Any]],
    reads_by_path: dict[str, list[tuple[int, int | float]]],
    strict_privacy: bool,
) -> None:
    """Append non-continuation read_file line ranges keyed by redacted path."""
    for call in tool_calls:
        if call.get("name") != "read_file":
            continue
        args = unwrap_args(call.get("args"))
        raw_file = str(args.get("Path") or args.get("path") or "")
        if not raw_file:
            continue
        byte_offset = _coerce_int(args.get("ByteOffset"))
        if byte_offset is not None and byte_offset > 0:
            continue
        start_line = _coerce_int(args.get("StartLine")) or 1
        end_val = _coerce_int(args.get("EndLine"))
        end_line: int | float = end_val if end_val is not None else float("inf")
        norm_path = _redact_path(raw_file, strict_privacy=strict_privacy)
        reads_by_path.setdefault(norm_path, []).append((start_line, end_line))


def _compute_duplicate_reads(reads_by_path: dict[str, list[tuple[int, int | float]]]) -> list[dict[str, Any]]:
    """Return paths whose recorded read_file ranges overlap at least once."""
    duplicate_reads: list[dict[str, Any]] = []
    for norm_path, ranges in sorted(reads_by_path.items()):
        if len(ranges) < 2:
            continue
        overlapping_indices: set[int] = set()
        for first_idx, (start_one, end_one) in enumerate(ranges):
            for second_idx in range(first_idx + 1, len(ranges)):
                start_two, end_two = ranges[second_idx]
                if start_one <= end_two and start_two <= end_one:
                    overlapping_indices.add(first_idx)
                    overlapping_indices.add(second_idx)
        if overlapping_indices:
            duplicate_reads.append({"path": norm_path, "count": len(overlapping_indices)})
    return duplicate_reads


def _update_retry_cluster(
    tool_calls: list[dict[str, Any]],
    step_idx: int,
    prev_model_step_idx: int | None,
    prev_sigs: set[tuple[str, str]],
    active_retry: dict[str, Any] | None,
    retry_clusters: list[dict[str, Any]],
    strict_privacy: bool,
) -> tuple[set[tuple[str, str]], dict[str, Any] | None]:
    """Update consecutive retry cluster state and return updated (cur_sigs, active_retry)."""
    cur_sigs = {signature for call in tool_calls if (signature := _tool_signature(call, strict_privacy=strict_privacy))[1]}
    repeated = sorted(prev_sigs & cur_sigs)
    if not repeated:
        if active_retry is not None:
            retry_clusters.append(active_retry)
        return cur_sigs, None
    target_sig = repeated[0]
    if active_retry is not None and active_retry["tool"] == target_sig[0] and active_retry["target"] == target_sig[1]:
        active_retry["end_step"] = step_idx
        active_retry["repeat_turns"] += 1
        return cur_sigs, active_retry
    if active_retry is not None:
        retry_clusters.append(active_retry)
    return cur_sigs, {
        "start_step": prev_model_step_idx if prev_model_step_idx is not None else step_idx,
        "end_step": step_idx,
        "tool": target_sig[0],
        "target": target_sig[1],
        "repeat_turns": 2,
    }


def _flush_serial_run(
    serial_runs: list[dict[str, Any]],
    cur_serial_start: int | None,
    cur_serial_end: int | None,
    cur_serial_count: int,
) -> tuple[None, None, int]:
    """Record a completed run of >= 2 consecutive single read-only turns."""
    if cur_serial_count >= 2 and cur_serial_start is not None and cur_serial_end is not None:
        serial_runs.append({"start_step": cur_serial_start, "end_step": cur_serial_end, "turn_count": cur_serial_count})
    return None, None, 0


def _accumulate_model_bucket(
    by_model: dict[str, dict[str, Any]],
    model_name: str,
    input_tokens: int,
    cache_read_tokens: int,
    output_tokens: int,
    thinking_chars: int,
) -> None:
    """Add one model turn's token and thinking counters to `by_model`."""
    bucket = by_model.setdefault(
        model_name,
        {"turns": 0, "input_tokens": 0, "cache_read_tokens": 0, "cache_hit_pct": None, "output_tokens": 0, "thinking_chars": 0},
    )
    bucket["turns"] += 1
    bucket["input_tokens"] += input_tokens
    bucket["cache_read_tokens"] += cache_read_tokens
    bucket["output_tokens"] += output_tokens
    bucket["thinking_chars"] += thinking_chars


def _maybe_record_cache_spike(
    cache_miss_spikes: list[dict[str, Any]],
    step_idx: int,
    model_name: str,
    prev_model_name: str | None,
    input_tokens: int,
    cache_read_tokens: int,
    cur_dt: datetime | None,
    prev_model_dt: datetime | None,
    intervening_records: list[dict[str, Any]],
    idle_gap_minutes: float,
    heavy_output_chars: int,
) -> None:
    """Append a cache_miss_spikes entry when a post-Turn-0 step misses cache."""
    step_hit = _calc_cache_hit_pct(input_tokens, cache_read_tokens)
    is_spike = (input_tokens + cache_read_tokens > 0 and step_hit is not None and step_hit < 60.0) or (
        input_tokens >= 5000 and cache_read_tokens == 0
    )
    if not is_spike:
        return
    cause = _classify_cache_miss_cause(
        model_name, prev_model_name, cur_dt, prev_model_dt, intervening_records, idle_gap_minutes, heavy_output_chars
    )
    cache_miss_spikes.append({
        "step_index": step_idx,
        "model": model_name,
        "cause": cause,
        "input_tokens": input_tokens,
        "cache_read_tokens": cache_read_tokens,
        "cache_hit_pct": step_hit,
    })


def analyze_transcript(
    path: Path,
    *,
    idle_gap_minutes: float = 5.0,
    heavy_output_chars: int = 20000,
    high_thinking_chars: int = 2000,
    strict_privacy: bool = False,
) -> dict[str, Any]:
    """Analyze a single `transcript.jsonl` file and return structured metrics and waste signals."""
    session_id = _mask_session_id(_extract_session_id(path), strict_privacy)
    records, malformed_lines = _load_transcript_records(path)

    timestamps = [dt for record in records if (dt := _parse_ts(record.get("created_at"))) is not None]
    started_dt = min(timestamps) if timestamps else None
    ended_dt = max(timestamps) if timestamps else None
    duration_s = round((ended_dt - started_dt).total_seconds(), 2) if started_dt and ended_dt else 0.0
    error_steps = sum(1 for record in records if record.get("status") == "ERROR")

    total_input = total_cache_read = total_output = total_thinking_chars = 0
    turn0_input: int | None = None
    cold_start = False
    by_model: dict[str, dict[str, Any]] = {}
    cache_miss_spikes: list[dict[str, Any]] = []
    thinking_candidates: list[dict[str, Any]] = []
    thinking_heavy_count = 0
    reads_by_path: dict[str, list[tuple[int, int | float]]] = {}
    serial_runs: list[dict[str, Any]] = []
    cur_serial_start: int | None = None
    cur_serial_end: int | None = None
    cur_serial_count = 0
    retry_clusters: list[dict[str, Any]] = []
    prev_sigs: set[tuple[str, str]] = set()
    active_retry: dict[str, Any] | None = None

    model_turn_idx = 0
    prev_model_step_pos: int | None = None
    prev_model_step_idx: int | None = None
    prev_model_name: str | None = None
    prev_model_dt: datetime | None = None

    for pos, record in enumerate(records):
        if record.get("type") == "USER_INPUT":
            cur_serial_start, cur_serial_end, cur_serial_count = _flush_serial_run(
                serial_runs, cur_serial_start, cur_serial_end, cur_serial_count
            )
            if active_retry is not None:
                retry_clusters.append(active_retry)
                active_retry = None
            prev_sigs = set()
            continue
        if not _is_model_step(record):
            continue

        step_idx = _coerce_int(record.get("step_index"))
        if step_idx is None:
            step_idx = pos
        model_name = str(record.get("model") or "unknown")
        input_tokens = _coerce_int(record.get("input_tokens")) or 0
        cache_read_tokens = _coerce_int(record.get("cache_read_tokens")) or 0
        output_tokens = _coerce_int(record.get("output_tokens")) or 0
        raw_thinking = record.get("thinking")
        thinking_chars = len(raw_thinking) if isinstance(raw_thinking, str) else 0
        cur_dt = _parse_ts(record.get("created_at"))

        total_input += input_tokens
        total_cache_read += cache_read_tokens
        total_output += output_tokens
        total_thinking_chars += thinking_chars
        _accumulate_model_bucket(by_model, model_name, input_tokens, cache_read_tokens, output_tokens, thinking_chars)

        if model_turn_idx == 0:
            if cache_read_tokens == 0:
                turn0_input = input_tokens
                cold_start = True
        else:
            intervening = records[(prev_model_step_pos + 1) : pos] if prev_model_step_pos is not None else []
            _maybe_record_cache_spike(
                cache_miss_spikes, step_idx, model_name, prev_model_name, input_tokens, cache_read_tokens,
                cur_dt, prev_model_dt, intervening, idle_gap_minutes, heavy_output_chars,
            )

        raw_calls = record.get("tool_calls")
        tool_calls = [call for call in raw_calls if isinstance(call, dict)] if isinstance(raw_calls, list) else []
        if thinking_chars >= high_thinking_chars:
            thinking_heavy_count += 1
        if thinking_chars > 0:
            thinking_candidates.append(
                {
                    "step_index": step_idx,
                    "model": model_name,
                    "thinking_chars": thinking_chars,
                    "output_tokens": output_tokens,
                    "tools": [str(call.get("name") or "unknown") for call in tool_calls],
                }
            )

        _record_duplicate_read_ranges(tool_calls, reads_by_path, strict_privacy)
        if len(tool_calls) == 1 and _is_read_only_call(tool_calls[0]):
            cur_serial_start = step_idx if cur_serial_start is None else cur_serial_start
            cur_serial_end = step_idx
            cur_serial_count += 1
        else:
            cur_serial_start, cur_serial_end, cur_serial_count = _flush_serial_run(
                serial_runs, cur_serial_start, cur_serial_end, cur_serial_count
            )

        prev_sigs, active_retry = _update_retry_cluster(
            tool_calls, step_idx, prev_model_step_idx, prev_sigs, active_retry, retry_clusters, strict_privacy
        )
        model_turn_idx += 1
        prev_model_step_pos = pos
        prev_model_step_idx = step_idx
        prev_model_name = model_name
        prev_model_dt = cur_dt

    _flush_serial_run(serial_runs, cur_serial_start, cur_serial_end, cur_serial_count)
    if active_retry is not None:
        retry_clusters.append(active_retry)
    for model_stats in by_model.values():
        model_stats["cache_hit_pct"] = _calc_cache_hit_pct(
            model_stats["input_tokens"], model_stats["cache_read_tokens"]
        )

    top_thinking = sorted(thinking_candidates, key=lambda candidate: candidate["thinking_chars"], reverse=True)[:3]
    return {
        "summary": {
            "session_id": session_id,
            "started_at": started_dt.isoformat().replace("+00:00", "Z") if started_dt else None,
            "ended_at": ended_dt.isoformat().replace("+00:00", "Z") if ended_dt else None,
            "duration_s": duration_s,
            "total_steps": len(records),
            "turns": model_turn_idx,
            "turn0_input": turn0_input,
            "input_tokens": total_input,
            "cache_read_tokens": total_cache_read,
            "cache_hit_pct": _calc_cache_hit_pct(total_input, total_cache_read),
            "output_tokens": total_output,
            "thinking_chars": total_thinking_chars,
            "error_steps": error_steps,
            "malformed_lines": malformed_lines,
        },
        "by_model": by_model,
        "detectors": {
            "cold_start": cold_start,
            "cache_miss_spikes": cache_miss_spikes,
            "retry_clusters": retry_clusters,
            "duplicate_reads": _compute_duplicate_reads(reads_by_path),
            "serial_read_turns": serial_runs,
            "thinking_heavy": {"count": thinking_heavy_count, "top_steps": top_thinking},
        },
    }


def collect_transcripts(brain_dir: Path, days: int | None, limit: int) -> tuple[list[Path], int]:
    """Discover readable `transcript.jsonl` files under `brain_dir`, counting unreadable entries."""
    if limit < 0:
        raise ValueError("limit must be >= 0")
    unreadable = 0
    candidates: list[tuple[float, Path]] = []
    try:
        if not brain_dir.is_dir():
            return [], 1
        entries = list(brain_dir.iterdir())
    except OSError:
        return [], 1

    cutoff = (datetime.now(UTC) - timedelta(days=days)).timestamp() if days is not None else None
    for entry in entries:
        transcript_path = entry / ".system_generated" / "logs" / "transcript.jsonl"
        try:
            if not transcript_path.is_file():
                continue
            stat_result = transcript_path.stat()
            if cutoff is not None and stat_result.st_mtime < cutoff:
                continue
            candidates.append((stat_result.st_mtime, transcript_path))
        except OSError:
            unreadable += 1

    candidates.sort(key=lambda item: item[0], reverse=True)
    paths = [transcript_path for _, transcript_path in candidates]
    return (paths[:limit] if limit > 0 else paths), unreadable


def build_report(sessions: list[dict[str, Any]], unreadable_sessions: int = 0) -> dict[str, Any]:
    """Assemble full aggregate + per-session JSON report payload."""
    tot_in = sum(session["summary"]["input_tokens"] for session in sessions)
    tot_cr = sum(session["summary"]["cache_read_tokens"] for session in sessions)
    tot_out = sum(session["summary"]["output_tokens"] for session in sessions)
    tot_think = sum(session["summary"]["thinking_chars"] for session in sessions)
    tot_turns = sum(session["summary"]["turns"] for session in sessions)
    tot_err = sum(session["summary"]["error_steps"] for session in sessions)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "aggregates": {
            "session_count": len(sessions),
            "unreadable_sessions": unreadable_sessions,
            "turns": tot_turns,
            "input_tokens": tot_in,
            "cache_read_tokens": tot_cr,
            "cache_hit_pct": _calc_cache_hit_pct(tot_in, tot_cr),
            "output_tokens": tot_out,
            "thinking_chars": tot_think,
            "error_steps": tot_err,
        },
        "sessions": sessions,
    }
