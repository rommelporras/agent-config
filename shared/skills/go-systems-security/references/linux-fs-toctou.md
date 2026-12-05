# Linux Filesystem Confinement, Locking & TOCTOU Hardening

## Descriptor-Bound Operations

- Never rely on string-prefix path checks (`strings.HasPrefix`) or `os.Root` alone for security-critical confinement—`os.Root` still permits contained symlinks and mount crossings.
- Walk untrusted relative segments descriptor-by-descriptor using `openat` (`O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK`, adding `O_DIRECTORY` for directories, or `O_PATH | O_NOFOLLOW | O_CLOEXEC` for metadata-only classification) so opening an unknown leaf cannot block on a FIFO before `Fstat` checks (`dev`, `ino`, `nlink`, `mode`).
- Check the underlying filesystem type on the **opened leaf file descriptor** via `fstatfs` (e.g., distinguish WSL ext4 from Windows `9p`/`drvfs`) rather than trusting mount-table prefixes.
- Enforce exact modes (`0700` dirs, `0600` files) on private state, reject `nlink > 1` hard-linked restore targets, and reject FIFOs, sockets, devices, and symlink cycles.
- Filter excluded or removed entities by live registry ID **before** opening their retained artifact directories (checkpoints, handoffs, cache digests) so malformed or permissive archived files cannot break active readers for live siblings; test with a live sibling alongside malformed archived records.

## Bounded Reads & Symlink Accounting

- Enforce size and count caps by reading `limit + 1` bytes so oversized inputs fail closed instead of silently truncating.
- Charge `readlink` / symlink target reads against the same inspection byte budget and never perform uncharged rereads of the same target.
- Keep full totals separate from truncated display lists (`files_total` vs. `files_truncated`).

## Cross-Process Locking & Atomic Writes

- Hold an `flock`-backed per-scope `.lock` file (verified against pinned `dev`/`ino`) across the entire read-modify-write cycle.
- Acquire multi-scope locks in one canonical order (e.g., canonical lexicographical order such as `scope-a` before `scope-b`) to prevent deadlocks and cross-scope races.
- Write updates to a sibling temp file (`O_CREAT|O_EXCL`), `fsync` the temp file, replace atomically via `Renameat` / `os.Rename`, and then `fsync` the parent directory where required.
- Under the lock, re-verify live registration **before** creating directories or mutating state, and run final target parent/inode/hash rechecks **inside** the lock held across the final `Renameat`.
- Test lock-contention TOCTOU with deterministic channel synchronization (trigger the concurrent edit only after the operation requests the final lock) rather than `time.Sleep`, and bound concurrent-writer waits with timeouts plus `defer close(release)` to prevent goroutine leaks on failure.

## Pre-Backup Rejection & Dual-Store Publish

- On restore workflows, verify every eligibility, revision, expiry, hash, `statfs`, and secret-scan check **before** writing any pre-restore backup to the snapshot store.
- Scan the **exact bounded preimage/blob buffer** committed to the store (zero-TOCTOU between scan and write), re-verify target preimage SHA-256 immediately before rename, and report post-rename failures explicitly.
- When publishing paired artifacts (e.g., a Git commit and a JSON manifest), validate consistency on read and include crash-recovery handling for interrupted updates.
