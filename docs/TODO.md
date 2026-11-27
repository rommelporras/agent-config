# TODO & Session Handoff

Active continuation notes and backlog for this repository (active-only: delete finished items once verified and rely on `git log` for history). Keep entries free of personal usernames, local hostnames, private repo paths, or corporate identifiers.

## How to Pause & Resume
- **Before stopping**: Tell the agent `"save progress to docs/TODO.md"` to capture current context and next steps.
- **When resuming**: Run `agy -c` to continue the previous session, or launch `agy` and ask `"read docs/TODO.md and continue"`.

---

## Next Up / Session Handoff

1. **Audit external `kiro-config` workspace with `Orchestrator (Argon)`**
   - `cd` into your external `kiro-config` repo (already trusted under your registered parent workspace), start `agy`, switch `/model` (`Tab`) to `Orchestrator (Argon)`, and run:
   ```text
   /grill-me Audit this kiro-config folder across docs, steering rules, prompts, skills, agents, hooks, scripts, and git log, then grill me with specific findings before making edits: (1) Docs & steering rules: check against actual code/scripts for stale info, contradictions, overlap, and AI bloat—keep them concise and high-signal; (2) Scripts & hooks: flag dead/redundant hooks, brittle bash/python logic, edge cases, and simplification opportunities; (3) Prompts, skills & agents: find weak triggers, vague thresholds, and missing guardrails; (4) Git & commit workflow: check recent git log consistency and commit rules. Inspect read-only first, cite concrete file:line evidence, and question me one decision at a time. (Note: this kiro-config repo is the active target workspace—when we later edit, modify Kiro files here normally without creating AGY files like AGENTS.md, GEMINI.md, or .agents/.)
   ```

---

## Backlog

- Consolidate AGY + Codex harnesses into a unified multi-tool config repository when shared skills/rules (e.g., Go skill updates across both tools) need synchronized changes.
- Evaluate additional Planner/Executor steering rules in [engineering-standards.md](../.agents/rules/engineering-standards.md) based on patterns surfaced during the `kiro-config` audit.
- Run the [retro](../skills/retro/SKILL.md) skill after the `kiro-config` session to capture any new `allow`/`ask`/`deny` or skill tuning items.
