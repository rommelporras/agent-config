---
name: handoff
description: >-
  Create or refresh a concise repo-root HANDOFF.md before switching agents
  (Antigravity, Codex, Claude) or pausing on 5h/weekly quota limits. Triggered
  via /handoff, $handoff, or an explicit handoff request.
---

# Cross-Agent Handoff (`/handoff` / `$handoff`)

Capture current task state on disk so a fresh session in Antigravity (`AGY-only`), Codex (`AGY+Codex`), or Claude Code (`AGY+Claude`) can resume cleanly without redoing work.

## Trigger

- Explicit `/handoff` or `$handoff`
- Before switching active harnesses/agents, starting a fresh session (`AGY-only`), or pausing on a quota limit

## Steps

1. **Inspect Git State (Read-Only)**:
   - Run `git branch --show-current`, `git rev-parse --short HEAD`, and `git status -sb`.
2. **Sync Active Checklists**:
   - Update completed checkboxes (`- [x]`) in any active `TODO.md`, spec, or plan file if finished work is not marked yet.
3. **Write `HANDOFF.md` at Repo Root**:
   - Create or overwrite `HANDOFF.md` at the repository root.
   - Keep it **strictly under 60 lines** and include **zero** secrets, tokens, `.env` values, or AI attribution.
   - Use this exact structure:
     ```markdown
     # Handoff

     - **Updated**: YYYY-MM-DD HH:MM TZ
     - **Branch / HEAD**: `<branch>` @ `<short-sha>`
     - **Working tree**: clean | <short git status summary>
     - **Active plan/spec**: `<path>` | none

     ## Goal
     <1-2 sentences describing the objective>

     ## Done
     - <concrete completed item with file path(s)>

     ## Next Step (Start Here)
     - <exact next file, function, or command>

     ## Decisions & Pitfalls
     - <key decision, constraint, or gotcha>

     ## Verification
     - **Last run**: <command(s) + pass/fail scope> | not run
     - **Required before done**: <commands/checks required to finish>
     ```
4. **Return Resume Prompt**:
   - Reply with the path to `HANDOFF.md` and this exact 1-line resume prompt (usable in a fresh session of the current active harness or in an enabled peer harness):
     `Read HANDOFF.md and git diff, then continue from the Next Step.`

## Guardrails

- Never commit `HANDOFF.md` unless explicitly requested; delete it once its task is merged or superseded.
- Never copy raw `.env*`, credentials, tokens, or private identifiers into `HANDOFF.md`.
