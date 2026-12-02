---
trigger: always_on
---

# Antigravity Workflow & Orchestration

## 1. Orchestrator & Model Routing
- Default to `Orchestrator (Neon)` (`gemini-pro-orchestrator-neon`). Flip `/model` Planner to `Argon` (`Orchestrator (Argon)`) for shared base-layer refactors, complex state logic, or security audits. Never pass `--effort` with Orchestrator.
- Use `run_workflow` for code-driven multi-file fan-out/aggregation; reserve `/swarm` for genuinely parallel multi-worker epics.
- When `SessionStart` surfaces `.kiro/steering/*.md` in an external workspace, read them read-only and never write Antigravity-only files into `$KIRO_CONFIG_ROOT`.

## 2. Subagent & Review Delegation
- Delegate broad multi-file exploration to the `research` subagent so large raw outputs stay out of the main cached prefix.
- Before concluding changes touching `>= 3` files, shared helpers/schemas, hooks/permissions, or non-trivial behavioral logic, run `code-auditor` (`pro`, read-only)—or `/ponytail-review` when the optional Ponytail plugin is installed.
- For targeted risk classes, delegate to the relevant 1–2 specialist reviewers with full explicit context (exact commit/diff, spec sections, prior finding, fixture, and expected outcome—subagents do not inherit parent history):
  - `upgrade-provenance-reviewer`: persisted data, schema defaults, identity, upgrades
  - `state-transition-reviewer`: locks, authorization, revisions, limits, async editors
  - `delivery-boundary-reviewer`: CLI, HTTP, browser, filesystem, clipboard, or export boundaries

## 3. Sandbox & Learning Nudge
- Operate inside `"enableTerminalSandbox": true` (`--sandbox`, `"agentMode": "auto"` default; blocks `~/.config`, `~/.git-credentials`, `~/.docker`, `~/.kube`, and `~/_netrc` reads by default) and respect `Deny > Ask > Allow`.
- Append a 1-line `/learn` (single fix) or `retro` skill (session audit) nudge ONLY after a user correction or `>= 2` retries/permission blocks on the same issue; stay silent when clean and never auto-edit config files.
