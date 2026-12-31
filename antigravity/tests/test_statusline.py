"""Live behavioral tests for Antigravity ANSI statusline.sh rendering and telemetry."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

from schemas import PROJECT_ROOT


class TestLiveStatusline(unittest.TestCase):
    """Execute statusline.sh directly across git, home-boundary, cache, and quota cases."""

    def test_statusline_rendering_git_omission_home_boundary_and_fallbacks(self) -> None:
        script = str(PROJECT_ROOT / "statusline" / "statusline.sh")
        fake_home = "/home/testuser"
        env = {**os.environ, "HOME": fake_home}

        # With active git branch and subagents
        payload = json.dumps(
            {
                "model": "Orchestrator (Neon)",
                "cwd": "/tmp",
                "vcs": {"branch": "feat/x"},
                "context_window": {"used_percentage": 12.5},
                "subagents": [{"name": "research"}, {"name": "code-auditor"}],
            }
        )
        res = subprocess.run([script], input=payload, env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Orchestrator (Neon)", res.stdout)
        self.assertIn("git:", res.stdout)
        self.assertIn("feat/x", res.stdout)
        self.assertIn("12.5%", res.stdout)
        self.assertIn("agents:2", res.stdout)

        # Outside git repos (absent, empty, or null branch): omit git segment completely
        for vcs_val in (None, {}, {"branch": ""}, {"branch": None}):
            data: dict[str, Any] = {"model": "Orchestrator (Neon)", "cwd": "/tmp"}
            if vcs_val is not None:
                data["vcs"] = vcs_val
            out = subprocess.run([script], input=json.dumps(data), env=env, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotIn("git:", out.stdout)

        # Exact $HOME boundary checks (must not corrupt sibling $HOME-backup prefix)
        ansi_re = re.compile(r"\x1b\[[0-9;]*m")
        home_exact = subprocess.run([script], input=json.dumps({"cwd": fake_home}), env=env, capture_output=True, text=True)
        self.assertEqual(home_exact.returncode, 0, home_exact.stderr)
        self.assertIn(" | ~ | ", ansi_re.sub("", home_exact.stdout))

        home_sub = subprocess.run([script], input=json.dumps({"cwd": f"{fake_home}/sub"}), env=env, capture_output=True, text=True)
        self.assertEqual(home_sub.returncode, 0, home_sub.stderr)
        self.assertIn("~/sub", ansi_re.sub("", home_sub.stdout))

        home_sibling = subprocess.run(
            [script], input=json.dumps({"cwd": f"{fake_home}-backup"}), env=env, capture_output=True, text=True
        )
        self.assertEqual(home_sibling.returncode, 0, home_sibling.stderr)
        clean_sibling = ansi_re.sub("", home_sibling.stdout)
        self.assertIn(f"{fake_home}-backup", clean_sibling)
        self.assertNotIn("~-backup", clean_sibling)

        # Unexpected field types & non-numeric percentage must not corrupt output or double 0.0
        bad_types = subprocess.run(
            [script],
            input=json.dumps(
                {
                    "model": "MyModel",
                    "cwd": "/tmp",
                    "vcs": "bad",
                    "context_window": {"used_percentage": "abc"},
                    "subagents": "bad",
                }
            ),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(bad_types.returncode, 0, bad_types.stderr)
        clean_bad = ansi_re.sub("", bad_types.stdout)
        self.assertIn("MyModel", clean_bad)
        self.assertNotIn("git:", clean_bad)
        self.assertIn("ctx:0.0%", clean_bad)
        self.assertNotIn("0.00.0%", clean_bad)

        # Fallbacks for empty, {}, and malformed payloads
        for bad_input in ("", "{}", "{not json"):
            fb = subprocess.run([script], input=bad_input, env=env, capture_output=True, text=True)
            self.assertEqual(fb.returncode, 0, fb.stderr)
            clean_fb = ansi_re.sub("", fb.stdout)
            self.assertIn("Orchestrator (Neon)", clean_fb)
            self.assertNotIn("git:", clean_fb)
            self.assertIn("ctx:0.0%", clean_fb)

    def test_statusline_cache_and_quota_telemetry(self) -> None:
        script = str(PROJECT_ROOT / "statusline" / "statusline.sh")
        env = {**os.environ, "HOME": "/home/testuser"}
        ansi_re = re.compile(r"\x1b\[[0-9;]*m")

        # 1. Cache hit %: omitted omitzero keys (0% red, 70% yellow, 100% green)
        cases = [
            ({"input_tokens": 1000}, "cache:0%", "\x1b[0;31mcache:0%\x1b[0m"),
            ({"cache_read_input_tokens": 700, "input_tokens": 300}, "cache:70%", "\x1b[0;33mcache:70%\x1b[0m"),
            ({"cache_read_input_tokens": 5000}, "cache:100%", "\x1b[0;32mcache:100%\x1b[0m"),
        ]
        for usage, plain_expect, colored_expect in cases:
            payload = json.dumps({"model": "M", "cwd": "/tmp", "context_window": {"used_percentage": 10, "current_usage": usage}})
            res = subprocess.run([script], input=payload, env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("\\033", res.stdout)
            self.assertIn(colored_expect, res.stdout)
            self.assertIn(plain_expect, ansi_re.sub("", res.stdout))

        # Zero-denominator, empty, missing, or invalid current_usage must omit cache:
        for bad_usage in (None, {}, {"input_tokens": 0, "cache_read_input_tokens": 0}, {"input_tokens": True}, {"input_tokens": -5}, {"input_tokens": "100"}):
            cw: dict[str, Any] = {"used_percentage": 10}
            if bad_usage is not None:
                cw["current_usage"] = bad_usage
            res = subprocess.run([script], input=json.dumps({"cwd": "/tmp", "context_window": cw}), env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("cache:", ansi_re.sub("", res.stdout))

        # 2. Quota %: flat .quota, keyed map .quota, and .quotas array (taking minimum)
        quota_cases: list[tuple[dict[str, Any], str]] = [
            ({"quota": {"remaining_fraction": 0.65}}, "\x1b[0;32mquota:65%\x1b[0m"),
            ({"quota": {"a": {"remaining_fraction": 0.8}, "b": {"remaining_fraction": 0.35}}}, "\x1b[0;33mquota:35%\x1b[0m"),
            ({"quotas": [{"remaining_fraction": 0.9}, {"remaining_fraction": 0.12}]}, "\x1b[0;31mquota:12%\x1b[0m"),
        ]
        for extra, colored_expect in quota_cases:
            quota_payload: dict[str, Any] = {"model": "M", "cwd": "/tmp", "context_window": {"used_percentage": 5}, **extra}
            res = subprocess.run([script], input=json.dumps(quota_payload), env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("\\033", res.stdout)
            self.assertIn(colored_expect, res.stdout)

        # Out-of-range or malformed quota values must omit quota:
        for bad_quota in ({"quota": {"remaining_fraction": 1.5}}, {"quota": {"remaining_fraction": -0.1}}, {"quotas": [{"remaining_fraction": "0.5"}, {"remaining_fraction": True}]}):
            res = subprocess.run([script], input=json.dumps({"cwd": "/tmp", **bad_quota}), env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("quota:", ansi_re.sub("", res.stdout))

        # 3. Segment ordering + jq-absent fallback
        ordered_payload = json.dumps(
            {
                "model": "Orchestrator (Neon)",
                "cwd": "/tmp",
                "vcs": {"branch": "main"},
                "context_window": {"used_percentage": 20, "current_usage": {"cache_read_input_tokens": 900, "input_tokens": 100}},
                "quota": {"remaining_fraction": 0.75},
                "subagents": [{"name": "research"}],
            }
        )
        res = subprocess.run([script], input=ordered_payload, env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        clean_ord = ansi_re.sub("", res.stdout).strip()
        self.assertEqual(clean_ord, "[AGY] Orchestrator (Neon) | /tmp | git:main | ctx:20.0% | cache:90% | quota:75% | agents:1")

        with tempfile.TemporaryDirectory() as no_jq_bin:
            for tool in ("cat", "printf", "bash"):
                found = shutil.which(tool)
                if found:
                    (Path(no_jq_bin) / tool).symlink_to(found)
            no_jq_env = {"HOME": "/home/testuser", "PATH": no_jq_bin}
            fb = subprocess.run([script], input=ordered_payload, env=no_jq_env, capture_output=True, text=True)
            self.assertEqual(fb.returncode, 0, fb.stderr)
            clean_fb = ansi_re.sub("", fb.stdout)
            self.assertIn("Orchestrator (Neon)", clean_fb)
            self.assertNotIn("cache:", clean_fb)
            self.assertNotIn("quota:", clean_fb)


if __name__ == "__main__":
    unittest.main()
