---
name: code-audit
description: Use this skill for static code analysis, security scanning, linting verification, and running unit test suites.
---

# Code Audit & Verification Skill

This skill provides procedures for static code analysis, linting, test suite execution, security scanning, and adversarial verification. For delegation principles, consult the [Architecture Guide](../../docs/architecture-guide.md) and [Task Delegation Guide](../../docs/task-delegation-guide.md).

## Audit & Verification Procedures

When performing code reviews, pre-commit checks, or executing offloaded audit work orders:

### 1. Static Analysis & Linting Sweeps
- Run static analysis tools (`ruff`, `flake8`, `shellcheck`, `eslint`) across target workspaces.
- Check compliance with project-specific formatting and naming conventions.
- Delegate intensive or repetitive analysis sweeps to the `code-auditor` subagent.

### 2. Automated Test Suite Execution
- Execute existing unit and integration test runners (`pytest`, `unittest`, `npm test`).
- Assert zero failing tests, zero unhandled warnings, and full test suite stability.
- Verify test coverage thresholds for all newly staged code changes.

### 3. Security & Secret Scanning
- Perform regex and entropy sweeps across the repository for hardcoded secrets, tokens, API keys, or private keys. Consult the [Audit Checklist](references/audit-checklist.md) for verification criteria.
- Validate permission configurations, file modes, and shell command escape vulnerabilities.
- Confirm complete isolation from external host credentials and environment variables.

### 4. Adversarial & Boundary Testing
- **Edge Case Analysis**: Test boundary conditions (empty files, boundary sizes, null values, malformed JSON).
- **Negative Testing**: Validate that invalid arguments and unauthorized operations fail gracefully and securely.
- **Rule Limits**: Enforce strict size limits (all rule files must remain <= 24,000 bytes).

### 5. Audit Report Formulation
Synthesize findings into an actionable audit report:
1. Executive Summary & Verification Verdict (PASS / FAIL)
2. High-Severity & Security Findings (must be 0 for passing gate)
3. Linting, Quality & Best-Practice Observations
4. Reproduction Steps & Fix Recommendations
