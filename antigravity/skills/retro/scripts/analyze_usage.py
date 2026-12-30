#!/usr/bin/env python3
"""Offline usage, cache-hit, and waste-pattern analyzer for Antigravity CLI transcripts."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
from datetime import datetime, timedelta, UTC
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


def _unwrap_scalar(val: Any) -> Any:
    """Decode JSON-encoded scalar strings emitted by compact `transcript.jsonl`."""
    if not isinstance(val, str):
        return val
    stripped = val.strip()
    if not stripped:
        return val
    if stripped[0] in ('"', "-", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9") or stripped in (
        "true",
        "false",
        "null",
    ):
        try:
            decoded = json.loads(stripped)
        except json.JSONDecodeError:
            return val
        if isinstance(decoded, (str, int, float, bool)):
            return decoded
    return val


def unwrap_args(raw_args: Any) -> dict[str, Any]:
    """Normalize tool call `args` dictionary across compact and full transcript formats."""
    if not isinstance(raw_args, dict):
        return {}
    return {str(k): _unwrap_scalar(v) for k, v in raw_args.items()}


def _coerce_int(val: Any) -> int | None:
    """Safely coerce numeric or numeric-string line bounds to int while rejecting booleans."""
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, float) and val.is_integer():
        return int(val)
    if isinstance(val, str):
        s = val.strip()
        if s.lstrip("-").isdigit():
            try:
                return int(s)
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
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _extract_session_id(path: Path) -> str:
    """Derive conversation/session ID from standard brain layout or direct file paths."""
    resolved = path.resolve()
    if resolved.parent.name == "logs" and len(resolved.parents) >= 3 and resolved.parents[1].name == ".system_generated":
        return resolved.parents[2].name
    if resolved.stem in ("transcript", "transcript_full") and resolved.parent.name:
        return resolved.parent.name
    return resolved.stem


def _is_model_step(rec: dict[str, Any]) -> bool:
    """Return True when a transcript record represents a model turn rather than a tool result."""
    rec_type = rec.get("type")
    if rec_type == "PLANNER_RESPONSE":
        return True
    if rec_type in ("GENERIC", "USER_INPUT", "SYSTEM_MESSAGE"):
        return False
    return "model" in rec or "input_tokens" in rec or "cache_read_tokens" in rec


def _calc_cache_hit_pct(input_tokens: int, cache_read_tokens: int) -> float | None:
    """Compute cache hit percentage rounded to 2 decimals, or None when denominator is zero."""
    denom = input_tokens + cache_read_tokens
    if denom <= 0:
        return None
    return round((cache_read_tokens / denom) * 100.0, 2)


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
        return bool(_READ_ONLY_CMD_RE.match(cmd))
    return False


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
        overlaps = False
        for i, (s1, e1) in enumerate(ranges):
            for s2, e2 in ranges[i + 1 :]:
                if s1 <= e2 and s2 <= e1:
                    overlaps = True
                    break
            if overlaps:
                break
        if overlaps:
            duplicate_reads.append({"path": norm_path, "count": len(ranges)})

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


def format_csv(report: dict[str, Any]) -> str:
    """Render report sessions in CSV format matching the specification header."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for sess in report["sessions"]:
        s = sess["summary"]
        d = sess["detectors"]
        models = ";".join(sorted(sess["by_model"].keys()))
        writer.writerow(
            [
                s["session_id"],
                s["started_at"] or "",
                s["duration_s"],
                s["turns"],
                "" if s["turn0_input"] is None else s["turn0_input"],
                s["input_tokens"],
                s["cache_read_tokens"],
                "" if s["cache_hit_pct"] is None else s["cache_hit_pct"],
                s["output_tokens"],
                s["thinking_chars"],
                s["error_steps"],
                len(d["retry_clusters"]),
                len(d["duplicate_reads"]),
                len(d["serial_read_turns"]),
                models,
            ]
        )
    return buf.getvalue()


def format_markdown(report: dict[str, Any]) -> str:
    """Render a concise Markdown summary (single-session deep dive or multi-session table)."""
    agg = report["aggregates"]
    sessions = report["sessions"]
    lines: list[str] = ["# Antigravity Usage & Cache Telemetry Report", ""]
    if agg["unreadable_sessions"]:
        lines.append(f"- **Skipped unreadable sessions**: {agg['unreadable_sessions']}")
    if not sessions:
        lines.append("No matching transcripts found.")
        return "\n".join(lines) + "\n"

    if len(sessions) == 1:
        sess = sessions[0]
        s = sess["summary"]
        d = sess["detectors"]
        t0 = "N/A" if s["turn0_input"] is None else str(s["turn0_input"])
        hit = "N/A" if s["cache_hit_pct"] is None else f"{s['cache_hit_pct']}%"
        lines.extend(
            [
                f"## Session `{s['session_id']}`",
                f"- **Started**: `{s['started_at'] or 'N/A'}` · **Duration**: `{s['duration_s']}s` · **Turns**: `{s['turns']}` · **Errors**: `{s['error_steps']}` · **Malformed lines**: `{s['malformed_lines']}`",
                f"- **Tokens**: Turn-0 input `{t0}` · Input `{s['input_tokens']}` · Cache read `{s['cache_read_tokens']}` (**{hit}**) · Output `{s['output_tokens']}` · Thinking `{s['thinking_chars']}` chars",
                "",
                "### By Model",
                "| Model | Turns | Input | Cache Read | Cache Hit | Output | Thinking Chars |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for model, ms in sorted(sess["by_model"].items()):
            mhit = "N/A" if ms["cache_hit_pct"] is None else f"{ms['cache_hit_pct']}%"
            lines.append(
                f"| `{model}` | {ms['turns']} | {ms['input_tokens']} | {ms['cache_read_tokens']} | {mhit} | {ms['output_tokens']} | {ms['thinking_chars']} |"
            )
        dup_summary = ", ".join(f"{r['path']} x{r['count']}" for r in d["duplicate_reads"])
        lines.extend(
            [
                "",
                "### Waste Signals",
                f"- **Cold start**: `{d['cold_start']}`",
                f"- **Cache-miss spikes**: {len(d['cache_miss_spikes'])} ({', '.join(sp['cause'] for sp in d['cache_miss_spikes']) or 'none'})",
                f"- **Retry clusters**: {len(d['retry_clusters'])}",
                f"- **Duplicate reads**: {len(d['duplicate_reads'])}" + (f" ({dup_summary})" if dup_summary else ""),
                f"- **Serial read turns**: {len(d['serial_read_turns'])}",
                f"- **Thinking-heavy steps**: {d['thinking_heavy']['count']}",
            ]
        )
        return "\n".join(lines) + "\n"

    agg_hit = "N/A" if agg["cache_hit_pct"] is None else f"{agg['cache_hit_pct']}%"
    lines.extend(
        [
            f"**Sessions**: {agg['session_count']} · **Turns**: {agg['turns']} · **Input**: {agg['input_tokens']} · **Cache Read**: {agg['cache_read_tokens']} (**{agg_hit}**) · **Output**: {agg['output_tokens']} · **Errors**: {agg['error_steps']}",
            "",
            "| Session | Turns | Turn-0 | Input | Cache Read | Hit % | Errors | Spikes | Dup Reads | Serial |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for sess in sessions:
        s = sess["summary"]
        d = sess["detectors"]
        t0 = "N/A" if s["turn0_input"] is None else str(s["turn0_input"])
        hit = "N/A" if s["cache_hit_pct"] is None else f"{s['cache_hit_pct']}%"
        lines.append(
            f"| `{s['session_id']}` | {s['turns']} | {t0} | {s['input_tokens']} | {s['cache_read_tokens']} | {hit} | {s['error_steps']} | {len(d['cache_miss_spikes'])} | {len(d['duplicate_reads'])} | {len(d['serial_read_turns'])} |"
        )
    return "\n".join(lines) + "\n"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze Antigravity CLI transcript usage and cache efficiency.")
    parser.add_argument("--transcript", type=Path, help="Analyze a single transcript.jsonl file.")
    parser.add_argument(
        "--brain-dir",
        type=Path,
        default=Path.home() / ".gemini" / "antigravity-cli" / "brain",
        help="Root brain directory (default: ~/.gemini/antigravity-cli/brain).",
    )
    parser.add_argument("--days", type=int, default=None, help="Include sessions modified within the last N days.")
    parser.add_argument("--limit", type=int, default=20, help="Max recent sessions in multi-session mode (0 = unlimited).")
    parser.add_argument("--format", choices=("markdown", "json", "csv"), default="markdown", help="Output format.")
    parser.add_argument("--idle-gap-minutes", type=float, default=5.0, help="Idle gap threshold in minutes.")
    parser.add_argument("--heavy-output-chars", type=int, default=20000, help="Preceding tool output threshold.")
    parser.add_argument("--high-thinking-chars", type=int, default=2000, help="Thinking length threshold.")
    parser.add_argument("--strict-privacy", action="store_true", help="Hash session IDs and mask project directory names.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for transcript usage analysis."""
    args = _parse_args(argv)
    unreadable = 0
    if args.transcript:
        try:
            is_file = args.transcript.is_file()
        except OSError:
            is_file = False
        if not is_file:
            sys.stderr.write(f"Transcript file not found or unreadable: {args.transcript}\n")
            return 1
        paths = [args.transcript]
    else:
        paths, unreadable = collect_transcripts(args.brain_dir, days=args.days, limit=args.limit)

    sessions: list[dict[str, Any]] = []
    for p in paths:
        try:
            sessions.append(
                analyze_transcript(
                    p,
                    idle_gap_minutes=args.idle_gap_minutes,
                    heavy_output_chars=args.heavy_output_chars,
                    high_thinking_chars=args.high_thinking_chars,
                    strict_privacy=args.strict_privacy,
                )
            )
        except OSError:
            unreadable += 1

    report = build_report(sessions, unreadable_sessions=unreadable)
    if args.format == "json":
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    elif args.format == "csv":
        sys.stdout.write(format_csv(report))
    else:
        sys.stdout.write(format_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
