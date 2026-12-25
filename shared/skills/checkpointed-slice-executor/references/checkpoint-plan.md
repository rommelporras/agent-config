# Checkpointed Slice Plan

## Execution Header & Protected Worktree Paths

- **Audit spec and revision** —
- **Approved branch and baseline SHA** —
- **Approval** — Pending. Record approval and the accepted decision IDs against this plan.
- **Protected worktree paths** — Record pre-existing dirty/staged/untracked paths with their `git status --short --untracked-files=all` markers. Use `None` for a clean tree.

## Global Guardrails

- Keep protected paths out of edits and staging. Stop if the index contains unrelated paths or worktree changes cannot be reconciled to the checkpoint.
- Apply one slice at a time. Keep behavior fixes and refactors separate. Follow repository rules and never push.

## Standard Per-Slice Verification Gate

1. Set `IN_PROGRESS`. Record the exact files, preserved contracts, and baseline commands. Capture the expected RED for a fix or a passing characterization for a refactor.
2. Run the focused tests and relevant repo gates after the change. Record exact pass/fail/skip counts and gaps, and stop on an unexplained failure. Record in-flight files and the next exact action before a pause.
3. Prepare `DONE` or `HOST_PENDING` with `AWAITING_COMMIT_SHA`. Stage the approved changed paths and `plan.md` using `git --literal-pathspecs add -- ...`. Require `git diff --cached --name-only --no-renames -z` to list exactly those paths, `git --literal-pathspecs diff --quiet -- ...` on those paths to confirm the index matches the verified worktree and ledger, and `git diff --cached --check` to pass. Verify the branch and commit once with `Audit-Slice: <ID>`.
4. Write the resulting SHA to the ledger. Commit only with the next slice, so the final SHA may remain as the sole unstaged plan change.

A terminal row is skippable only when the matching commit and its checkpoint are verified in the approved branch history. If no commit exists and the staged/worktree diff matches the recorded slice, resume at its verification or commit gate. If the commit exists but the SHA cell still says `AWAITING_COMMIT_SHA`, verify the trailer and committed checkpoint, then fill the SHA without repeating the slice. Stop on ambiguous or competing edits.

## Slice Checkpoint Table

| Slice | Wave | Type | Status | Commit SHA | Tests | Notes |
|---|---|---|---|---|---|---|
| S1 | 1 | | `PENDING` | | | |

## Next Exact Step

Record the first unfinished slice, exact file or command, and any in-flight state.

## Pending Host Commands

| Slice | Working directory | Exact command | Sandbox blocker | Expected proof |
|---|---|---|---|---|
| | | | | |

## Open Decisions

| ID | Behavioral choice and trade-offs | Recommended default | Approved choice |
|---|---|---|---|
| D1 | | | `UNRESOLVED` |

Use `None` when there are no open decisions. Repeat the row through `Dn` as needed.

## Per-Slice Blueprint

### S1 — Slice title

- **Files** — Explicit paths, including test and doc files as applicable.
- **Preserve** — Observable behavior, interfaces, ordering, and error handling.
- **Before/RED** — Exact baseline command and expected pre-change result.
- **Steps** — Ordered edits and any in-flight file state needed to resume.
- **Proof/Commit** — Exact post-change checks, results, and `Audit-Slice: S1`.

## Host/Live Verification Runbook

- **Prerequisites and authorization** — Host tools, approved environment, access, and safe test data.
- **Commands** — Link to the slice's exact commands and working directories above.
- **Expected results** — Observable success, failure signals, and evidence to capture.
- **Record results** — Date, revision, observed output summary, and unresolved gaps.

Use the [cross-harness recovery acceptance runbook](recovery-acceptance.md) to exercise both interruption points in a disposable repository.
