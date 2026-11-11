#!/usr/bin/env python3
"""
Antigravity Standalone Configuration E2E Test Runner Harness.
Executes multi-tier test suites (Tiers 1-5) and supports filtering by
tier, milestone, or feature with ANSI colored output and JSON reporting.
"""

import sys
import os
import argparse
import unittest
import json
import time
from pathlib import Path

# Add current directory to sys.path
sys.path.insert(0, str(Path(__file__).parent))

# Import test suites
import test_tier1_features
import test_tier2_boundaries
import test_tier3_interactions
import test_tier4_workloads
import test_tier5_adversarial

# ANSI Colors
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"

MILESTONE_FEATURE_MAP = {
    "M1": [1, 2],
    "M2": [3, 4, 5],
    "M3": [6, 7],
    "M4": [8, 9, 10, 11],
    "M5": [12, 13],
    "M6": [14, 15]
}


class ColoredTestResult(unittest.TextTestResult):
    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self.successes = []
        self.verbosity = verbosity

    def addSuccess(self, test):
        super().addSuccess(test)
        self.successes.append(test)
        if self.verbosity > 1:
            self.stream.write(f"  {GREEN}PASS{RESET} {test.id()}\n")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        if self.verbosity > 1:
            self.stream.write(f"  {RED}FAIL{RESET} {test.id()}\n")

    def addError(self, test, err):
        super().addError(test, err)
        if self.verbosity > 1:
            self.stream.write(f"  {RED}ERROR{RESET} {test.id()}\n")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        if self.verbosity > 1:
            self.stream.write(f"  {YELLOW}SKIP{RESET} {test.id()} ({reason})\n")


def filter_tests_by_criteria(suite, tier=None, milestone=None, feature=None):
    """
    Recursively filters a unittest.TestSuite by tier, milestone, or feature criteria.
    """
    filtered = unittest.TestSuite()
    target_features = set()
    if milestone and milestone.upper() != "ALL":
        target_features.update(MILESTONE_FEATURE_MAP.get(milestone.upper(), []))
    if feature and feature.upper() != "ALL":
        try:
            target_features.add(int(feature))
        except ValueError:
            pass

    for item in suite:
        if isinstance(item, unittest.TestSuite):
            sub = filter_tests_by_criteria(item, tier, milestone, feature)
            if sub.countTestCases() > 0:
                filtered.addTest(sub)
        elif isinstance(item, unittest.TestCase):
            test_id = item.id()
            keep = True

            # Feature filter check
            if target_features:
                matched_feat = False
                for feat in target_features:
                    feat_token = f"_f{feat}_"
                    if feat_token in test_id:
                        matched_feat = True
                        break
                if not matched_feat:
                    keep = False

            if keep:
                filtered.addTest(item)
    return filtered


def build_suite_for_tier(tier_key: str):
    suite = unittest.TestSuite()
    loader = unittest.TestLoader()

    if tier_key in ["1", "all"]:
        suite.addTest(loader.loadTestsFromModule(test_tier1_features))
    if tier_key in ["2", "all"]:
        suite.addTest(loader.loadTestsFromModule(test_tier2_boundaries))
    if tier_key in ["3", "all"]:
        suite.addTest(loader.loadTestsFromModule(test_tier3_interactions))
    if tier_key in ["4", "all"]:
        suite.addTest(loader.loadTestsFromModule(test_tier4_workloads))
    if tier_key in ["5", "all"]:
        suite.addTest(loader.loadTestsFromModule(test_tier5_adversarial))
    return suite


def main():
    parser = argparse.ArgumentParser(
        description="E2E Test Runner for Antigravity CLI Standalone Configuration",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--tier", default="all", choices=["1", "2", "3", "4", "5", "all"],
                        help="Select test tier (1: Features, 2: Boundaries, 3: Interactions, 4: Workloads, 5: Adversarial, all: All)")
    parser.add_argument("--milestone", default="all", choices=["M1", "M2", "M3", "M4", "M5", "M6", "all"],
                        help="Filter tests by milestone")
    parser.add_argument("--feature", default="all",
                        help="Filter tests by feature number (1-15)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Enable verbose test-by-test output")
    parser.add_argument("--json", action="store_true",
                        help="Output JSON summary report")
    parser.add_argument("--failfast", action="store_true",
                        help="Stop execution immediately on first failure")

    args = parser.parse_args()

    print(f"\n{BOLD}{CYAN}======================================================================{RESET}")
    print(f"{BOLD}{CYAN}   ANTIGRAVITY STANDALONE CONFIGURATION — E2E TEST RUNNER HARNESS    {RESET}")
    print(f"{BOLD}{CYAN}======================================================================{RESET}")
    print(f"Target Root: {os.environ.get('ANTIGRAVITY_CONFIG_ROOT', str(Path(__file__).resolve().parents[2]))}")
    print(f"Filter: Tier={args.tier}, Milestone={args.milestone}, Feature={args.feature}\n")

    # Build suite
    tier_suites = {}
    tiers_to_run = ["1", "2", "3", "4", "5"] if args.tier == "all" else [args.tier]

    total_run = 0
    total_passed = 0
    total_failed = 0
    total_errors = 0
    tier_reports = {}

    start_time = time.time()

    for t in tiers_to_run:
        suite = build_suite_for_tier(t)
        suite = filter_tests_by_criteria(suite, tier=t, milestone=args.milestone, feature=args.feature)
        count = suite.countTestCases()
        if count == 0:
            continue

        print(f"{BOLD}{BLUE}--- Running Tier {t} ({count} tests) ---{RESET}")
        runner = unittest.TextTestRunner(
            resultclass=ColoredTestResult,
            verbosity=2 if args.verbose else 1,
            failfast=args.failfast
        )
        res = runner.run(suite)

        passed = len(res.successes)
        failed = len(res.failures)
        errors = len(res.errors)

        total_run += res.testsRun
        total_passed += passed
        total_failed += failed
        total_errors += errors

        tier_reports[f"Tier {t}"] = {
            "run": res.testsRun,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "failures": [test.id() for test, _ in res.failures],
            "error_details": [test.id() for test, _ in res.errors]
        }
        print()

    elapsed = time.time() - start_time

    # Summary table
    print(f"{BOLD}{CYAN}======================================================================{RESET}")
    print(f"{BOLD}{CYAN}                         E2E TEST SUMMARY                             {RESET}")
    print(f"{BOLD}{CYAN}======================================================================{RESET}")
    print(f"{"Tier":<15} | {"Run":<8} | {"Passed":<8} | {"Failed":<8} | {"Errors":<8}")
    print("-" * 55)
    for tier_name, report in tier_reports.items():
        pass_color = GREEN if report["passed"] == report["run"] and report["run"] > 0 else RED if report["failed"] > 0 else RESET
        print(f"{tier_name:<15} | {report['run']:<8} | {pass_color}{report['passed']:<8}{RESET} | {report['failed']:<8} | {report['errors']:<8}")
    print("-" * 55)
    total_color = GREEN if (total_failed == 0 and total_errors == 0 and total_run > 0) else RED
    print(f"{BOLD}TOTALS{RESET}          | {total_run:<8} | {total_color}{total_passed:<8}{RESET} | {total_failed:<8} | {total_errors:<8}")
    print(f"Time Elapsed: {elapsed:.2f} seconds\n")

    if args.json:
        report_data = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "total_run": total_run,
            "total_passed": total_passed,
            "total_failed": total_failed,
            "total_errors": total_errors,
            "elapsed_seconds": elapsed,
            "tiers": tier_reports
        }
        print("JSON Summary Report:")
        print(json.dumps(report_data, indent=2))

    if total_failed > 0 or total_errors > 0:
        print(f"{RED}{BOLD}[FAILURE] Some test cases did not pass.{RESET}")
        sys.exit(1)
    elif total_run == 0:
        print(f"{YELLOW}{BOLD}[WARNING] No test cases matched the selected criteria.{RESET}")
        sys.exit(0)
    else:
        print(f"{GREEN}{BOLD}[SUCCESS] 100% of executed tests passed successfully!{RESET}")
        sys.exit(0)


if __name__ == "__main__":
    main()
