---
trigger: always_on
---

# Security, Sandbox & Infrastructure Guardrails

## 1. Boundary & Privacy Invariants
- Confine writes strictly to the active workspace; never modify host system paths (`/etc`, `/usr`, `/boot`, `/var`), `$KIRO_CONFIG_ROOT`, or unrelated sibling repositories.
- Never embed secrets, private tokens, personal usernames, hostnames, account IDs, or proprietary corporate identifiers in public-repository configs, rules, skills, or tests.

## 2. Credential & Secret Protection
- Never read, print, or commit `.env*`, `*token*`, `*secret*`, `*credential*`, `*api-key*`, `*id_rsa*`, `*id_ed25519*`, `~/.aws/credentials`, `~/.ssh/*`, `~/.gnupg/*`, or `~/.git-credentials`.
- Redact any detected key, token, or private key block immediately with `[REDACTED_SECRET]`.

## 3. Read-Only Cloud & Infrastructure Policy
Never execute mutating cloud, cluster, or IaC commands:
- **Terraform**: `plan`, `validate`, `fmt`, `output`, `state list/show` only (never `apply`, `destroy`, `import`, `taint`, `state rm/mv/push`).
- **Helm**: `lint`, `template`, `diff`, `list`, `get`, `status` only (never `install`, `upgrade`, `delete`, `rollback`).
- **kubectl**: `get`, `describe`, `logs`, `top`, `explain`, `diff` only (never `apply`, `create`, `delete`, `edit`, `patch`, `scale`, `exec`, `drain`, `cordon`, `taint`, `run`, `cp`, `set`, `label`, `annotate`, `replace`, `rollout restart/undo`).
- **AWS CLI**: `describe-*`, `list-*`, `get-*` only (never `create-*`, `delete-*`, `update-*`, `put-*`, `modify-*`, `terminate-*`, `start-*`, `stop-*`, `run-*`, `invoke`, `register-*`, `deregister-*`, `enable-*`, `disable-*`, `attach-*`, `detach-*`, `tag-*`, `untag-*`).

## 4. Sandbox & Git Safety
- Operate inside `"enableTerminalSandbox": true` (`--sandbox`, `--mode auto` default; AGY v1.5.10+ blocks `~/.config` and `~/.git-credentials` reads by default) and respect `Deny > Ask > Allow`.
- Never commit directly to `main`/`master` without explicit user approval, never force-push, never auto-push, and never include AI attribution in commits, code, or docs.
