---
name: milestone-signoff
description: >-
  Milestone verification and review handoff workflow invoked as /milestone-signoff.
  Pins the exact candidate SHA or working-tree diff, runs the repository verification
  baseline plus independent invariant checks, records compact runtime vs. code-inspection
  evidence, and emits a copy-ready reviewer or continuation handoff prompt.
  Don't use for single-diff reviews (use diff-review or blast-radius).
---

# Milestone Signoff (`/milestone-signoff`)

Verify a milestone or fix against observable invariants, run the repository baseline plus targeted independent checks, and produce an unambiguous handoff or signoff verdict.

## 1. Pin the Candidate
1. Record the current branch (`git branch --show-current`) and full commit SHA (`git rev-parse HEAD`).
2. Check `git status --short` and `git diff`. If the candidate includes uncommitted edits or untracked files, capture the exact working-tree diff, apply it to an isolated disposable checkout (`mktemp -d`), and verify the target diff is present there before running checks—never review `HEAD` alone when the fix sits in the working tree.

## 2. Run Baseline & Independent Blocker Checks
1. **Full Repository Baseline**: Discover and run the repository's configured baseline verification suite from `Makefile`, `AGENTS.md`, `pyproject.toml`, or `package.json` (for example, `make vet test-go test-web test-privacy test-browser` or `(cd antigravity && ./setup.sh --validate && ./tests/run_tests.sh)`). Run hermetic/CI-parity checks with a scrubbed environment (`HOME=/nonexistent GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1`). Never silently skip a required suite due to a missing local tool—surface the gap explicitly.
2. **Release-Cut Cross-Package Sampling**: On release cuts, sample sibling callers/packages for each security primitive (confinement, locking, subprocess sanitization, HTTP/redaction boundaries) beyond the latest diff to verify no parallel path drifted.
3. **Independent Invariant Checks**: Choose at least one independent check per prior blocker or high-risk invariant from the change surface and failure history, delegating to the relevant 1–2 specialist reviewers with full context (candidate SHA/diff, exact spec sections, prior finding, fixture, and expected outcome):
   - **`upgrade-provenance-reviewer`**: Persisted records, schema defaults, repository identity, migrations, or historical evidence (real earlier writer + candidate reader with old and new records in one store).
   - **`state-transition-reviewer`**: Scope locks, authorization, revision checks, resource limits, or async editors (controlled intervening-operation test plus rejection persistence check).
   - **`delivery-boundary-reviewer`**: CLI, HTTP, browser, filesystem, clipboard, or export boundaries (inspect actual delivered bytes/metadata and filesystem state after a denied operation).

## 3. Record Evidence Compactly
Record the exact pinned commit SHA (and working-tree diff status), verification environment (runtime/tool versions and scrubbed-env vars), exact commands executed with exit codes/counts, and any unrun or skipped checks. Then present one table with one row per requirement:

| invariant | fixture and entry point | expected | observed | verdict |
|---|---|---|---|---|

- Verify each invariant at the final user-observable boundary (compiled browser UI, persisted file on disk, delivered artifact bytes, or filesystem state after a denied operation).
- Label every check explicitly as `[runtime]` or `[code inspection]` (if code inspection only, name the missing runtime check).
- List any unverified checks, skipped suites, or environment limits explicitly.

## 4. Return Decision & Copy-Ready Handoff
- **Hard Gate**: A green baseline suite cannot close a finding whose independent fixture still fails or was skipped.
- **For an Implementation Handoff**:
  - Finish with **`Ready for independent review`** (explicitly distinguished from release signoff).
  - State the pinned SHA/diff, requirements tested, independent observations, and anything unverified.
  - Match the review handoff to the active harness mode surfaced by `SessionStart`: in `AGY-only`, invoke `code-auditor` / specialist subagents directly via `invoke_subagent` and emit a copy-ready fresh-session prompt only when the user explicitly asks for a new-session handoff; in cross-harness modes (`AGY+Codex`: Codex `reviewer` using `$spec-plan-critic` / `$diff-review`; `AGY+Claude`: Claude `code-reviewer` / peer review), end with a **copy-ready prompt** containing the exact candidate SHA/diff, spec sections, fixtures run, and specific boundary checks to verify.
- **For a Signoff Review**:
  - Finish with **`PASS`** or **`BLOCKED`**.
  - If **`BLOCKED`**, cite exact `file:line` findings and end with a **copy-ready continuation prompt** for the implementing agent to fix and re-verify.
  - If **`PASS`**, state the verified release candidate SHA and residual risks/unverified items (if any).
