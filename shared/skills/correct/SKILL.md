---
name: correct
description: >-
  Mine a repository for mistakes agents keep repeating and prevent each
  structurally: architecture first, then types/lints/CI naming the replacement,
  then behavioral tests, and docs last. Use for /correct or hardening a repo
  against recurring agent errors. Don't use for session telemetry or
  agent-config harness audits (use retro).
---

# Correct (`/correct` / `$correct`)

Find mistakes that keep recurring in this repository and change the repo so future agents cannot repeat them. Assume each contributor reads only the files it opens, copies the nearest example, and takes the shortest path that compiles.

## 1. Find Mistake Classes

Inspect recent commits, reverts, review comments, repository `AGENTS.md` / docs, and workaround comments. Group failures into classes. A pattern counts as a class once it has happened twice.

## 2. Fix at the Highest Level That Works

1. **Architecture**: Give each piece of state one owner and each task one supported path. Hide internals so invalid imports fail. Replace hand-synced lists with one source of truth. Delete dead code and legacy examples an agent would copy.
2. **Types, lint, or CI**: Make illegal states unrepresentable in types. Where bad code still compiles, add a lint or CI check whose error names the file, type, or function to use instead. If the pattern is already widespread, fail only on new occurrences.
3. **Behavioral tests**: Fix or delete tests that still pass when behavior breaks or fail when only internals change.
4. **Docs or agent rules (last)**: Use prose only for judgment calls that checks cannot enforce.

## 3. Fix and Prove

- Fix the highest-frequency classes in small verifiable commits.
- Prove each new check fails on a real past mistake before trusting it.
- Run the exact same check command locally and in CI.
- Record any exception on the offending line with a reason, an expiry date, and explicit human approval.

## 4. Maintain the Rule-to-Enforcer Table

Keep a compact table in the repository's agent instructions pairing each rule with what enforces it. When a correction hits a rule that already exists without enforcement, promote it to the highest level above in the same change. Drop a rule once the mistake is structurally impossible.

## Reply Format

Report each mistake class with:
- Evidence (commits, reviews, or `file:line`)
- Enforcement level chosen (architecture, type/lint/CI, test, or docs)
- Why a higher level did not apply
- Proof that each new check catches the past mistake
