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
            nested_dir.mkdir(parents=True)
            (tests_dir / "test_beta.py").write_text("", encoding="utf-8")
            (tests_dir / "test_alpha.py").write_text("", encoding="utf-8")
            (tests_dir / "helper.py").write_text("", encoding="utf-8")
            (nested_dir / "test_nested.py").write_text("", encoding="utf-8")
            (nested_dir / "fixtures.py").write_text("", encoding="utf-8")

            units = run_root_tests.discover_test_units(tests_dir)

            self.assertEqual([unit.name for unit in units], ["test_alpha.py", "test_beta.py", "test_subpkg/test_nested.py"])
            self.assertEqual(units[0].start_dir, tests_dir)
            self.assertEqual(units[0].top_dir, tests_dir)
            self.assertEqual(units[0].pattern, "test_alpha.py")
            self.assertEqual(units[2].start_dir, nested_dir)
            self.assertEqual(units[2].top_dir, tests_dir)
            self.assertEqual(units[2].pattern, "test_nested.py")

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


if __name__ == "__main__":
    unittest.main()
