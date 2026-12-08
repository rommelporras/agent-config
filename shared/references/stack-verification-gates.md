# Stack Verification Gates Reference

Run the matching gates for every stack touched by a change. Never silently skip a required gate due to a missing local binary—surface the gap prominently.

## Python 3.12+
- Use `uv` when present (never raw `pip`).
- Enforce strict type annotations and docstrings on public functions; avoid `print()` in library code.
- Run when configured:
  - `ruff check` (without `--fix` during read-only reviews)
  - `ruff format --check`
  - `mypy`
  - `pytest -q --tb=short`
  - `bandit`

## Bash
- Start scripts with `#!/usr/bin/env bash` and `set -euo pipefail`.
- Verify syntax with `bash -n <script>` and `shellcheck -S warning <script>` (when installed).
- In `grep`, pass `-e` before patterns that may begin with `-` and never combine `-P` with `-E`.

## Go 1.24+
- Standard library first (avoid premature interfaces or DI frameworks); wrap errors with `%w`; propagate `context.Context`.
- Bind security-sensitive filesystem checks to open descriptors (`openat`/`O_NOFOLLOW`/`fstat`/`statfs`) rather than path prefixes or `os.Root` alone.
- Verify with:
  - `unformatted="$(gofmt -l .)" && test -z "$unformatted"`
  - `go vet ./...`
  - `go test -race ./...`
  - `staticcheck ./...` and `govulncheck ./...` (when installed)

## TypeScript / React (Vite)
- Require `"strict": true` and `noUncheckedIndexedAccess` (no unexplained `any`, `@ts-ignore`, or unvalidated `as T` casts at API boundaries).
- Keep Next.js RSC/Server Action patterns out of Vite SPAs; guard async effects/requests against stale responses.
- Run security/browser suites against the compiled/embedded bundle rather than dev proxies (`tsc --noEmit`, `npm run build`, `eslint` without `--fix` during reviews).

## Frontend Browser Verification
- After web UI changes, verify the served/compiled app in a live browser at desktop (`1440x900`) and split-screen (`768x900`) viewports:
  - Zero console/CSP errors
  - Zero horizontal overflow
  - WCAG AA contrast
  - Visible `:focus-visible` rings
  - Valid heading/landmark semantics (`h1` -> `h2`, `<nav aria-label>`)
