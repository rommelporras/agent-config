---
name: ship
description: >-
  Repo-local release workflow for agent-config. Use only when explicitly invoked
  via /ship or $ship to verify tests, bump SemVer, update CHANGELOG.md, create
  an annotated git tag, push, and publish a GitHub Release.
---

# Ship Release (`/ship` / `$ship`)

Repo-local release workflow for `agent-config`. Invoking `/ship` explicitly authorizes the full pipeline through merge, tag, push, and GitHub Release once verification and CI pass (stopping only on Hard Stops or an ambiguous major bump such as `0.x -> 1.0` or an unrequested `BREAKING CHANGE` major).

## Workflow

1. **Pre-Flight Checks**:
   - Verify branch is `main` (`git branch --show-current`), working tree is clean (`git status --short` empty), and `origin` exists (`git remote -v`).
   - Check latest tag: `git describe --tags --abbrev=0 2>/dev/null || echo "none"`.
2. **Verification Gate (Must Pass Before Tagging)**:
   ```bash
   mapfile -d '' -t shell_scripts < <(git ls-files -z '*.sh') &&
     test "${#shell_scripts[@]}" -gt 0 &&
     bash -n "${shell_scripts[@]}" &&
     shellcheck -S warning "${shell_scripts[@]}" &&
     uvx ruff check . &&
     uvx mypy \
       .agents/skills/learn-brain-sweep/scripts/brain_sweep \
       .agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py \
       antigravity/hooks/scripts/repo_map.py \
       antigravity/skills/retro/scripts/usage_analyzer \
       antigravity/skills/retro/scripts/analyze_usage.py \
       antigravity/tests/hygiene_helpers.py \
       antigravity/tests/schemas.py \
       tests/test_file_size_ratchet.py \
       tests/test_brain_sweep &&
     python3 -m unittest discover -s tests -v &&
     (cd antigravity && ./setup.sh --validate && ./tests/run_tests.sh)
   ```
   Halt immediately on any failure.
3. **Version & Tag Collision Check**:
   - Use explicit `[vX.Y.Z]` / `["Short Title"]` arguments if provided; otherwise propose a SemVer bump from commits since the last tag (`!:` / `BREAKING CHANGE` → minor while `0.x.y` or confirm major, `feat:` → minor, `fix:`/`docs:`/`refactor:`/`chore:` → patch).
   - Abort if `v<VERSION>` already exists locally (`git tag -l "v<VERSION>"`) or on `origin` (`git ls-remote --tags origin "refs/tags/v<VERSION>"`).
4. **Draft Release Notes**:
   - Group commits since the last tag into Keep a Changelog categories (`Added`, `Changed`, `Fixed`, omitting empty sections) with human-readable bullets and **zero** AI attribution.
   - Print a compact Release Plan (`Version`, `Title` as `v<VERSION> - <Short Title>`, `Commits`, `CHANGELOG.md` action, `Remote`, and preview notes) and pause only if the bump is an ambiguous major (e.g., `0.x -> 1.0` or an unrequested `BREAKING CHANGE` major).
5. **Update `CHANGELOG.md` & Tag (Sequential)**:
   - Resolve slug cleanly via `REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)` (no fragile `sed .git` regex).
   - If `## [v<VERSION>]` is absent from `CHANGELOG.md`, prepend the new release section under the header.
   - Stage `CHANGELOG.md`, verify `git diff --cached` has zero secrets or AI attribution, and commit: `git commit -m "docs: update CHANGELOG for v<VERSION>"`.
   - Create annotated tag: `git tag -a v<VERSION> -m "v<VERSION> - <Short Title>"`.
6. **Push & Verify Remote Tag**:
   - Run `git push origin main && git push origin v<VERSION>` (never `--force`).
   - If `git push origin main` is rejected by branch protection (e.g., `GH013` requiring pull requests):
     1. Run `git fetch origin`, confirm `git log --oneline origin/main..HEAD` shows only the release commit, and confirm `feature/release-v<VERSION>-changelog` does not already exist locally or on `origin`; halt without deleting the tag if anything diverges.
     2. Delete the unpushed local tag (`git tag -d v<VERSION>`), move the release commit to `feature/release-v<VERSION>-changelog`, and rewind local `main` cleanly (`git checkout -b feature/release-v<VERSION>-changelog HEAD && git branch -f main origin/main`; never `git reset --hard` or `git push --force`).
     3. Run `git push -u origin feature/release-v<VERSION>-changelog`, open a ready-for-review PR (`gh pr create`), wait for CI (`gh pr checks --watch`), and halt on any failure. Once checks pass, inspect allowed merge methods (`gh repo view --json squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed`) and merge history (`git log --first-parent --oneline -n 10`), then merge using `--merge --delete-branch` (or the repository's configured method). If GitHub blocks merge due to a required approving review or other branch-protection/merge block, stop cleanly and leave the PR open.
     4. Run `git checkout main && git pull --ff-only origin main`, re-create `git tag -a v<VERSION> -m "v<VERSION> - <Short Title>"` on merged `main`, and run `git push origin v<VERSION>` (then delete the local `feature/release-v<VERSION>-changelog` branch if still present via `git branch -d feature/release-v<VERSION>-changelog`).
   - If `git push` fails due to missing SSH agent or credentials in the agent shell, **stop cleanly**, print `git push origin main && git push origin v<VERSION>` for the user's terminal, and resume Step 7 once the user confirms the push succeeded.
   - Verify the tag is on `origin` (`git ls-remote origin "refs/tags/v<VERSION>"`) before creating the GitHub Release.
7. **Create GitHub Release (Safe Heredoc)**:
   ```bash
   gh release create v<VERSION> \
     --repo "$REPO" \
     --title "v<VERSION> - <Short Title>" \
     --notes-file - <<'EOF'
   <release notes markdown>
   EOF
   ```
   Report the tag, title, commit SHA, `CHANGELOG.md` status, and published Release URL.

## Hard Stops
- Dirty working tree or failing verification/CI gate
- Local or remote tag collision (never overwrite an existing tag)
- Unconfirmed ambiguous major (e.g., `0.x -> 1.0` or an unrequested `BREAKING CHANGE` major) bump or branch-protection/merge block
- Any `--force` push or unverified remote tag
- Any AI attribution in `CHANGELOG.md`, tags, commits, or release notes
