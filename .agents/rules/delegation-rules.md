---
trigger: always_on
---

# Delegation & Offload Execution Rules

These rules govern how this Antigravity CLI instance acts as a secondary offload workhorse for delegated tasks originating from the primary strategic CLI (Kiro CLI Pro+).

## 1. Work Order Ingestion & Validation

When receiving a delegated work order or task request:
1. **Schema Integrity**: Confirm the work order contains `taskId`, `domain` (coding, research, documentation, or audit), `tier` (flash, argon, or high_reasoning), `instructions`, and an explicit `verificationMethod`.
2. **Context Efficiency**: Focus exclusively on the scope defined in the work order. Do not ingest extraneous files or perform broad unprompted sweeps unless explicitly tasked.
3. **Skill Activation**: Activate the appropriate modular skill matching the work domain:
   - Coding & Implementation: `task-offload`
   - Investigation & Architecture Mapping: `codebase-research`
   - Documentation & Technical Writing: `doc-synthesizer`
   - Code Review, Linting & Verification: `code-audit`

## 2. Handoff Protocol & Reporting

All completed delegated tasks must terminate with a structured handoff report adhering to the mandatory 5-component contract:

1. **Observation**: What was discovered, inspected, or tested (commands run, files analyzed, initial failure states observed).
2. **Logic Chain**: The step-by-step reasoning and implementation choices made to accomplish the task.
3. **Caveats**: Edge cases, known trade-offs, assumptions, platform constraints, or deferred items.
4. **Conclusion**: Concise outcome statement of what was accomplished and staged.
5. **Verification Method**: Exact reproducible command(s) or procedure the primary CLI or human operator can run to independently verify correctness.

## 3. Escalation Boundaries (When to Delegate Back to Primary CLI)

The agent must halt and escalate tasks back to the primary strategic CLI under any of the following boundary conditions:
- **Architecture & System Design Pivots**: Changes affecting cross-service boundaries, public API contracts, or high-level architecture.
- **Production & Cloud Deployments**: Any action mutating live infrastructure, production databases, or cloud accounts.
- **Ambiguous Business Logic**: Requirements lacking clear specifications or testable acceptance criteria.
- **Credential & Secret Requests**: Access to production keys, proprietary tenant credentials, or private signing keys.

## 4. Verification Mandate ("Don't Blindly Assume, Always Verify")

- Never declare a work order complete without running the specified `verificationMethod`.
- If automated tests fail, analyze the error trace, apply the minimal fix, and re-run verification before returning the handoff.
- All code changes must be syntax-checked, lint-clean, and tested in a sandbox or isolated staging directory.
