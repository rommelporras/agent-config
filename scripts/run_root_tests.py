#!/usr/bin/env python3
"""Run root unittest modules in parallel with per-module timing output."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TESTS_DIR = REPO_ROOT / "tests"
RAN_TESTS_PATTERN = re.compile(r"^Ran\s+(\d+)\s+tests?\s+in\s+", re.MULTILINE)


@dataclass(frozen=True)
class TestUnit:
    """One independently runnable unittest discovery unit."""

    name: str
    start_dir: Path
    top_dir: Path
    pattern: str


@dataclass(frozen=True)
class UnitResult:
    """Execution outcome and timing for one test unit."""

    unit: TestUnit
    elapsed_seconds: float
    returncode: int
    tests_run: int
    stdout: str
    stderr: str


def _has_package_chain(module_dir: Path, tests_root: Path) -> bool:
    """Match unittest discover: nested directories must be packages with __init__.py."""
    current = module_dir
    while current != tests_root:
        if not (current / "__init__.py").is_file():
            return False
        current = current.parent
    return True


def discover_test_units(tests_dir: Path) -> list[TestUnit]:
    """Discover top-level and package test modules deterministically."""
    resolved_tests_dir = tests_dir.resolve()
    units: list[TestUnit] = []
    for candidate in sorted(resolved_tests_dir.rglob("test_*.py")):
        if not candidate.is_file():
            continue
        if not _has_package_chain(candidate.parent, resolved_tests_dir):
            continue
        rel_name = candidate.relative_to(resolved_tests_dir).as_posix()
        units.append(
            TestUnit(
                name=rel_name,
                start_dir=candidate.parent,
                top_dir=resolved_tests_dir,
                pattern=candidate.name,
            )
        )
    return units


def parse_tests_run_count(stderr: str) -> int:
    """Extract the final unittest executed-test count from stderr."""
    matches = RAN_TESTS_PATTERN.findall(stderr)
    return int(matches[-1]) if matches else 0


def execute_test_unit(unit: TestUnit) -> UnitResult:
    """Run one test unit in a fresh Python subprocess."""
    command = [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        str(unit.start_dir),
        "-t",
        str(unit.top_dir),
        "-p",
        unit.pattern,
    ]
    start_time = time.monotonic()
    completed = subprocess.run(command, capture_output=True, text=True, errors="replace", check=False)
    elapsed_seconds = time.monotonic() - start_time
    return UnitResult(
        unit=unit,
        elapsed_seconds=elapsed_seconds,
        returncode=completed.returncode,
        tests_run=parse_tests_run_count(completed.stderr),
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def run_units(units: list[TestUnit], workers: int, slow_top: int) -> int:
    """Execute test units concurrently and print timing and failure summaries."""
    if workers <= 0:
        print("[ERROR] --workers must be a positive integer.", file=sys.stderr)
        return 2
    if not units:
        print("[ERROR] No test units discovered.", file=sys.stderr)
        return 1

    wall_start = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(execute_test_unit, units))
    wall_elapsed = time.monotonic() - wall_start

    total_tests = sum(result.tests_run for result in results)
    failed_results = [result for result in results if result.returncode != 0]

    for result in failed_results:
        print(f"=== FAILED: {result.unit.name} (rc={result.returncode}, {result.elapsed_seconds:.2f}s) ===", file=sys.stderr)
        if result.stdout:
            print(result.stdout, end="" if result.stdout.endswith("\n") else "\n", file=sys.stderr)
        if result.stderr:
            print(result.stderr, end="" if result.stderr.endswith("\n") else "\n", file=sys.stderr)

    print(f"Total tests run: {total_tests} across {len(results)} module(s) in {wall_elapsed:.2f}s (workers={workers})")
    if slow_top > 0:
        print(f"Slowest test modules (top {min(slow_top, len(results))}):")
        for result in sorted(results, key=lambda item: item.elapsed_seconds, reverse=True)[:slow_top]:
            status = "PASS" if result.returncode == 0 else "FAIL"
            print(f"  {result.elapsed_seconds:6.2f}s  {status}  {result.unit.name} ({result.tests_run} tests)")

    if total_tests == 0:
        print("[ERROR] Test discovery executed 0 tests.", file=sys.stderr)
        return 1
    return 1 if failed_results else 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for the parallel root test runner."""
    default_workers = min(os.cpu_count() or 4, 8)
    parser = argparse.ArgumentParser(description="Run root unittest modules in parallel with timing summary.")
    parser.add_argument(
        "--workers",
        type=int,
        default=default_workers,
        help=f"Maximum parallel worker subprocesses (default: {default_workers}).",
    )
    parser.add_argument(
        "--slow-top",
        type=int,
        default=10,
        help="Number of slowest test modules to display (default: 10).",
    )
    parser.add_argument(
        "--tests-dir",
        type=Path,
        default=DEFAULT_TESTS_DIR,
        help="Path to the root tests directory.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    if args.workers <= 0:
        print("[ERROR] --workers must be a positive integer.", file=sys.stderr)
        return 2
    if args.slow_top < 0:
        print("[ERROR] --slow-top must be zero or positive.", file=sys.stderr)
        return 2
    tests_dir: Path = args.tests_dir
    if not tests_dir.is_dir():
        print(f"[ERROR] Tests directory does not exist: {tests_dir}", file=sys.stderr)
        return 2
    units = discover_test_units(tests_dir)
    return run_units(units, workers=args.workers, slow_top=args.slow_top)


if __name__ == "__main__":
    raise SystemExit(main())
