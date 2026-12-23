# AWS SDK, Bounded I/O & CLI Operational Safety

Load this reference when writing or reviewing AWS SDK (`boto3`/`botocore`), HTTP client calls, subprocess execution, or interactive CLI prompts.

## Boto3 Resilience & Typing

- Pass a shared `botocore.config.Config(connect_timeout=10, read_timeout=30, retries={"max_attempts": 3, "mode": "standard"})` across all client and resource factories.
- Install and type-check `boto3-stubs[...]` extras for every instantiated AWS service client so `mypy` catches invalid parameters and response field assumptions.
- Follow pagination (`nextToken` / paginators) on every `list_*` call and chunk `describe_*` inputs to AWS batch limits (e.g., 100 tasks for `ecs.describe_tasks`, 10 services for `ecs.describe_services`).
- Never log raw credentials, session tokens, or unredacted environment dictionaries.
- Arm rollback/restore guards **before** mutating AWS calls (e.g., temporary scale-up) and disarm only on an **unretried** deterministic non-5xx `ClientError` (`HTTPStatusCode < 500` and `ResponseMetadata.RetryAttempts == 0`). Treat `BotoCoreError`, HTTP 5xx, and any retried `ClientError` (`RetryAttempts > 0`, where an earlier attempt may have applied the change before timing out) as ambiguous—restore state once and fail closed without downtime fallback.

## AWS SSO Ergonomics

- Prefer shared `[sso-session]` profile configuration over legacy duplicated SSO blocks.
- Catch `botocore.exceptions.TokenRetrievalError` and `ClientError` SSO/expired-token error codes (`ExpiredTokenException`, `ExpiredToken`, `UnauthorizedSSOTokenError`) explicitly instead of swallowing broad exceptions.
- Support interactive auto-login (`aws sso login --profile <profile>` with explicit `timeout=` + retry) **only** when `sys.stdin.isatty()` is true; in headless or CI environments, fail fast with a non-zero exit code and an actionable message.

## Bounded External I/O

- Pass an explicit `timeout=` on every `subprocess.run`, `subprocess.Popen.wait`, `requests.*`, `httpx.*`, and `urllib.request.urlopen` call.
- Invoke subprocesses as argument lists with `shell=False`—never interpolate untrusted strings into a shell command.
- Keep TLS verification enabled (`verify=True`) by default; allow disabling only via an explicit CLI-only `--insecure` opt-in (excluded from config merge sets and explicitly rejected if present in YAML/config files) that emits a visible warning and propagates to every HTTP probe caller (monitors, retry loops, and final probes).
- For stdlib HTTPS downloads without Bandit `B310`, pin exact asset versions and prefer `http.client.HTTPSConnection(..., timeout=...)` with `Accept-Encoding: identity`; reject any `Transfer-Encoding` header (`resp.chunked` or `get_all("Transfer-Encoding")`), require exactly one `Content-Length <= MAX_BYTES` trimmed of RFC 9110 §5.6.3 OWS only (`strip(" \t")`) and validated as ASCII digits (`isascii() and isdigit()`) before `int()`, exact byte-length + SHA-256 + UTF-8 validation before atomic temp-file + `Path.replace` publish, and re-verify SHA-256 on cached file reads.
- In parallel `subprocess.Popen` schedulers, spawn workers in dedicated process groups (`start_new_session=True`) and keep real leaders **unreaped** via `os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)` until descendant cleanup finishes—never call `os.killpg` on an already-reaped `Popen` (a recycled same-user PGID or its orphaned child could be signaled). Treat `PermissionError` in `os.killpg(pgid, 0)` as not-owned (`False`), prune reaped entries from `active_procs` inside `SIGINT` handlers before `sys.exit`, share one post-`SIGKILL` reap deadline (`reap_deadline = time.monotonic() + min(1.0, grace_seconds)`) across all unreaped children, and fail closed (`True`) in non-`/proc` `ps` descendant fallbacks on `TimeoutExpired`, `OSError`, `returncode != 1`, or non-empty `stderr` (test with a real `SIGTERM`-ignoring grandchild and recycled-PGID probe). At the deadline, use the same non-reaping `waitid` check. Classify a timeout only if no exit was observed. While retaining group ownership, avoid `poll()` and `wait()` because they can reap the leader. Treat `ChildProcessError` as loss of ownership and skip group signalling. Reap the leader after descendant cleanup. Remove timed-out children from the scheduling list once while retaining them in cleanup/SIGINT ownership (`active_procs`) until reaped, and catch `TimeoutExpired` inside bounded `finally:` cleanup so cleanup never overrides the intended exit status.

  For a regression check, start a synthetic leader in its own session with a same-group grandchild that ignores `SIGTERM`. Wait for the grandchild to report readiness before the leader exits. Observe that exit twice with `WNOWAIT`, then verify bounded cleanup escalates to `SIGKILL` and reaps the leader only after group signalling ends. Use a negative control with a reaped leader and assert the signal wrapper receives no call for that group. Run this in isolation with a hard timeout. This repository documents the scenario and does not provide a scheduler fixture.

- For POSIX deadline-cancelled request workers (e.g., bounding synchronous DNS or exec-auth helpers), prefer direct `os.fork()` + `os.pipe()` over `multiprocessing.get_context("fork").Process` (which leaks 4 pipe FDs on `EAGAIN` and implicitly reaps on `.exitcode`). Defer Python's `SIGINT` handler (never `pthread_sigmask(SIG_BLOCK)`, which leaks into children) across `os.fork()` (child resets `SIG_DFL` and exits via `os._exit`), happy-path `os.waitpid() + reaped = True`, and the entire `finally:` teardown so `SIGINT` never orphans a worker, signals a reaped PGID, or leaks pipe FDs.
- Do not rely on generated Kubernetes/OpenAPI SDK model deserialization for safety gates or pre-delete lookups: the `kubernetes` SDK coerces JSON `"ready": "false"` to `True`, passes naive timestamps that crash against `datetime.now(UTC)`, and can return `None` from `urllib3.HTTPResponse.data` on empty responses. Fetch raw bytes (`_preload_content=False`), verify `isinstance(raw_bytes, bytes)`, parse JSON directly, require strict `type(ready) is bool`, timezone-aware `datetime` (`tzinfo` and `utcoffset()` non-None), and a non-empty `str` UID before sending `DELETE`.
- Never fall back to world-writable `/tmp` for executable scripts, caches, or JS/frontend assets.

## CLI Operational Safety

- Guard **every** interactive confirmation prompt (`input(...)`) via a shared helper checking non-TTY `stdin` (`sys.stdin.isatty()`) and catching `EOFError` to exit **non-zero** with an actionable `-y`/`--yes` hint so unattended automation never mistakes a skipped mutation for success (keep exit `0` only for explicit interactive `"no"` or `KeyboardInterrupt`); grep for bare `input(` across the file when hardening.
- Support `--dry-run` on mutating operations so operators can preview planned changes without side effects.
- Always exit non-zero (`sys.exit(1)`) when any batch item fails or trips a circuit breaker—never mask partial failures with exit code `0`.
- Guard **every** mutating API call (and any pre-mutation logging/lookup boundary) with a centralized cancellation (`stop_event`) check, and restore any temporary state (e.g., scale-up) before exiting on cancellation.
- Treat failed state-restoration / rollback calls as run failures (non-zero exit, halt further mutations)—never log-and-continue as success, and combine earlier health/circuit-breaker failure reasons with any rollback failure in the final error instead of letting one mask the other.
- When confining CLI file inputs to a workspace directory, reject absolute paths (`Path.is_absolute()`) in addition to checking `resolve().is_relative_to(root)`, and keep caller-supplied relative paths unmutated in logged/echoed output to avoid leaking local checkout paths.

## Operational Bash & AWS CLI Wrappers

- Hold an exclusive sidecar `flock` across mutating read → schema/target-identity validation → AWS calls → atomic `mktemp`+`mv` commit (keep `--dry-run` free of state and lock writes). Enforce a **two-sided** AWS Auto Scaling drift guard (never deregister an out-of-band created target—deletes policies/scheduled actions—and never silently recreate an out-of-band removed target; fail closed and retain snapshot), and verify `original_min <= desiredCount <= original_max` when a scalable target is active.
- In Bash cleanup and heredocs: chain independent teardown steps in `trap '...' EXIT` with `;` (never `&&`, which skips later cleanups on error), and attach `</dev/tty` to any interactive CLI launched inside `bash <<'EOF'` so child processes do not swallow remaining heredoc lines as stdin.
- Never pipe AWS CLI into `mapfile < <(...)` under `set -euo pipefail` (masks producer exit status). Capture raw JSON first and validate with `jq -sce` (single JSON object, typed array, and explicit absent-or-empty checks like `((has("failures") | not) or ((.failures | type == "array") and (.failures | length == 0)))` rather than `(.failures // []) | length == 0`).
