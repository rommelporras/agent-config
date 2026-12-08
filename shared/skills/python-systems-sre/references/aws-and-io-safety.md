# AWS SDK, Bounded I/O & CLI Operational Safety

Load this reference when writing or reviewing AWS SDK (`boto3`/`botocore`), HTTP client calls, subprocess execution, or interactive CLI prompts.

## Boto3 Resilience & Typing

- Pass a shared `botocore.config.Config(connect_timeout=10, read_timeout=30, retries={"max_attempts": 3, "mode": "standard"})` across all client and resource factories.
- Install and type-check `boto3-stubs[...]` extras for every instantiated AWS service client so `mypy` catches invalid parameters and response field assumptions.
- Never log raw credentials, session tokens, or unredacted environment dictionaries.

## AWS SSO Ergonomics

- Prefer shared `[sso-session]` profile configuration over legacy duplicated SSO blocks.
- Catch `botocore.exceptions.TokenRetrievalError` and `ClientError` SSO/expired-token error codes (`ExpiredTokenException`, `ExpiredToken`, `UnauthorizedSSOTokenError`) explicitly instead of swallowing broad exceptions.
- Support interactive auto-login (`aws sso login --profile <profile>` with explicit `timeout=` + retry) **only** when `sys.stdin.isatty()` is true; in headless or CI environments, fail fast with a non-zero exit code and an actionable message.

## Bounded External I/O

- Pass an explicit `timeout=` on every `subprocess.run`, `subprocess.Popen.wait`, `requests.*`, `httpx.*`, and `urllib.request.urlopen` call.
- Invoke subprocesses as argument lists with `shell=False`—never interpolate untrusted strings into a shell command.
- Keep TLS verification enabled (`verify=True`) by default; allow disabling only via an explicit `--insecure` CLI opt-in that emits a visible warning.
- Never fall back to world-writable `/tmp` for executable scripts, caches, or JS/frontend assets.

## CLI Operational Safety

- Guard interactive confirmation prompts (`input(...)`) against non-TTY `stdin` (`sys.stdin.isatty()`) and handle both `EOFError` and `KeyboardInterrupt` cleanly.
- Support `--dry-run` on mutating operations so operators can preview planned changes without side effects.
- Always exit non-zero (`sys.exit(1)`) when any batch item fails or trips a circuit breaker—never mask partial failures with exit code `0`.
