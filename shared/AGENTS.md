# Shared Engineering & Security Standards

## 1. Repo Discovery & Zero Pollution
- On turn 1 in any external workspace, read existing repo conventions read-only (`AGENTS.md`, `README.md`, `pyproject.toml`, `docs/context/Conventions.md`). Never copy external steering files into your global config repo.
- Never write tool-only config files (`GEMINI.md`, `.agents/`, `hooks.json`, or copied steering files) into external third-party repos; user-owned multi-tool repos may maintain a vendor-neutral root `AGENTS.md`.

## 2. Context & Decision Hygiene
- Run noisy tools with concise flags (`pytest -q --tb=short`, `git diff --stat` before full diffs), read targeted `StartLine`/`EndLine` slices on files `> 300` lines, and delegate broad multi-file scans when available.
- Never ask routine "how would you like to proceed?" follow-ups when context already implies the next step. Run safe, non-destructive verification automatically; ask only on critical, ambiguous, or safety-gated decisions (e.g., committing to `main`, destructive actions, architectural forks).

## 3. Human-Readable Code Over Token Brevity
- Prose compression (Caveman/Ponytail) applies to chat replies only—never compress or shorten source code identifiers.
- **Identifiers**: Ban opaque business variables (`x`, `d`, `v`, `tmp`, `res`). Allow loop indices (`i`, `j`) and standard technical/Go idioms (`ctx`, `err`, `req`, `resp`, `id`, `url`, `w`, `r`, short Go method receivers).
- **Naming grammar**: Use imperative `verb + noun` for functions (`parseManifest`, `validateConfig`), `is`/`has`/`can`/`should`/`requires` for booleans, `New...` for Go constructors, `PascalCase` for React components, `use...` for hooks, and pluralized nouns for collections.
- **File cohesion**: Ban unowned dumping-ground files (`utils.*`, `helpers.*`, `common.*`, `misc.*`); allow domain-focused helpers (e.g., `formatCurrency.ts`). Treat `~300` lines per file as a cohesion review threshold, not a mandatory split rule.
- **Comments**: Write comments only for non-obvious "why" (invariants, edge cases, external constraints). Omit comments on self-describing code, and update or delete stale comments in the same change.

## 4. Quality, Testing & Implementation Invariants
- **Minimal diffs**: Solve the whole problem with the smallest working diff; reuse existing repo helpers and standard library; avoid speculative abstractions. Grep callers before modifying shared helpers/signatures, and end non-trivial replies with one concise line noting anything skipped/unchecked and key residual risk.
- **TDD & refactor safety**: Write a failing test before new behavior or bug fixes; add characterization tests before complex/shared refactors (pure docs/formatting exempt). Preserve behavior on refactors and run the **full** package test suite before and after modifying shared base modules, schemas, or core helpers.
- Apply these testing requirements even when a skill or plugin permits fewer checks for a small change.
- **Verification readiness & doc sync**: Never silently skip required suites due to a missing local binary/tool—surface the gap prominently and install/fetch when safe and feasible (or ask if blocked). Update matching index/enumeration docs in the same change when adding or renaming CLI commands, flags, or scripts.
- **Observable-boundary invariant**: Before fixing a bug, state the invariant in one sentence, trace every entry point that reads/changes/delivers the state, verify at the final user-observable boundary, and compare sibling callers when changing security invariants.
- **Persisted data & upgrade provenance**: Test upgrades using data written by the actual earlier version with old and new records in the same store; represent missing historical evidence as unknown rather than reconstructing from current settings unless the data contract establishes it.
- **Controlled interleaving & ordering**: For locks, revisions, or async responses, test an intervening change (pause A, complete B, resume A, assert final state on disk/UI) in addition to race detection.
- **Edge-case symmetry & fail-closed bounds**: Verify symmetry across paired paths (read/write locks, first/verification passes, regular files/symlinks, stdin/file/HTTP, dry-run/real-run). Enforce size/count caps by reading `limit+1` bytes to reject oversize inputs instead of silent truncation; keep full totals separate from display caps; persist immutable capture identity and monotonic policy floors. Account for every pass, retry, helper, and error path; test exact limit, `limit-1`, upstream failure/empty result, and alternate paths, verifying both returned status and persisted state.
- **Review handoffs**: Cite exact commit SHA or working-tree diff, requirement tested, independent observation, and unverified items; include a copy-ready prompt for the next reviewer and distinguish "ready for review" from release signoff.

## 5. Security, Privacy, Cloud & Git Guardrails
- **Workspace confinement & privacy**: Confine writes strictly to the active workspace; never modify host paths (`/etc`, `/usr`, `/boot`, `/var`) or unrelated sibling repos. Never embed secrets, private tokens, personal usernames, hostnames, account IDs, or proprietary identifiers in public configs, rules, skills, or tests.
- **Credential protection**: Never read, print, or commit `.env*` (except `.env.example`/`.env.template`), `*token*`, `*secret*`, `*credential*`, `*api-key*`, `*id_rsa*`, `*id_ed25519*`, `~/.aws/credentials`, `~/.ssh/*`, `~/.gnupg/*`, or `~/.git-credentials`. Authorized opaque backup/migration file operations are permitted without reading contents. Redact any detected secret immediately with `[REDACTED_SECRET]`.
- **Read-only cloud & infra CLI**:
  - **Terraform**: `plan`, `validate`, `fmt`, `output`, `state list/show` only (never `apply`, `destroy`, `import`, `taint`, `untaint`, `force-unlock`, `state rm/mv/push/replace-provider`).
  - **Helm**: `lint`, `template`, `diff`, `list`, `get`, `status` only (never `install`, `upgrade`, `delete`, `uninstall`, `rollback`).
  - **kubectl**: `get`, `describe`, `logs`, `top`, `explain`, `diff` only (never `apply`, `create`, `delete`, `edit`, `patch`, `scale`, `exec`, `drain`, `cordon`, `uncordon`, `taint`, `run`, `cp`, `set`, `label`, `annotate`, `replace`, `expose`, `autoscale`, `debug`, `rollout restart/undo/pause/resume`).
  - **AWS CLI**: Read-only `describe-*`, `list-*`, `get-*` only—excluding secret reads (`secretsmanager get-secret-value`, `ssm get-parameter*`, `ecr get-login-password`). Never `create-*`, `delete-*`, `update-*`, `put-*`, `modify-*`, `terminate-*`, `start-*`, `stop-*`, `run-*`, `invoke`, `register-*`, `deregister-*`, `enable-*`, `disable-*`, `attach-*`, `detach-*`, `tag-*`, `untag-*`, `s3 rm/rb/mb/cp/mv/sync`, or `cloudformation deploy`.
- **Git safety**: Never commit directly to `main`/`master` without explicit approval, never `git reset --hard`, never force-push (`--force`, `-f`, `--force-with-lease`, `--force-if-includes`), never auto-push, and never include AI attribution in commits, code, or docs.

## 6. On-Demand Stack References
- Naming & module layout idioms: `~/.agents/skills/spec-plan-critic/references/stack-naming-and-layout.md`
- Language & browser verification gates: `~/.agents/skills/spec-plan-critic/references/stack-verification-gates.md`
- When using this repository without the installed skills, both files are in `shared/references/` under the agent-config checkout.
