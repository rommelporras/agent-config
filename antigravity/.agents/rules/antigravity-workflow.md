---
trigger: always_on
---

# Antigravity Workflow & Orchestration

## 1. Orchestrator & Model Routing
- Default to `Orchestrator (Neon)` (`gemini-pro-orchestrator-neon`). Flip `/model` Planner to `Argon` (`Orchestrator (Argon)`) for shared base-layer refactors, complex state logic, or security audits. Never pass `--effort` with Orchestrator.
- Use `run_workflow` for code-driven multi-file fan-out/aggregation; reserve `/swarm` for genuinely parallel multi-worker epics.
- When `SessionStart` surfaces `.kiro/steering/*.md` in an external workspace, read them read-only and never write Antigravity-only files into `$KIRO_CONFIG_ROOT`.

## 2. Subagent & Review Delegation
- Delegate broad multi-file exploration to `research` to keep raw outputs out of the cached prefix.
- Before concluding `>= 3`-file, shared-helper/schema, hook/permission, or non-trivial changes, run `code-auditor` (`pro`, read-only; or `/ponytail-review` if installed); require `state-transition-reviewer` or `code-auditor` on remediation diffs touching locks, caches, parsers, or filesystem confinement before external review handoff.
- After completing any slice implementation or external-review remediation cycle (once verification passes), always end with a copy-ready independent reviewer / re-critic prompt honoring the active harness mode surfaced by `SessionStart` (`AGY-only`: fresh-session AGY critic / `code-auditor` / specialist subagents; `AGY+Codex`: Codex `reviewer` via `$spec-plan-critic` / `$semantic-review-refactor`; `AGY+Claude`: Claude `code-reviewer` / peer review), pinned to the exact commit SHA (or base SHA + working-tree diff), spec sections, executed checks, and invariants to verify—and ask whether to commit first or continue the review loop.
- For targeted risk classes, give 1–2 specialists the exact SHA/diff, spec sections, prior finding, fixture, and expected outcome (no inherited history):
  - `upgrade-provenance-reviewer`: persisted data, schema defaults, identity, upgrades
  - `state-transition-reviewer`: locks, authorization, revisions, limits, async editors
  - `delivery-boundary-reviewer`: CLI, HTTP, browser, filesystem, clipboard, export boundaries

## 3. Sandbox & Learning Nudge
- Operate inside `"enableTerminalSandbox": true` (`--sandbox`, `"agentMode": "auto"` default; blocks `~/.config`, `~/.git-credentials`, `~/.docker`, `~/.kube`, and `~/_netrc` reads by default) and respect `Deny > Ask > Allow`.
- Append a 1-line `/learn` (single fix) or `retro` skill (session audit) nudge ONLY after a user correction or `>= 2` retries/permission blocks on the same issue; stay silent when clean and never auto-edit config files.
- When the user approves a `/learn` or `retro` proposal targeting `agent-config`, apply edits in its symlink-source repo on a `feature/*` branch, run its verification suites (`./antigravity/tests/run_tests.sh` and `python3 -m unittest discover -s tests -v`), and deliver via a GitHub PR per `shared/AGENTS.md` (never direct-commit to `main` or auto-push).
