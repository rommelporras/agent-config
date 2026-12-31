## Why
<!-- State the problem or motivation and link issues (e.g., Closes #123). -->

## Changes
- 

## Verification
- [ ] `bash -n` and `shellcheck -S warning` on tracked `*.sh` files
- [ ] `ruff check .` and `mypy` pass
- [ ] `python3 scripts/run_root_tests.py --workers 4 --slow-top 10` passes
- [ ] `(cd antigravity && ./setup.sh --validate)` and `./antigravity/tests/run_tests.sh` pass
- [ ] Diff checked for secrets, private identifiers, and zero AI attribution

## Known Limitations / Risk
<!-- Optional: rollout notes, post-merge local steps, unchecked paths, or residual risk. -->
