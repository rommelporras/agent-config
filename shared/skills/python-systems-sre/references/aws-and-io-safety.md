# AWS SDK, Bounded I/O & CLI Operational Safety

Load this reference when writing or reviewing AWS SDK (`boto3`/`botocore`), HTTP client calls, subprocess execution, or interactive CLI prompts.

## Boto3 Resilience & Typing

- Pass a shared `botocore.config.Config(connect_timeout=10, read_timeout=30, retries={"max_attempts": 3, "mode": "standard"})` across all client and resource factories.
- Install and type-check `boto3-stubs[...]` extras for every instantiated AWS service client so `mypy` catches invalid parameters and response field assumptions.
- Follow pagination (`nextToken` / paginators) on every `list_*` call and chunk `describe_*` inputs to AWS batch limits (e.g., 100 tasks for `ecs.describe_tasks`, 10 services for `ecs.describe_services`).
- Never log raw credentials, session tokens, or unredacted environment dictionaries.

## AWS SSO Ergonomics

- Prefer shared `[sso-session]` profile configuration over legacy duplicated SSO blocks.
- Catch `botocore.exceptions.TokenRetrievalError` and `ClientError` SSO/expired-token error codes (`ExpiredTokenException`, `ExpiredToken`, `UnauthorizedSSOTokenError`) explicitly instead of swallowing broad exceptions.
- Support interactive auto-login (`aws sso login --profile <profile>` with explicit `timeout=` + retry) **only** when `sys.stdin.isatty()` is true; in headless or CI environments, fail fast with a non-zero exit code and an actionable message.

## Bounded External I/O

- Pass an explicit `timeout=` on every `subprocess.run`, `subprocess.Popen.wait`, `requests.*`, `httpx.*`, and `urllib.request.urlopen` call.
- Invoke subprocesses as argument lists with `shell=False`—never interpolate untrusted strings into a shell command.
- Keep TLS verification enabled (`verify=True`) by default; allow disabling only via an explicit CLI-only `--insecure` opt-in (excluded from YAML/config-file merge field sets) that emits a visible warning and propagates to every HTTP probe caller (monitors, retry loops, and final probes).
- For stdlib HTTPS downloads without Bandit `B310`, prefer `http.client.HTTPSConnection(..., timeout=...)` with `Accept-Encoding: identity`; reject any `Transfer-Encoding` header (`resp.chunked` or `get_all("Transfer-Encoding")`), require exactly one positive integer `Content-Length <= MAX_BYTES` and exact byte-length + UTF-8 validation before atomic temp-file + `Path.replace` publish.
- In parallel `subprocess.Popen` schedulers, check `proc.poll() is not None` before classifying a deadline breach as a timeout; remove timed-out children from the scheduling list once while retaining them in cleanup/SIGINT ownership (`active_procs`) until reaped, and catch `TimeoutExpired` inside bounded `finally:` cleanup so cleanup never overrides the intended exit status.
- Never fall back to world-writable `/tmp` for executable scripts, caches, or JS/frontend assets.

## CLI Operational Safety

- Guard interactive confirmation prompts (`input(...)`) against non-TTY `stdin` (`sys.stdin.isatty()`) and handle both `EOFError` and `KeyboardInterrupt` cleanly.
- Support `--dry-run` on mutating operations so operators can preview planned changes without side effects.
- Always exit non-zero (`sys.exit(1)`) when any batch item fails or trips a circuit breaker—never mask partial failures with exit code `0`.
- Guard **every** mutating API call (and any pre-mutation logging/lookup boundary) with a centralized cancellation (`stop_event`) check, and restore any temporary state (e.g., scale-up) before exiting on cancellation.
- Treat failed state-restoration / rollback calls as run failures (non-zero exit, halt further mutations)—never log-and-continue as success.
- When confining CLI file inputs to a workspace directory, reject absolute paths (`Path.is_absolute()`) in addition to checking `resolve().is_relative_to(root)`, and keep caller-supplied relative paths unmutated in logged/echoed output to avoid leaking local checkout paths.

## Operational Bash & AWS CLI Wrappers

- Hold an exclusive sidecar `flock` across mutating read → schema/target-identity validation → AWS calls → atomic `mktemp`+`mv` commit (keep `--dry-run` free of state and lock writes). Never deregister an out-of-band AWS Auto Scaling target (deletes unmanaged policies/scheduled actions)—fail closed as drift and retain the snapshot.
- Never pipe AWS CLI into `mapfile < <(...)` under `set -euo pipefail` (masks producer exit status). Capture raw JSON first and validate with `jq -sce` (single JSON object, typed array, and explicit absent-or-empty checks like `((has("failures") | not) or ((.failures | type == "array") and (.failures | length == 0)))` rather than `(.failures // []) | length == 0`).
