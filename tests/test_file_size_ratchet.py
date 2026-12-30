"""Pure-stdlib file-size ratchet preventing new monoliths and legacy file growth."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_SCRIPT_LINES = 450

# Exact post-ruff line counts for tracked scripts/tests still above MAX_SCRIPT_LINES.
# Tighten or remove entries as each file is refactored below MAX_SCRIPT_LINES.
LEGACY_LINE_CEILINGS: dict[str, int] = {
    "antigravity/tests/test_suite.py": 2358,
    "setup.sh": 1650,
    "claude/hooks/bash-write-protect.sh": 905,
    "tests/test_brain_sweep/test_outbox_and_quarantine.py": 761,
    "antigravity/skills/retro/scripts/analyze_usage.py": 735,
    "tests/test_brain_sweep/test_publish_and_dedup.py": 715,
    "tests/test_codex_setup.py": 659,
    "antigravity/setup.sh": 598,
    "tests/test_brain_sweep/test_detectors_and_scan.py": 580,
    "tests/test_brain_sweep/test_sanitizer_and_schema.py": 480,
    ".agents/skills/learn-brain-sweep/scripts/brain_sweep/github_publish.py": 468,
}


def collect_tracked_script_line_counts(repo_root: Path) -> dict[str, int]:
    """Return line counts for all tracked Python and shell scripts in `repo_root`."""
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "*.py", "*.sh"],
        cwd=repo_root,
        text=False,
    )
    line_counts: dict[str, int] = {}
    for raw_path in output.split(b"\0"):
        if not raw_path:
            continue
        rel_path = raw_path.decode("utf-8")
        full_path = repo_root / rel_path
        line_counts[rel_path] = len(full_path.read_text(encoding="utf-8").splitlines())
    return line_counts


def check_line_counts(
    file_line_counts: dict[str, int],
    ceilings: dict[str, int],
    max_lines: int = MAX_SCRIPT_LINES,
) -> list[str]:
    """Validate script sizes against `max_lines` and legacy per-file `ceilings`."""
    violations: list[str] = []
    for rel_path, count in sorted(file_line_counts.items()):
        ceiling = ceilings.get(rel_path)
        if ceiling is None:
            if count > max_lines:
                violations.append(
                    f"{rel_path}: {count} lines exceeds max {max_lines}; split into cohesive modules"
                )
        elif count > ceiling:
            violations.append(
                f"{rel_path}: {count} lines grew past legacy ceiling {ceiling}; split before adding more"
            )

    for rel_path in sorted(ceilings):
        count = file_line_counts.get(rel_path)
        if count is None:
            violations.append(f"{rel_path}: missing from tracked files; remove stale LEGACY_LINE_CEILINGS entry")
        elif count <= max_lines:
            violations.append(
                f"{rel_path}: shrunk to {count} lines (<= {max_lines}); remove from LEGACY_LINE_CEILINGS"
            )
    return violations


class FileSizeRatchetTests(unittest.TestCase):
    """Enforce modular script boundaries across tracked `.py` and `.sh` files."""

    def test_tracked_scripts_and_tests_respect_file_size_ratchet(self) -> None:
        counts = collect_tracked_script_line_counts(REPO_ROOT)
        self.assertGreater(len(counts), 0)
        self.assertEqual(check_line_counts(counts, LEGACY_LINE_CEILINGS), [])

    def test_ratchet_rejects_new_monolith_legacy_growth_and_stale_ceilings(self) -> None:
        sample_ceilings = {"legacy_big.py": 600, "legacy_shrunk.py": 500, "legacy_deleted.py": 550}
        sample_counts = {
            "new_small.py": 120,
            "new_monolith.py": 451,
            "legacy_big.py": 601,
            "legacy_shrunk.py": 450,
        }
        violations = check_line_counts(sample_counts, sample_ceilings, max_lines=450)
        self.assertEqual(len(violations), 4)
        self.assertTrue(any("new_monolith.py: 451 lines exceeds max 450" in item for item in violations))
        self.assertTrue(any("legacy_big.py: 601 lines grew past legacy ceiling 600" in item for item in violations))
        self.assertTrue(any("legacy_shrunk.py: shrunk to 450 lines" in item for item in violations))
        self.assertTrue(any("legacy_deleted.py: missing from tracked files" in item for item in violations))


if __name__ == "__main__":
    unittest.main()
