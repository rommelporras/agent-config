---
name: blast-radius
description: >-
  Trace what a small or risky change could break outside the diff and prove the
  core safety fact by running real code. Use for 'blast radius of X', 'what
  could this break', or reviewing a diff you don't trust. Don't use for general
  read-only diff reviews (use diff-review) or full milestone gates (use
  milestone-signoff).
---

# Blast Radius (`/blast-radius` / `$blast-radius`)

Find what a change can break **outside** the diff before it ships. Grepping direct callers is not the job; the job is the indirect breakage grep misses and proving the core safety fact by running real code.

## Certainty Ladder

For each fact the change's safety depends on, push it as far down this ladder as is cheap, and state which rung you reached:

1. **Asserted** (you said so) — worthless alone.
2. **Cited** (`file:line` or dependency source).
3. **Traced** (walked the failure path step by step and showed it cannot reach).
4. **Executed** (ran a real script or test calling the actual code that fails loudly if wrong).
5. **Reproduced end-to-end** (verified in the running app or compiled artifact).

## Steps

1. **Read the full change**: Inspect the diff, commits, and symbols added, changed, or deleted, including implicit behavior changes the diff does not spell out.
2. **Find the one safety fact**: Most risky-looking changes hinge on one or two facts (for example, "this call drops only expired cache entries and never mutates live keys"). Focus there instead of listing vague maybes.
3. **Look where grep stops**: Read pinned dependency source and local patches. Trace lifecycle/async ordering (microtasks, teardown, unmount, retries), JSON/wire/DB schemas, cross-language consumers, feature flags, and multi-hop callers. Use `investigate-first` when git/PR history is needed to understand why something is shaped a certain way.
4. **Separate confirmed risks from cleared items**: Assign realistic likelihood and impact with `file:line` citations. Never invent callers or APIs; a search that finds nothing is still evidence.
5. **Prove the core safety fact**: Run a small script or test against the real code (stage throwaway probes under `/tmp` to keep the candidate repo clean unless a regression test was requested) and paste the observed output.
6. **Escalate wide or high-stakes changes**: For broad or high-risk diffs, request an independent read-only code review or targeted specialist review covering persisted-state upgrades, concurrency/state transitions, and delivery boundaries.

## Output Format

- **What it does**: Behavior changes, including non-obvious ones.
- **The one safety fact**: State it, name the certainty rung reached (1–5), and include the executed proof—or mark it **`UNPROVEN`**.
- **Confirmed risks**: Mechanism, `file:line`, likelihood, impact, and proof/check.
- **Cleared**: Paths checked and why they are safe.
- **Before merging**: Cheapest repro or test that catches the real bug (including any probe script run).
