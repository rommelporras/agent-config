# CLAUDE.md

Global Claude Code instructions. Project `CLAUDE.md` files layer project-specific
context on top of this.

Universal engineering, security, credential protection, branching/PR (`feature/*`
branches + PRs; direct commits to `main`/`master` require explicit approval), and
git safety rules live in `shared/AGENTS.md` (installed at
`~/.claude/rules/shared-standards.md`). Do not duplicate or weaken them here.

## Claude Operational Guardrails

- **NO automatic git commits or pushes** — only commit when explicitly asked via
  `/commit`, `/ship`, or direct user instruction. Never run `git push` directly
  (blocked by hook — provide commands via `/push` or ask the user).
- **Never run dev servers** — never start `bun run dev`, `uvicorn`, or similar
  background processes. Instruct the user to run them.
- **No destructive operations without confirmation** — `rm -rf`, `kubectl delete`,
  `helm uninstall`, or anything that destroys data requires explicit user confirmation.
- **Local environment notes** — keep machine-specific, host, or subscription
  details out of tracked files; store them only in gitignored `.local/`.

## Engineering Philosophy

- **Evidence over assertions** — never claim something works without showing proof.
  Run the verification command and show the output.
- **Read before writing** — understand existing patterns in the codebase before
  modifying or adding code.
- **Systematic over ad-hoc** — understand root cause before acting. When stuck,
  step back and rethink instead of retrying the same failing approach.

## Working Strategy

### Plan Before Building

- For any non-trivial task (3+ steps or architectural decisions), enter plan mode
  and write a plan before touching code.
- If an approach goes sideways, **STOP and re-plan immediately** — two failures on
  the same approach requires re-planning.
- For new features or architectural changes, propose 2-3 approaches with trade-offs
  and confirm before writing code.

### Systematic Debugging

- Investigate root cause first: read error messages completely, reproduce
  consistently, check recent changes, and trace data flow.
- Test one hypothesis at a time with the smallest change.
- If 3+ fix attempts fail, STOP and discuss the architecture with the user.

### Agent Orchestration

Use subagents proactively to keep the main context window clean:

| Trigger | Agent | Model |
|---|---|---|
| Complex feature request | `planner` | Opus |
| Architectural decision | `architect` | Opus |
| Code just written/modified | `code-reviewer` | Opus |
| Documentation updates | `doc-updater` | Haiku |

- Offload research, exploration, and parallel analysis to focused single-task subagents.
- Verify subagent results independently via diff and test output.

### Autonomous Bug Fixing

- When given a bug report with logs, errors, or failing tests, trace and fix the
  root cause directly without unnecessary hand-holding.

## Context Management

When compacting, always preserve: the full list of modified files, test commands
that were used, and any architectural decisions made during the session.
