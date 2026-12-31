---
name: ship
description: >-
  Global shipping and release workflow invoked via /ship or $ship. Lands a
  verified feature/* branch via PR and CI merge, then manages SemVer bumping,
  version-file sync, Keep a Changelog updates, annotated git tags, and GitHub
  Releases on main. Don't use for creating local commits only (use commit).
---

# Ship & Release (`/ship` / `$ship`)

Two-stage shipping and release workflow. Inside `tethys`, the workspace-local `.agents/skills/ship/SKILL.md` retains precedence for `tethys` releases.

## Stage 1 — Land Feature Branch (When on `feature/*`)

Skip to Stage 2 if already on `main` (or `master`).

1. **Pre-Flight Checks**:
   - Verify current branch matches `feature/*` (`git branch --show-current`) and working tree is clean (`git status --short` empty).
   - Run `git fetch origin`, confirm `origin/main..HEAD` has commits (`git rev-list --count origin/main..HEAD`), and verify zero merge conflicts against `origin/main`.
2. **Push Feature Branch (Explicit Refspec)**:
   - Run `git push -u origin <feature-branch>` (never `--force`, `--force-with-lease`, or bare `git push`).
3. **Create or Reuse Pull Request**:
   - Check `gh pr view <feature-branch> --json url,state` first; if no open PR exists, run:
     ```bash
     gh pr create --base main --head <feature-branch> --title "<concise PR title>" --body-file - <<'EOF'
     <summary from origin/main..HEAD commits and verification results; zero AI attribution>
     EOF
     ```
4. **Watch CI & Merge on Green**:
   - If `.github/workflows/` exists, run `gh pr checks --watch` and halt immediately on any failure.
   - Once checks pass, check `gh pr view <feature-branch> --json state -q .state` first. If already `MERGED`, skip `gh pr merge` (avoids interactive TTY prompts). If `OPEN`, inspect allowed merge methods (`gh repo view --json squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed`) and merge using `--squash --delete-branch` (or the repository's configured linear-history method). Halt on `CLOSED` or lookup failure.
   - Sync local `main`: `git checkout main && git fetch --prune origin && git merge --ff-only origin/main`, and delete the merged local branch (`git branch -d <feature-branch>` if still present; after an external squash/rebase merge `-d` will refuse, so stop and report it rather than running `-D`).

## Stage 2 — Version, Changelog, Tag & GitHub Release

Run on `main` (either directly or after Stage 1 for a milestone/release).

1. **Pre-Flight & Verification Gate**:
   - Confirm branch is `main`, working tree is clean (`git status --short` empty), and `origin` is configured (`git remote -v`).
   - Run the repository's configured verification suite (`Makefile`, `AGENTS.md`, `setup.sh`, `package.json`, or `pyproject.toml`) unless the exact `HEAD` SHA already passed CI/full gate with zero subsequent edits. Halt immediately on any failure.
2. **Version & Tag Collision Check**:
   - Check latest tag: `git describe --tags --abbrev=0 2>/dev/null || echo "none"`.
   - Use explicit `[vX.Y.Z]` / `["Short Title"]` arguments if provided. If no tag exists yet (`none`), default to `v0.1.0` for the initial release rather than inferring a higher tag from internal version strings. Otherwise propose a SemVer bump from commits since the last tag (`!:` / `BREAKING CHANGE` -> minor while `0.x.y` or confirm major, `feat:` -> minor, `fix:`/`docs:`/`refactor:`/`chore:` -> patch).
   - Abort if `v<VERSION>` already exists locally (`git tag -l "v<VERSION>"`) or on `origin` (`git ls-remote --tags origin "refs/tags/v<VERSION>"`).
3. **Version-File Sync Check**:
   - Inspect user-facing version declarations (`package.json`, `pyproject.toml`, `cmd/*/main.go`, `README.md`, etc.) and sync them only when they do not conflict with test-asserted internal milestone/protocol constants; re-run affected tests if any code or config version file changes.
4. **Draft Release Notes**:
   - Group commits since the last tag (or initial release) into Keep a Changelog categories (`Added`, `Changed`, `Fixed`, omitting empty sections) with human-readable bullets and **zero** AI attribution.
   - Print a compact Release Plan (`Version`, `Title` as `v<VERSION> - <Short Title>`, `Version files`, `CHANGELOG.md` action, `Remote`, and preview notes) and pause only if the bump is an ambiguous major (e.g., `0.x -> 1.0` or an unrequested `BREAKING CHANGE` major). Invoking `/ship` explicitly authorizes the rest of the pipeline through merge, tag, push, and GitHub Release once verification and CI pass.
5. **Update/Create `CHANGELOG.md` & Tag (Sequential)**:
   - Resolve slug cleanly via `REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)`.
   - If `CHANGELOG.md` is absent, initialize it with the Keep a Changelog + SemVer header; otherwise prepend `## [v<VERSION>](https://github.com/<REPO>/releases/tag/v<VERSION>) - YYYY-MM-DD`.
   - Stage `CHANGELOG.md` and any updated version files, verify `git diff --cached` has zero secrets or AI attribution, and commit: `chore(release): release v<VERSION>`.
   - Create annotated tag: `git tag -a v<VERSION> -m "v<VERSION> - <Short Title>"`.
6. **Push & Verify Remote Tag**:
   - Run `git push origin main && git push origin v<VERSION>` (never `--force`).
   - If `git push origin main` is rejected by branch protection (e.g., `GH013` requiring pull requests):
     1. Run `git fetch origin`, confirm `git log --oneline origin/main..HEAD` shows only the release commit, and confirm `feature/release-v<VERSION>` does not already exist locally or on `origin`; halt without deleting the tag if anything diverges.
     2. Delete the unpushed local tag (`git tag -d v<VERSION>`), move the release commit to `feature/release-v<VERSION>`, and rewind local `main` cleanly (`git checkout -b feature/release-v<VERSION> HEAD && git branch -f main origin/main`; never `git reset --hard` or `git push --force`).
     3. Run `git push -u origin feature/release-v<VERSION>`, open a ready-for-review PR (`gh pr create`), run `gh pr checks --watch` if `.github/workflows/` exists (otherwise check `gh pr checks` for external checks), and halt on any failure. Once checks pass, check `gh pr view feature/release-v<VERSION> --json state -q .state` first. If already `MERGED`, skip `gh pr merge`. If `OPEN`, inspect allowed merge methods (`gh repo view --json squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed`) and merge history (`git log --first-parent --oneline -n 10`), then merge using the repository's configured method with `--delete-branch` (stop cleanly if GitHub blocks merge due to a required approving review or other branch-protection/merge block). Halt on `CLOSED` or lookup failure.
     4. After merge, run `git checkout main && git fetch --prune origin && git merge --ff-only origin/main`, re-create `git tag -a v<VERSION> -m "v<VERSION> - <Short Title>"` on merged `main`, and run `git push origin v<VERSION>` (delete the local `feature/release-v<VERSION>` branch afterwards if still present via `git branch -d feature/release-v<VERSION>`).
   - If `git push` fails due to missing credentials in the agent shell, **stop cleanly**, print `git push origin main && git push origin v<VERSION>` for the user's terminal, and resume Step 7 once confirmed.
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
8. **Post-Ship Backlog Handoff**:
   - Do not edit `TODO.md` during `/ship`; print any remaining open `- [ ]` items from `TODO.md` as candidates for the next `feature/<next>` branch.

## Hard Stops
- Dirty working tree or failing verification/CI gate
- Local or remote tag collision (never overwrite an existing tag)
- Unconfirmed ambiguous major (e.g., `0.x -> 1.0` or an unrequested `BREAKING CHANGE` major) bump or branch-protection/merge block
- Any `--force` push or unverified remote tag
- Any AI attribution in PRs, `CHANGELOG.md`, tags, commits, or release notes
