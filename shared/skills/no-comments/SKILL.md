---
name: no-comments
description: >-
  Audit and strip unnecessary comments, commented-out code, and lazy lint/type
  suppressions, encoding real internal constraints into types, assertions, or
  tests. Triggered via /no-comments, "strip/audit comments", "clean up comment
  bloat", or post-refactor hygiene on target files or a git diff.
  Don't use for auditing agent-facing Markdown rules or docs (use retro).
---

# No-Comments Audit (`/no-comments` / `$no-comments`)

Every comment costs context tokens on every future read and rots silently unless enforced by code. Treat every comment and lint/type suppression as a suspect that must justify its tokens.

## Trigger & Scope

- Explicit `/no-comments` (or `$no-comments`), "strip/audit comments", "clean up comment bloat", or post-refactor comment and suppression hygiene.
- Scope to the requested file list, or default to changed files across `git diff <base>...HEAD`, staged (`git diff --cached`), unstaged, and untracked edits. Never touch unrelated files.

## Workflow

1. **Baseline Gate**: Run the touched stack's non-destructive test and lint gates (`shared/references/stack-verification-gates.md` or `spec-plan-critic/references/stack-verification-gates.md` in the active harness) before editing.
2. **Triage Every Comment & Suppression (Cite `file:line`)**:
   - **`KILL` (Delete Immediately)**:
     - Section banners (`# === Helpers ===`), step-by-step narration of self-describing code, commented-out code, comments restating types/names, and PR/review-history diaries (history belongs in `git log`, not source).
     - If unclear code needed narration, rename the identifier or extract a clear helper instead of keeping the comment.
     - For mixed code+comment lines, verify with a tokenizer/scan and explicitly mark entries `(inline)` so only the trailing `# ...` token is stripped and the executable statement is never deleted.
   - **`FIX ROOT & REMOVE SUPPRESSION`**:
     - Audit every `# type: ignore`, `# noqa`, `# nosec`, `// nolint`, `@ts-ignore`, `eslint-disable`, and `# shellcheck disable`.
     - Fix the underlying type/lint defect and delete the suppression (e.g., eliminate `SC2088` on literal `~/` shell test fixtures with `TILDE="~"`). Keep a suppression only with a narrow rule code and a 1-phrase external-constraint proof.
   - **`ENCODE & DELETE` (Internal Constraints)**:
     - When a comment warns `"IMPORTANT"`, `"do not remove"`, or `"must match X"`, trace callers and `git log -S` to verify whether the invariant still holds.
     - Add or offer the cheapest automated enforcement (type signature, assertion, unit test, or lint check). Once it passes, delete redundant prose.
     - Never delete a true safety, TOCTOU, or ordering invariant *before* its automated check exists; if encoding is out of scope, leave it intact and report it open.
   - **`REVIEW` (Unverified External Claims)**:
     - When a comment claims a rule of an external dependency, platform, vendor, or protocol that cannot be confirmed or refuted from source/docs, do not delete it—leave it intact and quote it verbatim under `REVIEW` with the rule it claims.
   - **`KEEP` (Protected & Non-Obvious Rationale)**:
     - Shebangs, legal copyright headers, PEP 723 `# /// script` headers, behavior-changing compiler/generator directives (e.g., `//go:build`, `//go:generate`, `//go:embed`, `# shellcheck source=...`—not lint/type suppressions, which follow `FIX ROOT`), and required public API docstrings/`go doc` summaries (trimmed of filler).
     - 1–2 line notes on external constraints we cannot change: hardware/OS/TOCTOU hazards, upstream cloud/CLI hook contracts (e.g., STDOUT injection and exit-code semantics), API quirks/limits, and RFC/protocol edge cases.
     - Brief rationale for domain invariants and non-obvious caller contracts when code or tests alone cannot convey why they matter.
3. **Post-Edit Verification**: Re-run the stack's non-destructive test and lint gates after all edits.

## Report Format

Summarize the audit concisely with exact `file:line` citations:
- **Comments deleted (`KILL`)**: count and files.
- **Suppressions eliminated (`FIX ROOT`)**: rule codes removed and root fixes applied.
- **Constraints encoded (`ENCODE & DELETE`)**: checks/tests/types added (plus any true invariants left open as out of scope).
- **Unverified external claims (`REVIEW`)**: comments retained pending external verification and the rule each claims.
- **Kept notes (`KEEP`)**: external-constraint notes retained and why.
- **Verification**: baseline and post-edit test/lint commands and results.
