"""Unit tests for the pure-stdlib parallel root test runner."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import run_root_tests  # noqa: E402


class RunRootTestsUnitTests(unittest.TestCase):
    """Verify discovery, parallel execution, failure reporting, and CLI guards."""

    def test_discover_test_units_finds_top_level_and_nested_modules(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tests_dir = Path(temp_dir) / "tests"
            nested_dir = tests_dir / "test_subpkg"
            deep_dir = nested_dir / "deep"
            non_pkg_dir = tests_dir / "not_a_pkg"
            deep_dir.mkdir(parents=True)
            non_pkg_dir.mkdir(parents=True)
            (nested_dir / "__init__.py").write_text("", encoding="utf-8")
            (deep_dir / "__init__.py").write_text("", encoding="utf-8")
            (tests_dir / "test_beta.py").write_text("", encoding="utf-8")
            (tests_dir / "test_alpha.py").write_text("", encoding="utf-8")
            (tests_dir / "helper.py").write_text("", encoding="utf-8")
            (nested_dir / "test_nested.py").write_text("", encoding="utf-8")
            (deep_dir / "test_deep.py").write_text("", encoding="utf-8")
            (non_pkg_dir / "test_ignored.py").write_text("", encoding="utf-8")
            (nested_dir / "fixtures.py").write_text("", encoding="utf-8")

            units = run_root_tests.discover_test_units(tests_dir)

            self.assertEqual(
                [unit.name for unit in units],
                ["test_alpha.py", "test_beta.py", "test_subpkg/deep/test_deep.py", "test_subpkg/test_nested.py"],
            )
            self.assertEqual(units[0].start_dir, tests_dir)
            self.assertEqual(units[0].top_dir, tests_dir)
            self.assertEqual(units[0].pattern, "test_alpha.py")
            self.assertEqual(units[3].start_dir, nested_dir)
            self.assertEqual(units[3].top_dir, tests_dir)
            self.assertEqual(units[3].pattern, "test_nested.py")

    def test_run_units_passing_suite_reports_counts_and_timings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tests_dir = Path(temp_dir) / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_ok.py").write_text(
                "import unittest\n\nclass OkTest(unittest.TestCase):\n    def test_pass(self):\n        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            units = run_root_tests.discover_test_units(tests_dir)
            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                exit_code = run_root_tests.run_units(units, workers=2, slow_top=5)

            output = stdout_buf.getvalue()
            self.assertEqual(exit_code, 0)
            self.assertIn("Total tests run: 1", output)
            self.assertIn("test_ok.py", output)
            self.assertIn("Slowest test modules", output)

    def test_run_units_failing_suite_returns_nonzero_and_surfaces_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tests_dir = Path(temp_dir) / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_ok.py").write_text(
                "import unittest\n\nclass OkTest(unittest.TestCase):\n    def test_pass(self):\n        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            (tests_dir / "test_fail.py").write_text(
                "import unittest\n\nclass FailTest(unittest.TestCase):\n    def test_boom(self):\n        self.fail('synthetic boom')\n",
                encoding="utf-8",
            )
            units = run_root_tests.discover_test_units(tests_dir)
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                exit_code = run_root_tests.run_units(units, workers=2, slow_top=5)

            combined_out = stdout_buf.getvalue()
            combined_err = stderr_buf.getvalue()
            self.assertNotEqual(exit_code, 0)
            self.assertIn("synthetic boom", combined_err)
            self.assertIn("test_fail.py", combined_err)
            self.assertIn("Slowest test modules", combined_out)

    def test_cli_rejects_non_positive_workers(self) -> None:
        stderr_buf = io.StringIO()
        with redirect_stderr(stderr_buf):
            exit_code = run_root_tests.main(["--workers", "0"])
        self.assertNotEqual(exit_code, 0)
        self.assertIn("--workers", stderr_buf.getvalue())

    def test_cli_and_empty_and_zero_test_guards(self) -> None:
        self.assertEqual(run_root_tests.parse_tests_run_count("Ran 5 tests in 0.1s\nRan 2 tests in 0.2s\n"), 2)
        self.assertEqual(run_root_tests.parse_tests_run_count("no summary"), 0)

        stderr_buf = io.StringIO()
        with redirect_stderr(stderr_buf):
            self.assertEqual(run_root_tests.main(["--slow-top", "-1"]), 2)

        with tempfile.TemporaryDirectory() as temp_dir:
            missing_dir = Path(temp_dir) / "does-not-exist"
            with redirect_stderr(io.StringIO()):
                self.assertEqual(run_root_tests.main(["--tests-dir", str(missing_dir)]), 2)

            empty_dir = Path(temp_dir) / "empty"
            empty_dir.mkdir()
            with redirect_stderr(io.StringIO()):
                self.assertEqual(run_root_tests.run_units([], workers=1, slow_top=1), 1)

            (empty_dir / "test_empty.py").write_text("# no tests\n", encoding="utf-8")
            stdout_buf = io.StringIO()
            stderr_zero = io.StringIO()
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_zero):
                exit_code = run_root_tests.run_units(run_root_tests.discover_test_units(empty_dir), workers=1, slow_top=1)
            self.assertEqual(exit_code, 1)
            self.assertIn("0 tests", stderr_zero.getvalue())


if __name__ == "__main__":
    unittest.main()
