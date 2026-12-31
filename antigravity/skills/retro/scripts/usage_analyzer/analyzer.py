"""Core transcript analysis, multi-session collection, and report assembly."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, UTC
from pathlib import Path
from typing import Any

from .helpers import (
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


def analyze_transcript(  # noqa: C901
    path: Path,
    *,
    idle_gap_minutes: float = 5.0,
    heavy_output_chars: int = 20000,
    high_thinking_chars: int = 2000,
    strict_privacy: bool = False,
) -> dict[str, Any]:
    """Analyze a single `transcript.jsonl` file and return structured metrics and waste signals."""
    raw_session_id = _extract_session_id(path)
    session_id = _mask_session_id(raw_session_id, strict_privacy)

    malformed_lines = 0
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError:
                malformed_lines += 1
                continue
            if not isinstance(obj, dict):
                malformed_lines += 1
                continue
            records.append(obj)

    timestamps = [dt for r in records if (dt := _parse_ts(r.get("created_at"))) is not None]
    started_dt = min(timestamps) if timestamps else None
    ended_dt = max(timestamps) if timestamps else None
    duration_s = round((ended_dt - started_dt).total_seconds(), 2) if started_dt and ended_dt else 0.0

    error_steps = sum(1 for r in records if r.get("status") == "ERROR")
    total_input = 0
    total_cache_read = 0
    total_output = 0
    total_thinking_chars = 0
    turn0_input: int | None = None
    cold_start = False

    by_model: dict[str, dict[str, Any]] = {}
    cache_miss_spikes: list[dict[str, Any]] = []
    thinking_candidates: list[dict[str, Any]] = []
    thinking_heavy_count = 0

    # Read tracking for duplicate_reads
    reads_by_path: dict[str, list[tuple[int, int | float]]] = {}
    # Serial read-only tracking
    serial_runs: list[dict[str, Any]] = []
    cur_serial_start: int | None = None
    cur_serial_end: int | None = None
    cur_serial_count = 0
    # Retry cluster tracking across consecutive model turns
    retry_clusters: list[dict[str, Any]] = []
    prev_sigs: set[tuple[str, str]] = set()
    active_retry: dict[str, Any] | None = None

    model_turn_idx = 0
    prev_model_step_pos: int | None = None
    prev_model_step_idx: int | None = None
    prev_model_name: str | None = None
    prev_model_dt: datetime | None = None

    def _flush_serial() -> None:
        nonlocal cur_serial_start, cur_serial_end, cur_serial_count
        if cur_serial_count >= 2 and cur_serial_start is not None and cur_serial_end is not None:
            serial_runs.append(
                {
                    "start_step": cur_serial_start,
                    "end_step": cur_serial_end,
                    "turn_count": cur_serial_count,
                }
            )
        cur_serial_start = None
        cur_serial_end = None
        cur_serial_count = 0

    def _flush_retry() -> None:
        nonlocal active_retry
        if active_retry is not None:
            retry_clusters.append(active_retry)
            active_retry = None

    for pos, rec in enumerate(records):
        rec_type = rec.get("type")
        if rec_type == "USER_INPUT":
            _flush_serial()
            _flush_retry()
            prev_sigs = set()
            continue

        if not _is_model_step(rec):
            continue

        step_idx = _coerce_int(rec.get("step_index"))
        if step_idx is None:
            step_idx = pos
        model_name = str(rec.get("model") or "unknown")
        in_tok = _coerce_int(rec.get("input_tokens")) or 0
        cr_tok = _coerce_int(rec.get("cache_read_tokens")) or 0
        out_tok = _coerce_int(rec.get("output_tokens")) or 0
        raw_thinking = rec.get("thinking")
        thinking_text = raw_thinking if isinstance(raw_thinking, str) else ""
        t_chars = len(thinking_text)
        cur_dt = _parse_ts(rec.get("created_at"))

        total_input += in_tok
        total_cache_read += cr_tok
        total_output += out_tok
        total_thinking_chars += t_chars

        bucket = by_model.setdefault(
            model_name,
            {
                "turns": 0,
                "input_tokens": 0,
                "cache_read_tokens": 0,
                "cache_hit_pct": None,
                "output_tokens": 0,
                "thinking_chars": 0,
            },
        )
        bucket["turns"] += 1
        bucket["input_tokens"] += in_tok
        bucket["cache_read_tokens"] += cr_tok
        bucket["output_tokens"] += out_tok
        bucket["thinking_chars"] += t_chars

        if model_turn_idx == 0:
            if cr_tok == 0:
                turn0_input = in_tok
                cold_start = True
        else:
            step_denom = in_tok + cr_tok
            step_hit = _calc_cache_hit_pct(in_tok, cr_tok)
            is_spike = (step_denom > 0 and step_hit is not None and step_hit < 60.0) or (
                in_tok >= 5000 and cr_tok == 0
            )
            if is_spike:
                intervening = records[(prev_model_step_pos + 1) : pos] if prev_model_step_pos is not None else []
                has_heavy_output = any(
                    (isinstance(s.get("content"), str) and len(s["content"]) >= heavy_output_chars)
                    or (
                        isinstance(s.get("truncated_fields"), (list, tuple))
                        and "content" in s["truncated_fields"]
                    )
                    for s in intervening
                )
                idle_gap = (
                    cur_dt is not None
                    and prev_model_dt is not None
                    and (cur_dt - prev_model_dt).total_seconds() >= idle_gap_minutes * 60.0
                )
                if prev_model_name is not None and model_name != prev_model_name:
                    cause = "model_switch"
                elif idle_gap:
                    cause = "idle_ttl_gap"
                elif has_heavy_output:
                    cause = "heavy_tool_output"
                else:
                    cause = "context_shift"

                cache_miss_spikes.append(
                    {
                        "step_index": step_idx,
                        "model": model_name,
                        "cause": cause,
                        "input_tokens": in_tok,
                        "cache_read_tokens": cr_tok,
                        "cache_hit_pct": step_hit,
                    }
                )

        raw_calls = rec.get("tool_calls")
        tool_calls = [c for c in raw_calls if isinstance(c, dict)] if isinstance(raw_calls, list) else []
        tool_names = [str(c.get("name") or "unknown") for c in tool_calls]

        if t_chars >= high_thinking_chars:
            thinking_heavy_count += 1
        if t_chars > 0:
            thinking_candidates.append(
                {
                    "step_index": step_idx,
                    "model": model_name,
                    "thinking_chars": t_chars,
                    "output_tokens": out_tok,
                    "tools": tool_names,
                }
            )

        # Duplicate read_file detector (exclude ByteOffset > 0 continuation reads)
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

        # Serial unbatched read/search turns
        if len(tool_calls) == 1 and _is_read_only_call(tool_calls[0]):
            if cur_serial_start is None:
                cur_serial_start = step_idx
            cur_serial_end = step_idx
            cur_serial_count += 1
        else:
            _flush_serial()

        # Consecutive retry clusters
        cur_sigs = {_tool_signature(c, strict_privacy=strict_privacy) for c in tool_calls}
        cur_sigs = {s for s in cur_sigs if s[1]}
        repeated = sorted(prev_sigs & cur_sigs)
        if repeated:
            sig = repeated[0]
            if active_retry is not None and active_retry["tool"] == sig[0] and active_retry["target"] == sig[1]:
                active_retry["end_step"] = step_idx
                active_retry["repeat_turns"] += 1
            else:
                _flush_retry()
                active_retry = {
                    "start_step": prev_model_step_idx if prev_model_step_idx is not None else step_idx,
                    "end_step": step_idx,
                    "tool": sig[0],
                    "target": sig[1],
                    "repeat_turns": 2,
                }
        else:
            _flush_retry()
        prev_sigs = cur_sigs

        model_turn_idx += 1
        prev_model_step_pos = pos
        prev_model_step_idx = step_idx
        prev_model_name = model_name
        prev_model_dt = cur_dt

    _flush_serial()
    _flush_retry()

    for m_stats in by_model.values():
        m_stats["cache_hit_pct"] = _calc_cache_hit_pct(m_stats["input_tokens"], m_stats["cache_read_tokens"])

    duplicate_reads: list[dict[str, Any]] = []
    for norm_path, ranges in sorted(reads_by_path.items()):
        if len(ranges) < 2:
            continue
        overlapping_indices: set[int] = set()
        for i, (s1, e1) in enumerate(ranges):
            for j in range(i + 1, len(ranges)):
                s2, e2 = ranges[j]
                if s1 <= e2 and s2 <= e1:
                    overlapping_indices.add(i)
                    overlapping_indices.add(j)
        if overlapping_indices:
            duplicate_reads.append({"path": norm_path, "count": len(overlapping_indices)})

    top_thinking = sorted(thinking_candidates, key=lambda x: x["thinking_chars"], reverse=True)[:3]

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
            "duplicate_reads": duplicate_reads,
            "serial_read_turns": serial_runs,
            "thinking_heavy": {
                "count": thinking_heavy_count,
                "top_steps": top_thinking,
            },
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
        tr = entry / ".system_generated" / "logs" / "transcript.jsonl"
        try:
            if not tr.is_file():
                continue
            st = tr.stat()
            if cutoff is not None and st.st_mtime < cutoff:
                continue
            candidates.append((st.st_mtime, tr))
        except OSError:
            unreadable += 1

    candidates.sort(key=lambda item: item[0], reverse=True)
    paths = [p for _, p in candidates]
    if limit > 0:
        paths = paths[:limit]
    return paths, unreadable


def build_report(
    sessions: list[dict[str, Any]],
    unreadable_sessions: int = 0,
) -> dict[str, Any]:
    """Assemble full aggregate + per-session JSON report payload."""
    tot_in = sum(s["summary"]["input_tokens"] for s in sessions)
    tot_cr = sum(s["summary"]["cache_read_tokens"] for s in sessions)
    tot_out = sum(s["summary"]["output_tokens"] for s in sessions)
    tot_think = sum(s["summary"]["thinking_chars"] for s in sessions)
    tot_turns = sum(s["summary"]["turns"] for s in sessions)
    tot_err = sum(s["summary"]["error_steps"] for s in sessions)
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
