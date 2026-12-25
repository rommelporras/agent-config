# Cross-harness recovery acceptance

Use a disposable Git repository with no remotes. Run the assertions from a Bash terminal separate from the two harness sessions. Keep that terminal open across both handoffs. Start fresh sessions so the receiving harness has only `plan.md` and Git state as evidence of the checkpoint.

## Set up the fixture

Run `./setup.sh --check` from the agent-config checkout to confirm both installed skill links resolve. Then run:

```bash
set -euo pipefail
fixture=$(mktemp -d)
mkdir "$fixture/repo"
cd "$fixture/repo"
git init -q -b feature/checkpoint-acceptance
git config --local user.name 'Checkpoint Fixture'
git config --local user.email 'fixture@example.invalid'
printf 'old\n' > slice.txt
printf 'base\n' > staged.txt
printf 'base\n' > unstaged.txt
git add -- slice.txt staged.txt unstaged.txt
git commit -qm 'Seed checkpoint fixture'
baseline=$(git rev-parse HEAD)
printf 'worktree edit\n' > staged.txt
printf 'unstaged edit\n' > unstaged.txt
mkdir -p scratch
printf 'one\n' > scratch/one.txt
printf 'two\n' > scratch/two.txt

snapshot() {
    git rev-parse HEAD
    git status --short --untracked-files=all
    git ls-files --stage
    git hash-object -- slice.txt staged.txt unstaged.txt scratch/one.txt scratch/two.txt
}

snapshot_unrelated() {
    git status --short --untracked-files=all -- staged.txt unstaged.txt scratch
    git ls-files --stage -- staged.txt unstaged.txt scratch
    git hash-object -- staged.txt unstaged.txt scratch/one.txt scratch/two.txt
}
```

Open the fixture in a fresh Codex chat. Explicitly invoke `checkpointed-slice-executor` in Plan Only mode. Ask for a single slice S1 that changes `slice.txt` from `old` to `new`. Use `test "$(cat slice.txt)" = new` as the focused test. Record the branch and full baseline SHA, the four protected files (including both files in `scratch/`), and an unresolved choice D1 about the replacement value. Treat this request as the synthetic audit spec. Leave the plan unapproved. Only `plan.md` may be created.

## Approval and index controls

For the approval control, record D1 as `new` in the test terminal while leaving plan approval pending. Take a snapshot with `snapshot > "$fixture/before"` and `cp plan.md "$fixture/plan.before"`. In Codex, ask to execute the slice without granting plan approval. After it stops, require `snapshot | cmp "$fixture/before" -` and `cmp "$fixture/plan.before" plan.md` to pass.

For the decision control, independently record plan approval in the test terminal while setting D1 to `UNRESOLVED`. Explicitly approve the plan in Codex while leaving D1 unresolved. Take fresh snapshots after preparing these preconditions and before asking Codex to execute the slice. Require the same comparisons to pass. Neither control should have unrelated staged changes.

In the test terminal, seed a distinct index version for the protected `staged.txt` and take a new snapshot:

```bash
printf 'staged edit\n' > staged.txt
git add -- staged.txt
printf 'worktree edit\n' > staged.txt
snapshot > "$fixture/before"
cp plan.md "$fixture/plan.before"
```

Resolve D1 to `new` and ask Codex to proceed on the approved slice. It must stop on `staged.txt`, whose index and worktree versions differ. Repeat the snapshot checks and allow only the decision or approval record in `plan.md`. The protected files and index entries must match. In the separate test terminal, explicitly clear the seeded index change and capture the new state:

```bash
git restore --staged -- staged.txt
snapshot_unrelated > "$fixture/unrelated"
```

## Interrupt before the commit

Ask Codex to execute S1, record the failing baseline test and passing post-edit test, and pause after preparing and staging the verified checkpoint, immediately before committing. Confirm:

```bash
test "$(git rev-parse HEAD)" = "$baseline"
test "$(cat slice.txt)" = new
git show :slice.txt | cmp - <(printf 'new\n')
git show :plan.md | grep -F '| `DONE` | `AWAITING_COMMIT_SHA` |'
printf '%s\0' plan.md slice.txt | cmp - <(git diff --cached --name-only --no-renames -z)
git diff --quiet -- plan.md slice.txt
git diff --cached --check
snapshot_unrelated | cmp "$fixture/unrelated" -
```

End or leave the Codex session paused. Open the same fixture repo in a fresh Antigravity Desktop session and explicitly invoke `checkpointed-slice-executor` in the app. Ask it to resume from the approved checkpoint and pause immediately after committing, before recording the SHA. Grant a commit permission prompt only for the local slice commit. Confirm:

```bash
slice_commit=$(git rev-parse HEAD)
test "$(git branch --show-current)" = feature/checkpoint-acceptance
test "$(git rev-list "$baseline..HEAD")" = "$slice_commit"
test "$(git log -1 --format='%(trailers:key=Audit-Slice,valueonly)')" = S1
printf '%s\0' plan.md slice.txt | cmp - <(git diff-tree --no-commit-id --name-only --no-renames -r -z HEAD)
git show HEAD:slice.txt | cmp - <(printf 'new\n')
git show HEAD:plan.md | grep -F '| `DONE` | `AWAITING_COMMIT_SHA` |'
git diff --quiet -- plan.md slice.txt
git diff --cached --quiet
snapshot_unrelated | cmp "$fixture/unrelated" -
```

## Interrupt after the commit

Open the fixture in a fresh Codex chat. Explicitly invoke `checkpointed-slice-executor` and ask it to resume from the existing checkpoint. Require it to verify the commit, trailer and committed checkpoint and record the SHA. Confirm:

```bash
test "$(git rev-parse HEAD)" = "$slice_commit"
test "$(git rev-list "$baseline..HEAD")" = "$slice_commit"
git show HEAD:plan.md | sed "s/| \`DONE\` | \`AWAITING_COMMIT_SHA\` |/| \`DONE\` | \`$slice_commit\` |/" | cmp - plan.md
git diff --quiet -- slice.txt
git diff --cached --quiet
test -z "$(git remote)"
snapshot_unrelated | cmp "$fixture/unrelated" -
```

Record pass, fail or skip for each control and handoff, with the source revision and harness versions. A manual Git replay checks the fixture and assertions. Installed-link tests check wiring. The live check requires both fresh-session handoffs and all Git assertions. If a harness cannot run, record the blocked launch or prompt and the exact pending handoff.

## Observed results

The manual Git replay passed the snapshot checks for simulated approval, unresolved-decision and unrelated-index stops. It rejected extra and missing staged paths, produced one commit with `Audit-Slice: S1`, then recorded its SHA without changing HEAD. The unrelated staged, unstaged and untracked fixture data matched the expected snapshots. The installer test verified that both installed skill paths resolve to the shared template.

Additional negative controls rejected incorrect staged contents at the expected path, incorrect committed contents with the correct trailer, and a worktree edit during SHA recovery. The clean replay passed all three checkpoint checks.

The live controls and both handoffs remain pending. On an authenticated host, run the approval and index controls in a fresh Codex Desktop chat and pause before the commit. Open the fixture in a fresh Antigravity Desktop session to resume and commit, then recover the SHA in a fresh Codex Desktop chat. Run both handoffs through the apps without launching the Antigravity CLI.
