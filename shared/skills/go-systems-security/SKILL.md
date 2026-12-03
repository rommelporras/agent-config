---
name: go-systems-security
description: >-
  Implements, reviews, and hardens security-critical Go 1.24+ systems code:
  filesystem confinement, cross-process file locking, bounded subprocess/Git
  execution, and loopback HTTP isolation.
---

# Go Systems & Security

Follow Effective Go and the Google Go Style Guide with a standard-library-first modular monolith approach. Avoid premature interfaces, repository/factory boilerplate, or dependency injection frameworks.

## Core Conventions

- **Errors & Context**: Return explicit errors; wrap with `%w` where callers inspect causes; propagate `context.Context` for cancellable I/O and subprocesses.
- **Logging & Dependencies**: Use `log/slog` without logging raw secrets, request bodies, or sensitive file contents; justify every new `go.mod` dependency.
- **Testing**: Write table-driven subtests, `httptest` server/middleware tests, `t.TempDir()` fixtures, and fuzz tests (`go test -fuzz`) for parsers and path/header canonicalizers.

## References (Load Only When Relevant)

- Filesystem confinement, `openat`/`statfs`, cross-process locking, and atomic restore: [linux-fs-toctou.md](./references/linux-fs-toctou.md)
- Offline allowlisted Git/subprocess execution and byte/time bounds: [subprocess-git.md](./references/subprocess-git.md)
- Loopback HTTP authority, browser isolation, CSP, and server limits: [http-loopback-security.md](./references/http-loopback-security.md)

## Verification Gates

Run before reporting completion with a scrubbed hermetic environment (`HOME=/nonexistent GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GOCACHE=/tmp/go-build XDG_CACHE_HOME=/tmp/xdg-cache` when OS sandboxing or clean CI parity applies; `staticcheck` and `govulncheck` require writable `GOCACHE` and `XDG_CACHE_HOME`). Keep analyzer versions aligned with the Go toolchain (e.g., Go `1.27+` requires `staticcheck >= v0.8.2` and `govulncheck >= v1.10.0`; `govulncheck@v1.1.4` panics on Go 1.27 AST):

```bash
unformatted="$(gofmt -l .)" && test -z "$unformatted"
go vet ./...
GOMODCACHE="${GOMODCACHE:-$(go env GOMODCACHE)}" HOME=/nonexistent GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GOCACHE=/tmp/go-build go test -race -count=1 ./...
# When installed (provide writable GOCACHE and XDG_CACHE_HOME under HOME=/nonexistent):
GOMODCACHE="${GOMODCACHE:-$(go env GOMODCACHE)}" HOME=/nonexistent GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GOCACHE=/tmp/go-build XDG_CACHE_HOME=/tmp/xdg-cache staticcheck ./...
GOMODCACHE="${GOMODCACHE:-$(go env GOMODCACHE)}" HOME=/nonexistent GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GOCACHE=/tmp/go-build XDG_CACHE_HOME=/tmp/xdg-cache govulncheck ./...
HOME=/nonexistent GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GOCACHE=/tmp/go-build XDG_CACHE_HOME=/tmp/xdg-cache govulncheck -mode=binary "./bin/${APP_BIN:?set APP_BIN}"
```
