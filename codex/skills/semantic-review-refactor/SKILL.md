---
name: semantic-review-refactor
description: >-
  Semantic code review and controlled readability refactoring. Separates
  required defects (Tier 1-2) from optional readability improvements (Tier 3-4)
  with file:line evidence. Read-only by default.
---

# Semantic Review & Refactor

Strictly **read-only** by default. Inspect code and diff context before judging, cite `file:line` for every finding, and never invent nitpicks.

## Operating Modes

1. **Read-Only Review (Default)**: Do not edit files. Report findings only.
2. **Surgical Bug Fix**: When authorized to fix defects only, follow `surgical-patch`—fix only Tier 1/2 bugs and report Tier 3 notes without touching unrelated code.
3. **Scoped Readability Refactor**: When authorized to refactor specific files/symbols, follow `safe-refactor` and `verify-and-stop`—apply only approved Tier 3 changes with before/after verification.
4. **Explicit Broad Remediation**: Only when the user explicitly authorizes applying all Tiers 1–3, apply changes in small verified batches and output a rename/move table.

## Review Rubric

- **Tier 1: Critical** — Bugs, security/boundary flaws, data loss, race/ordering defects.
- **Tier 2: Important** — Missing edge-case handling, broken contracts, missing regression tests, failing verification gates, or stale/misleading comments that contradict behavior or safety.
- **Tier 3: Refactor** — Readability, cohesion, or naming issues checked against [stack-naming-and-layout.md](references/stack-naming-and-layout.md), plus redundant or self-narrating comments on self-describing code. Treat deep nesting, `> 300`-line files, and naming preferences as investigation signals, never arbitrary split mandates.
- **Tier 4: Nit** — Minor local clarity tweaks.

## Non-Mutating Verification Rules

When running static checks during review, consult [stack-verification-gates.md](references/stack-verification-gates.md) and use non-mutating options only:
- `ruff check` (never `--fix`), `mypy`, `go vet ./...`, `tsc --noEmit`, `eslint` (never `--fix`, using `/tmp` caches if needed).
- Never install packages, access the network, or update test snapshots.
- Confirm with `git status --short` that tracked files remain untouched after a read-only review.
