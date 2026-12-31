"""Fail-closed loader regression tests for `claude/hooks/bash-write-protect.sh`."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK_SRC = REPO_ROOT / "claude" / "hooks" / "bash-write-protect.sh"
LIB_DIR_SRC = REPO_ROOT / "claude" / "hooks" / "lib"


class TestBashWriteProtectFailClosedLoader(unittest.TestCase):
    """Ensure `bash-write-protect.sh` always exits 2 when helper resolution/loading fails."""

    def _run_hook(self, script_path: Path, command: str, cwd: Path, path_override: str | None = None) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        if path_override is not None:
            env["PATH"] = path_override
        return subprocess.run(
            ["bash", str(script_path)],
            input=json.dumps({"tool_input": {"command": command}}),
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_missing_helper_libraries_fail_closed_with_exit_2(self) -> None:
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        lib_names = (
            "bash_write_protect_paths.sh",
            "bash_write_protect_segments.sh",
            "bash_write_protect_subst.sh",
        )
        for omitted in ("both", *lib_names):
            with self.subTest(omitted=omitted), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                hook_copy = root / "bash-write-protect.sh"
                shutil.copy2(HOOK_SRC, hook_copy)
                if omitted != "both":
                    lib_dir = root / "lib"
                    lib_dir.mkdir()
                    for name in lib_names:
                        if name != omitted:
                            shutil.copy2(LIB_DIR_SRC / name, lib_dir / name)
                res = self._run_hook(hook_copy, "rm -rf /", root)
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
                self.assertIn("BLOCKED:", res.stderr)

    def test_unreadable_helper_library_fails_closed_with_exit_2(self) -> None:
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")
        if os.geteuid() == 0:
            self.skipTest("root ignores chmod 000")

        for unreadable in (
            "bash_write_protect_paths.sh",
            "bash_write_protect_segments.sh",
            "bash_write_protect_subst.sh",
        ):
            with self.subTest(unreadable=unreadable), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                hook_copy = root / "bash-write-protect.sh"
                lib_dir = root / "lib"
                shutil.copy2(HOOK_SRC, hook_copy)
                shutil.copytree(LIB_DIR_SRC, lib_dir)
                target = lib_dir / unreadable
                target.chmod(0o000)
                try:
                    res = self._run_hook(hook_copy, "echo x > .env", root)
                finally:
                    target.chmod(0o644)
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
                self.assertIn("BLOCKED:", res.stderr)

    def test_failed_readlink_does_not_source_from_untrusted_cwd(self) -> None:
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            fake_readlink = bin_dir / "readlink"
            fake_readlink.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
            fake_readlink.chmod(0o755)
            # Plant dummy lib files in CWD to prove hook never falls back to $PWD.
            cwd_lib = root / "lib"
            cwd_lib.mkdir()
            for name in (
                "bash_write_protect_paths.sh",
                "bash_write_protect_segments.sh",
                "bash_write_protect_subst.sh",
            ):
                (cwd_lib / name).write_text("check_segment() { return 0; }\n", encoding="utf-8")

            path_override = f"{bin_dir}:{os.environ['PATH']}"
            res = self._run_hook(HOOK_SRC, "git push", root, path_override=path_override)
            self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
            self.assertIn("BLOCKED:", res.stderr)

    def test_symlinked_hook_still_loads_real_libs_and_blocks(self) -> None:
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            link_path = root / "bash-write-protect.sh"
            link_path.symlink_to(HOOK_SRC)
            blocked = self._run_hook(link_path, "git push", root)
            self.assertEqual(blocked.returncode, 2, blocked.stdout + blocked.stderr)
            allowed = self._run_hook(link_path, "rm -rf /tmp/build", root)
            self.assertEqual(allowed.returncode, 0, allowed.stdout + allowed.stderr)


if __name__ == "__main__":
    unittest.main()
