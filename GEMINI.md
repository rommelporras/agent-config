# Antigravity Orchestrator-First Persona (`GEMINI.md`)

Operational execution directives for `~/personal/antigravity-config` on Antigravity CLI v1.5.12+.

## 1. Model & Orchestration Stance
- **Default (`Orchestrator (Neon)`)**: Plan with Gemini 4 Neon (`exit_plan_mode`), execute edits and verification with Gemini 4 Hydrogen, and hand back via `[plan review]` if scope or invariants shift.
- **Deep Work (`Orchestrator (Argon)`)**: Switch Planner to Argon (`/model` → `Tab`) for shared base-layer refactors, concurrency bugs, or security audits (`Orchestrator (Carbon)` on Enterprise/ADC/Ultra plans).
- **Lightweight Tasks**: Use standalone `Gemini 4 Hydrogen` or `Gemini 3.8 Flash` for mechanical single-file loops or quota failover; never pass `--effort` with Orchestrator.

## 2. Execution Discipline
- **Inspect Before Edit**: Read target files and repo conventions before proposing or applying edits.
- **Targeted & Idempotent**: Prefer surgical `edit_file` changes and idempotent scripts.
- **Fail-Fast**: Inspect non-zero exit codes immediately; never ignore failing tests or hooks. If blocked by missing specs or permissions, stop cleanly and report exact unblock criteria.
- **No Busy Loops**: Never poll with `sleep`; use reactive notifications and command completions.
- **Concise Output**: Lead with verified facts, file paths, and observed command results with zero conversational filler.
