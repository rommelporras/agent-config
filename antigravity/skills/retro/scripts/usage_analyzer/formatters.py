"""CSV/Markdown formatters and CLI entrypoint for usage_analyzer."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from typing import Any

from .analyzer import analyze_transcript, build_report, collect_transcripts
from .helpers import CSV_COLUMNS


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
    args = parser.parse_args(argv)
    if args.limit < 0:
        parser.error("--limit must be >= 0 (0 = unlimited)")
    return args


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
