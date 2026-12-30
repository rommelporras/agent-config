"""CLI parser and entrypoint for learn-brain-sweep."""

from __future__ import annotations

import argparse
from pathlib import Path

from .publisher import run_publish
from .scanner import run_scan


def _parse_optional_path(raw_value: str) -> Path | None:
    """Convert non-empty CLI path strings to Path and treat blank strings as unset (None)."""
    stripped = raw_value.strip()
    return Path(stripped) if stripped else None


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser with `scan` and `publish` subcommands."""
    parser = argparse.ArgumentParser(description="Cross-surface transcript sweep and publisher for learn-brain-sweep.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="Run read-only Stage 1 transcript scan.")
    scan_parser.add_argument("--brain-dir", type=Path, action="append", help="Explicit absolute brain directory (repeatable).")
    scan_parser.add_argument("--state-dir", type=Path, help="Override state directory path.")
    scan_parser.add_argument("--repo-root", type=_parse_optional_path, help="Override agent-config repository root path.")
    scan_parser.add_argument("--days", type=int, default=30, help="Rolling window in days (default: 30).")
    scan_parser.add_argument("--min-age-minutes", type=int, default=15, help="Skip active sessions modified within N minutes.")
    scan_parser.add_argument("--max-flagged-sessions", type=int, default=10, help="Max flagged sessions passed to Stage 2.")

    publish_parser = subparsers.add_parser("publish", help="Validate, sanitize, and publish staged proposals.")
    publish_parser.add_argument("--proposals-file", type=Path, required=True, help="Path to staged-proposals.json.")
    publish_parser.add_argument("--state-dir", type=Path, help="Override state directory path.")
    publish_parser.add_argument("--repo-root", type=_parse_optional_path, help="Override agent-config repository root path.")
    publish_parser.add_argument("--publish-mode", choices=("local", "github-issue"), default="local", help="Publishing target.")
    publish_parser.add_argument("--issue-repo", type=str, help="Target <owner>/<repo> for github-issue mode.")
    publish_parser.add_argument("--allow-public-repo", action="store_true", help="Allow publishing to a public repository.")
    publish_parser.add_argument(
        "--confirm-empty-blocklist",
        action="store_true",
        help="Confirm public publish with empty .local/privacy-blocklist.txt.",
    )
    publish_parser.add_argument("--label", type=str, default="enhancement", help="Existing label for created Issues.")
    publish_parser.add_argument("--max-issues-per-sweep", type=int, default=3, help="Max new Issues created per sweep.")
    publish_parser.add_argument("--max-open-issues", type=int, default=10, help="Pause new Issues when >= N audit Issues are open.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "scan":
        return run_scan(args)
    if args.command == "publish":
        return run_publish(args)
    parser.error(f"Unknown command: {args.command}")
    return 2
