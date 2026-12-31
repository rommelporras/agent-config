## Why
<!-- State the problem or motivation and link issues (e.g., Closes #123). -->

## Changes
-

## Verification
- [ ] `bash -n` and `shellcheck -S warning` on tracked `*.sh` files (plus `actionlint` if workflows changed)
- [ ] `ruff check .` and `mypy scripts tests antigravity/tests antigravity/hooks/scripts/repo_map.py antigravity/skills/retro/scripts .agents/skills/learn-brain-sweep/scripts` pass
- [ ] `python3 scripts/run_root_tests.py --workers 4 --slow-top 10` passes
- [ ] `(cd antigravity && ./setup.sh --validate)` and `./antigravity/tests/run_tests.sh` pass
- [ ] Diff checked for secrets, private identifiers, and zero AI attribution

## Known Limitations / Risk
<!-- Optional: rollout notes, post-merge local steps, unchecked paths, or residual risk. -->
