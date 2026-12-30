# TODO & Session Handoff

Active continuation notes and backlog for this repository (active-only: delete finished items once verified and rely on `git log` for history). Keep entries free of personal usernames, local hostnames, private repo paths, or corporate identifiers.

## How to Pause & Resume
- **Before stopping**: Tell the agent `"save progress to docs/TODO.md"` to capture current context and next steps.
- **When resuming (human maintainer)**: In your own terminal, run `agy -c` to continue the previous interactive session, or open Antigravity and ask `"read docs/TODO.md and continue"` (agents must never invoke prompt/interactive `agy` sessions such as `agy -c`, `agy -p`, or bare `agy`).

---

## Backlog

- Evaluate additional Planner/Executor steering rules in [antigravity-workflow.md](../.agents/rules/antigravity-workflow.md) and [shared/AGENTS.md](../../shared/AGENTS.md) as needed.
- Run the [retro](../skills/retro/SKILL.md) skill periodically to capture new `allow`/`ask`/`deny` or skill tuning items.
