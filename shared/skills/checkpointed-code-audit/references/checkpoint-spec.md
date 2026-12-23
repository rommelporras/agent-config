# Checkpointed Code Audit Spec

## Checkpoint State

| Phase | Status | Evidence or gap |
|---|---|---|
| 1. Inventory & Execution Flows | `PENDING` | |
| 2. Cohesion, Duplicates & Signal-Only Comments | `PENDING` | |
| 3. Test Reality Check | `PENDING` | |
| 4. Safe-Split & Behavioral Parity Plan | `PENDING` | |
| 5. Compact Handoff Summary | `PENDING` | |

- **Scope and revision** — Target, context docs, branch/SHA or snapshot, relevant worktree state, exclusions, and any drift.
- **Files Covered** — Paths or ranges already reviewed and where inventory resumes.
- **Next Exact Step** — First unfinished phase and exact path, symbol, or command.
- **Pending Host Commands** — Command, working directory, prerequisite, sandbox blocker, and expected proof. Use `None` when empty.

Use `PENDING`, `IN_PROGRESS`, or `DONE`. A completed audit phase may document blocked host checks in the table and host commands above. Preserve that distinction in the handoff.

## 1. Inventory & Execution Flows

| Entry point | Flow and observable output | Evidence (`file:line`) |
|---|---|---|
| | | |

## 2. Cohesion, Duplicates & Signal-Only Comments

| Evidence (`file:line`) | Category | Disposition | Rationale and affected callers |
|---|---|---|---|
| | | | |

## 3. Test Reality Check

| Command and working directory | Pass | Fail | Skip | Sandbox-blocked | Evidence or limitation |
|---|---:|---:|---:|---|---|
| | | | | | |

- **Test quality** — Real boundaries, assertions, mocks, skip and network conditions, and temporary-file cleanup.

## 4. Safe-Split & Behavioral Parity Plan

| Candidate | Disposition | Cohesive modules | Public contracts and ordering | Required characterization tests |
|---|---|---|---|---|
| | | | | |

## 5. Compact Handoff Summary

- **Scope and revision** —
- **Evidence and decisions** —
- **Verification and gaps** —
- **Resume with** — Read this spec and take the `Next Exact Step` above.
