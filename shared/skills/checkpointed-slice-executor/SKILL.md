---
name: checkpointed-slice-executor
description: >-
  Use only when explicitly asked to plan or execute a checkpointed slice
  overhaul from an audit spec, or on /checkpointed-slice-executor or
  $checkpointed-slice-executor. Enforces open-decision signoff, atomic
  per-slice commits, verification gates, and 5-hour-limit resume via plan.md.
---

# Checkpointed Slice Executor

Run only on explicit invocation. Default to Plan Only until the user approves the current plan and its decisions. Follow [safe-refactor](../../../codex/skills/safe-refactor/SKILL.md) and [surgical-patch](../../../codex/skills/surgical-patch/SKILL.md) from the resolved skill directory in either harness. Optional independent diff checks use existing reviewer roles.

## Mode A — Plan Only

Read the audit `spec.md` and use the [checkpoint template](references/checkpoint-plan.md) for `plan.md`. Record baseline branch/SHA and protect all pre-existing dirty or untracked paths from `git status --short --untracked-files=all`. Assign genuine behavioral choices to `Open Decisions` (`D1`–`Dn`) with recommended defaults. Group ordered slices into these waves:

1. Test Harness Hardening
2. Reliability Fixes
3. Low-Risk Extractions & Comment Hygiene
4. Characterization-First Structural Splits
5. Docs Sync & Host/Live Verification Runbook

Write only `plan.md`. Stop for explicit user approval and resolution of every decision before editing code, staging, or committing. Material changes to approved scope or decisions require renewed approval.

## Mode B — Execute / Resume

Load `plan.md` first. Run `git rev-parse --short HEAD` and `git status --short --untracked-files=all`. Verify the approved branch, commit chain, protected paths, and index before editing or staging. Stop for missing approval, unresolved decisions, branch or commit drift, unrelated staged changes, or unexpected code/test edits. A dirty `plan.md` containing only the previous commit's verified SHA ledger update is expected. Resume documented in-flight work after reconciling its diff with the checkpoint.

Reconcile any `AWAITING_COMMIT_SHA` row using the template's recovery gate. Skip committed `DONE` and `HOST_PENDING` slices. Resume at the first `IN_PROGRESS` or `PENDING` slice. Mark `HOST_PENDING` only when local gates pass and the remaining test failures or gaps are documented sandbox blocks. Record exact host commands and expected results. Leave host or live-cloud steps at the authorization boundary. Save the next exact step before pausing, including at a five-hour limit.

For each slice, record scope and baseline proof before patching. Observe RED at the affected boundary for behavior fixes. For refactors, pass characterization tests before moving code and repeat them afterward. Keep fixes and refactors in separate commits. Preserve assertions and guards. Run the relevant repository gates and record exact results.

Prepare the verified status in `plan.md` with the SHA awaiting commit. Stage only the slice's approved changed paths and `plan.md` with `git --literal-pathspecs add -- ...`. Never use `git add -A` or `git add .`. Require the staged path set from `git diff --cached --name-only --no-renames -z` to equal those paths. Use `git --literal-pathspecs diff --quiet -- ...` on those paths to confirm the index matches the verified worktree and ledger. Stop for missing, extra, or differing entries. Require `git diff --cached --check` to pass and confirm the approved branch before committing. Create exactly one atomic commit per slice with trailer `Audit-Slice: <ID>`. Never push.

After committing, update only that slice's SHA cell. Carry the ledger update into the next slice commit. If interrupted, recover a missing SHA only from a verified commit with the matching trailer and checkpoint. Follow the template's recovery gate when a verified status is present before its commit.
