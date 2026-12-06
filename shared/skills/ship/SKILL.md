---
name: ship
description: >-
  Feature-branch shipping workflow invoked via /ship or $ship: verifies clean
  feature branch, pushes with explicit refspec, opens or reuses a GitHub PR,
  watches CI checks, merges into main on green, syncs local main, and lists
  remaining TODO.md follow-ups.
---

# Ship Feature Branch (`/ship` / `$ship`)

Automate shipping a verified `feature/*` branch into `main`. Inside `agent-config`, the workspace-local `.agents/skills/ship/SKILL.md` retains precedence for SemVer/CHANGELOG/tag releases.

## Workflow

1. **Pre-Flight Checks**:
   - Verify current branch matches `feature/*` (`git branch --show-current`); halt immediately on `main` or `master`.
   - Verify working tree is clean (`git status --short` empty).
   - Run `git fetch origin`, confirm `origin/main..HEAD` has commits (`git rev-list --count origin/main..HEAD`), and verify there are no merge conflicts against `origin/main`.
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
   - Once checks pass, inspect allowed merge methods (`gh repo view --json squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed`) and merge using `--squash --delete-branch` (or the repository's configured linear-history method).
   - Sync local `main`: `git checkout main && git pull --ff-only`, and confirm the local feature branch is pruned.
5. **Post-Merge Backlog Handoff**:
   - Do not edit `TODO.md` during `/ship`; print any remaining open `- [ ]` items from `TODO.md` as candidates for the next `feature/<next>` branch.

## Hard Stops
- Current branch is `main`, `master`, or non-`feature/*`
- Dirty working tree
- Any `--force` push or push targeting `main`/`master`
- Failing CI checks
- Any AI attribution in PR title, PR body, or commits
