---
name: semantic-review-refactor
description: >-
  Read-only semantic code review separating required defects (Tier 1-2) from
  optional readability recommendations (Tier 3-4) with file:line evidence.
---

# Semantic Review

Strictly **read-only**. Inspect code and diff context before judging, cite `file:line` for every finding, and never invent nitpicks.

## Review Rubric

- **Tier 1: Critical** — Bugs, security/boundary flaws, data loss, race/ordering defects.
- **Tier 2: Important** — Missing edge-case handling, broken contracts, missing regression tests, failing verification gates, or stale/misleading comments that contradict behavior or safety.
- **Tier 3: Refactor** — Readability, cohesion, or naming issues checked against [stack-naming-and-layout.md](references/stack-naming-and-layout.md), plus redundant or self-narrating comments on self-describing code. Treat deep nesting, `> 300`-line files, and naming preferences as investigation signals, never arbitrary split mandates.
- **Tier 4: Nit** — Minor local clarity tweaks.

Omit empty tiers. Escalate back to the parent session or hand off to `$surgical-patch` / `$safe-refactor` when edits are needed.

## Non-Mutating Verification Rules

When running static checks during review, consult [stack-verification-gates.md](references/stack-verification-gates.md) and use non-mutating options only:
- `ruff check` (never `--fix`), `mypy`, `go vet ./...`, `tsc --noEmit`, `eslint` (never `--fix`, using `/tmp` caches if needed).
- Never install packages, access the network, or update test snapshots.
- Confirm with `git status --short` that tracked files remain untouched after a read-only review.
