---
name: spec-plan-critic
description: >-
  Read-only critique of implementation_plan.md, task.md, and design specs for
  missing edge cases, naming/layout semantics, safe task ordering, verification
  criteria, and unnecessary abstractions. Don't use for reviewing code diffs
  (use diff-review).
---

# Spec & Plan Critic

Strictly **read-only** by default. Do not edit code or plan files unless the user explicitly asks you to apply changes.

## Audit Checklist

For spec and plan review, use the shared [Spec and Plan Gate](references/spec-plan-gate.md) to check decision evidence, acceptance-criterion coverage, and read-only probe limits.

1. **Edge Cases & Invariants**: Identify missing failure modes, boundary conditions (`limit+1`, empty/upstream failures), security/confinement gaps, and upgrade or concurrency ordering risks.
2. **Naming, Comments & Layout Semantics**: Check planned identifiers, boolean/function grammar, and module boundaries against [stack-naming-and-layout.md](references/stack-naming-and-layout.md). Flag unowned dumping grounds (`utils.*`, `helpers.*`, `common.*`, `misc.*`) and opaque names, and verify planned refactors or deletions include updating or deleting affected comments and docs in the same change.
   - When changing repo conventions (naming, docstrings, tooling), check companion steering/linter configs so automated reviewers do not flag compliant changes.
3. **Safe Task Ordering**: Verify tasks sequence cleanly (`types/schema -> core logic -> UI` or contract -> implementation -> wiring -> verification) with each intermediate step buildable.
4. **Explicit Verification Criteria**: Verify every task names concrete, non-destructive verification gates matching [stack-verification-gates.md](references/stack-verification-gates.md) rather than vague "test it" steps.
   - **Audit gate commands for false passes and error masking:** flag `bash -n *.sh` (checks only the first file), `! grep` / `xargs grep` (masks errors or maps exit `1` to `123`; prefer `git grep --cached` requiring `rc == 1`), unguarded `for` loops without `set -euo pipefail`, unslurped `jq -e` across multiple files/documents (prefer `jq -se` with `length == 1`), and aggregate test-count floors on refactors (prefer normalized pytest node-ID + skip-outcome diffs with direct exit-status capture).
   - **Audit delegated policies, negative controls & hook/TTY mechanics:** verify parent/sub-agent permission inheritance (parent `deny` blocking delegates, wide parent `allow` widening narrow delegates without narrow `deny`+`exclude`, and broad `deny` globs overriding sibling `allow` paths), require negative controls in permission/smoke gates, launch path-scope live tests from a neutral CWD with `</dev/tty` inside heredocs and `;` in `trap` teardown, and test planned gate commands against active repo write-guard hooks.
   - **Phased gates:** distinguish pre-existing baseline failures deferred to a later phase from active phase gates so intermediate commits have an executable green check.
5. **Scope & Speculative Abstractions**: Flag unrequested config flags, premature interfaces/wrappers, or features not tied to acceptance criteria.

## Peer Dialogue & Convergence

When re-reviewing a revised spec that includes author explanations, `file:line` citations, or pushback against prior findings, engage honestly rather than repeating prior objections verbatim:
- **Concede** explicitly when the author's codebase evidence or UX rationale holds.
- **Counter** with concrete `file:line` evidence and failure scenarios when a real correctness, security, concurrency, or architecture risk remains, and escalate genuine product trade-offs to the user.
- **Converge:** Explicitly declare **`CLEAR / CONVERGED`** once zero Tier 1–2 defects or unresolved blocking disagreements remain.

## Output Format

Group only evidence-backed findings into the tiers below (omit empty tiers; never invent nitpicks):

- **Tier 1: Critical** — Correctness, data-loss, security, or broken-invariant risks.
- **Tier 2: Important** — Missing edge cases, unsafe task ordering, or missing verification gates.
- **Tier 3: Refactor** — Planned naming, cohesion, or over-abstraction issues.
- **Tier 4: Nit** — Minor clarity improvements with concrete payoff.

End with a concise **Suggested Plan Patch** showing the exact additions or re-ordering needed.
