---
name: checkpointed-code-audit
description: >-
  Use only when explicitly asked to run or resume a checkpointed code audit,
  or on /checkpointed-code-audit or $checkpointed-code-audit. Audit a target
  folder read-only and record evidence and a parity plan in one resumable spec.
---

# Checkpointed Code Audit

Run only on explicit invocation. Normal coding, quick reviews, and incidental cleanup do not activate this skill.

Require `target_folder` and `output_spec_path` (`spec.md`), with optional `context_docs[]`. Validate paths and resolved ancestors against the authorized workspace before opening them. Reject unintended symlinks, including in target traversal. Read the supplied context and repo conventions. Create or update only `output_spec_path`. Keep code, tests, configs, and other docs read-only.

After path validation, check the output spec first. Start from the [checkpoint template](references/checkpoint-spec.md) if absent. Record the scope, revision, and relevant worktree state. Skip `DONE` phases and resume at the first `IN_PROGRESS` or `PENDING` phase. On scope or revision drift, record what changed and reopen only affected conclusions. Save after each phase and during large phases, including `Files Covered`, `Next Exact Step`, and `Pending Host Commands`.

## Phases

1. **Inventory & Execution Flows.** Map owned files, entry points, public interfaces, state transitions, and test commands. Skip vendored, generated, build, and cache directories. Use native AST or syntax tools where useful and trace flows to observable outputs across the stacks present, including Python, TypeScript/Next.js, Go, and Bash.
2. **Cohesion, Duplicates & Signal-Only Comments.** Distinguish God Objects that mix responsibilities from harmless declarative files. Classify duplicates as `EXTRACT_NOW` or `KEEP_SEPARATE` using ownership and caller contracts. Cite `file:line` and classify comments as `DELETE` for noise, `FIX_IMMEDIATELY` for misleading or unjustified comments or suppressions, and `KEEP` for directives, domain invariants, or non-obvious contracts. Refer remediation to [no-comments](../no-comments/SKILL.md).
3. **Test Reality Check.** Run repo-owned test, lint, and typecheck commands under the write boundary. Use isolated execution for transient outputs when available. Record commands and exact pass/fail/skip counts as reported. Audit over-mocking, weak assertions, skips, network exemptions, and temporary-file leaks. Record sandbox-blocked checks separately with their exact host commands. Preserve guards and real test behavior. Record missing counts when a command never starts.
4. **Safe-Split & Behavioral Parity Plan.** Classify proposals as `SAFE_NOW`, `DEFER_POST_MERGE`, or `LEAVE_ALONE`. For each split, name the public contracts, behavior and ordering to preserve, and required characterization tests. Keep each split within 2–4 cohesive modules and leave cohesive files intact.
5. **Compact Handoff Summary.** Keep the summary under 45 lines inside the spec. Include revision, evidence, decisions, verification gaps, and the exact first action for Antigravity or Codex. Optional independent checks use an existing read-only reviewer role within the same scope.
