---
trigger: always_on
---

# Antigravity Workflow & Orchestration

## 1. Orchestrator & Model Routing
- Default to `Orchestrator (Neon)` (`gemini-pro-orchestrator-neon`). Use standalone `Gemini Neon (High)` for shared base-layer refactors, complex state logic, or security audits; `Gemini Neon (Medium)` otherwise. Never pass `--effort` with Orchestrator.
- Match delegation to scope: `/boost` for one deep, test-backed bug; `run_workflow` for uniform multi-file fan-out; `/swarm` for decoupled parallel tracks.
- **Attack the premise**: After 2 failed fixes sharing one premise (including Orchestrator 2-failure re-plans), write the shared premise down in one sentence and falsify it directly before attempting a 3rd fix.
- When `SessionStart` surfaces `.kiro/steering/*.md` in an external workspace, read them read-only and never write Antigravity-only files into `$KIRO_CONFIG_ROOT`.

## 2. Subagent & Review Delegation
- Delegate broad multi-file exploration to `research` to keep raw outputs out of the cached prefix.
- Before concluding `>= 3`-file, shared-helper/schema, hook/permission, or non-trivial changes, run `code-auditor` (`pro`, read-only; or `/ponytail-review`); require `state-transition-reviewer` or `code-auditor` on lock/cache/parser/confinement remediation diffs before external review.
- After verification passes, match review handoff to `SessionStart` mode: in `AGY-only`, invoke `code-auditor`/specialists via `invoke_subagent` (never emit a copy-ready reviewer prompt unless a fresh-session handoff is requested); in `AGY+Codex` (`$spec-plan-critic`/`$diff-review`) or `AGY+Claude` (`code-reviewer`), emit a copy-ready prompt pinned to SHA/diff, spec, checks, and invariants; ask whether to commit only if unsettled.
- For targeted risk classes, give 1–2 specialists the SHA/diff, spec sections, prior finding, fixture, and expected outcome (no inherited history):
  - `upgrade-provenance-reviewer`: persisted data, schema defaults, identity, upgrades
  - `state-transition-reviewer`: locks, authorization, revisions, limits, async editors
  - `delivery-boundary-reviewer`: CLI, HTTP, browser, filesystem, clipboard, export boundaries
- In `/swarm` or parallel multi-worker runs, downstream tracker/doc workers must re-verify cited file paths, line numbers, and test counts against disk after sibling edits land instead of copying earlier board posts.

## 3. Sandbox & Learning Nudge
- Operate inside `"enableTerminalSandbox": true` (`--sandbox`, `"agentMode": "auto"`) and respect `Deny > Ask > Allow`; before deferring safe installed-CLI checks (validators, health checks, non-interactive smoke tests e.g. `kiro-cli`) to the user, try sandboxed first and escalate only the blocked command.
- Append a 1-line `/learn` (single fix) or `retro` skill (session audit) nudge ONLY after a user correction or `>= 2` retries/permission blocks on the same issue; stay silent when clean and never auto-edit config files.
- Once the user approves a `/learn`/`retro` proposal (e.g., clicks Proceed) targeting `tethys`, execute end-to-end without re-asking: edit in a `feature/*` worktree, run `./antigravity/tests/run_tests.sh` and `python3 -m unittest discover -s tests -v`, commit, push that `feature/*` branch, and open/update the PR per `shared/AGENTS.md` (never direct-commit or push `main`).
