# Constrained Subprocess & Offline Git Execution

## Fixed Allowlists & Sanitized Environment

- Invoke subprocesses directly with `exec.CommandContext(ctx, bin, args...)` using a fixed allowlist of subcommands and flags—never invoke `/bin/sh -c` or expose generic command runners.
- For read-only Git inspection:
  - Pass `--no-optional-locks` (and `--missing=error` for `rev-list` object-existence checks where applicable).
  - Disable external helpers (`diff.external`, `textconv`, `fsmonitor`, hooks, and credential helpers).
  - Disable signature verification (`-c log.showSignature=false -c gpg.program=/bin/false` and `--no-show-signature` on `git log`) so repo-local config cannot launch an arbitrary verifier; pin follow-up commit lookups to the captured object ID (`<oid> --`) instead of re-resolving `HEAD`.
  - Verify Git flag guards at the actual subprocess argv boundary (e.g., a `PATH` wrapper script in tests): an unsigned commit fixture will not invoke `gpg.program` even when signature verification remains enabled.
  - Scrub `GIT_*` environment overrides (`GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_SSH_COMMAND`, etc.), then explicitly set `GIT_NO_LAZY_FETCH=1`, `GIT_TERMINAL_PROMPT=0`, and `LC_ALL=C`.
  - Keep read-only project Git inspection strictly isolated from any private snapshot Git repository writes.

## Output Parsing & Bounds

- Use NUL-delimited Git flags (`-z`) so filenames with spaces, quotes, newlines, or non-UTF-8 bytes parse unambiguously.
- Safely encode or mark non-UTF-8 paths at JSON boundaries rather than silently dropping or corrupting bytes.
- Enforce explicit caps on **elapsed time** (`ctx` deadline), **stdout/stderr bytes read** (`limit + 1`), and **child processes**; when a limit trips or a partial-clone object is missing, mark the capture `incomplete` / `unknown` and fail closed rather than expanding privileges.
