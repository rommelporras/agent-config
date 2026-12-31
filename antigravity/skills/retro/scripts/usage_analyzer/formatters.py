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
from .parsing import CSV_COLUMNS


def format_csv(report: dict[str, Any]) -> str:
    """Render report sessions in CSV format matching the specification header."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for session in report["sessions"]:
        summary = session["summary"]
        detectors = session["detectors"]
        models = ";".join(sorted(session["by_model"].keys()))
        writer.writerow(
            [
                summary["session_id"],
                summary["started_at"] or "",
                summary["duration_s"],
                summary["turns"],
                "" if summary["turn0_input"] is None else summary["turn0_input"],
                summary["input_tokens"],
                summary["cache_read_tokens"],
                "" if summary["cache_hit_pct"] is None else summary["cache_hit_pct"],
                summary["output_tokens"],
                summary["thinking_chars"],
                summary["error_steps"],
                len(detectors["retry_clusters"]),
                len(detectors["duplicate_reads"]),
                len(detectors["serial_read_turns"]),
                models,
            ]
        )
    return buffer.getvalue()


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
        session = sessions[0]
        summary = session["summary"]
        detectors = session["detectors"]
        turn0 = "N/A" if summary["turn0_input"] is None else str(summary["turn0_input"])
        hit = "N/A" if summary["cache_hit_pct"] is None else f"{summary['cache_hit_pct']}%"
        lines.extend(
            [
                f"## Session `{summary['session_id']}`",
                f"- **Started**: `{summary['started_at'] or 'N/A'}` · **Duration**: `{summary['duration_s']}s` · **Turns**: `{summary['turns']}` · **Errors**: `{summary['error_steps']}` · **Malformed lines**: `{summary['malformed_lines']}`",
                f"- **Tokens**: Turn-0 input `{turn0}` · Input `{summary['input_tokens']}` · Cache read `{summary['cache_read_tokens']}` (**{hit}**) · Output `{summary['output_tokens']}` · Thinking `{summary['thinking_chars']}` chars",
                "",
                "### By Model",
                "| Model | Turns | Input | Cache Read | Cache Hit | Output | Thinking Chars |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for model, model_stats in sorted(session["by_model"].items()):
            model_hit = "N/A" if model_stats["cache_hit_pct"] is None else f"{model_stats['cache_hit_pct']}%"
            lines.append(
                f"| `{model}` | {model_stats['turns']} | {model_stats['input_tokens']} | {model_stats['cache_read_tokens']} | {model_hit} | {model_stats['output_tokens']} | {model_stats['thinking_chars']} |"
            )
        dup_summary = ", ".join(f"{entry['path']} x{entry['count']}" for entry in detectors["duplicate_reads"])
        lines.extend(
            [
                "",
                "### Waste Signals",
                f"- **Cold start**: `{detectors['cold_start']}`",
                f"- **Cache-miss spikes**: {len(detectors['cache_miss_spikes'])} ({', '.join(spike['cause'] for spike in detectors['cache_miss_spikes']) or 'none'})",
                f"- **Retry clusters**: {len(detectors['retry_clusters'])}",
                f"- **Duplicate reads**: {len(detectors['duplicate_reads'])}" + (f" ({dup_summary})" if dup_summary else ""),
                f"- **Serial read turns**: {len(detectors['serial_read_turns'])}",
                f"- **Thinking-heavy steps**: {detectors['thinking_heavy']['count']}",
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
    for session in sessions:
        summary = session["summary"]
        detectors = session["detectors"]
        turn0 = "N/A" if summary["turn0_input"] is None else str(summary["turn0_input"])
        hit = "N/A" if summary["cache_hit_pct"] is None else f"{summary['cache_hit_pct']}%"
        lines.append(
            f"| `{summary['session_id']}` | {summary['turns']} | {turn0} | {summary['input_tokens']} | {summary['cache_read_tokens']} | {hit} | {summary['error_steps']} | {len(detectors['cache_miss_spikes'])} | {len(detectors['duplicate_reads'])} | {len(detectors['serial_read_turns'])} |"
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
    for transcript_path in paths:
        try:
            sessions.append(
                analyze_transcript(
                    transcript_path,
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
