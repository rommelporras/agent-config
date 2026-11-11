# Code Audit & Verification Checklist Reference

This reference provides a rigorous checklist for static code analysis, security scanning, test verification, and adversarial edge-case analysis.

## Security & Sanitization Checklist
- [ ] **Hardcoded Secrets**: Ensure zero API keys, bearer tokens, private keys, or credentials exist in source code or configs.
- [ ] **Environment Protection**: Ensure `.env` and sensitive files are properly listed in `.gitignore`.
- [ ] **Path Traversal & Injection**: Validate that file paths and command arguments are sanitized against injection.
- [ ] **File Size Bounds**: Verify that all configuration and rule files adhere to the strict 24,000 bytes boundary.

## Adversarial & Boundary Verification
- [ ] **Boundary Conditions**: Test numeric limits (0, negative values, maximum integer bounds, off-by-one indices).
- [ ] **Empty & Null Inputs**: Assert proper error handling for empty strings, None/null arguments, and malformed inputs.
- [ ] **Negative Testing**: Ensure invalid inputs trigger expected exceptions or error responses rather than unhandled crashes.
- [ ] **Adversarial Stress**: Evaluate resource consumption under large payloads or malformed data streams.

## Quality & Linting Standards
- [ ] **Static Analysis**: Run linters (flake8, ruff, eslint, shellcheck) with zero errors.
- [ ] **Type Safety**: Verify static type checks (mypy, pyright, tsc) pass cleanly.
- [ ] **Test Coverage**: Run the unit and integration test suite to verify 100% passing tests.
