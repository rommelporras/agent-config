---
trigger: always_on
---

# Security, Sandbox & Infrastructure Guardrails

## 1. Boundary & Privacy Invariants
- Confine writes strictly to the active workspace; never modify host system paths (`/etc`, `/usr`, `/boot`, `/var`), optional `$KIRO_CONFIG_ROOT`, or unrelated sibling repositories.
- Never embed secrets, private tokens, personal usernames, hostnames, account IDs, or proprietary corporate identifiers in public-repository configs, rules, skills, or tests.

## 2. Credential & Secret Protection
- Never read, print, or commit `.env*` (except safe templates like `.env.example` and `.env.template`), `*token*`, `*secret*`, `*credential*`, `*api-key*`, `*id_rsa*`, `*id_ed25519*`, `~/.aws/credentials`, `~/.ssh/*`, `~/.gnupg/*`, or `~/.git-credentials`.
- Redact any detected key, token, or private key block immediately with `[REDACTED_SECRET]`.

## 3. Read-Only Cloud & Infrastructure Policy
Never execute mutating cloud/cluster/IaC commands or secret-reading CLI operations:
- **Terraform**: `plan`, `validate`, `fmt`, `output`, `state list/show` only (never `apply`, `destroy`, `import`, `taint`, `untaint`, `force-unlock`, `state rm/mv/push/replace-provider`).
- **Helm**: `lint`, `template`, `diff`, `list`, `get`, `status` only (never `install`, `upgrade`, `delete`, `uninstall`, `rollback`).
- **kubectl**: `get`, `describe`, `logs`, `top`, `explain`, `diff` only (never `apply`, `create`, `delete`, `edit`, `patch`, `scale`, `exec`, `drain`, `cordon`, `uncordon`, `taint`, `run`, `cp`, `set`, `label`, `annotate`, `replace`, `expose`, `autoscale`, `debug`, `rollout restart/undo/pause/resume`).
- **AWS CLI**: Read-only `describe-*`, `list-*`, `get-*` only—except secret/credential reads (`secretsmanager get-secret-value`, `ssm get-parameter*`, `ecr get-login-password`). Never `create-*`, `delete-*`, `update-*`, `put-*`, `modify-*`, `terminate-*`, `start-*`, `stop-*`, `run-*`, `invoke`, `register-*`, `deregister-*`, `enable-*`, `disable-*`, `attach-*`, `detach-*`, `tag-*`, `untag-*`, `s3 rm/rb/mb/cp/mv/sync`, or `cloudformation deploy`.

## 4. Sandbox & Git Safety
- Operate inside `"enableTerminalSandbox": true` (`--sandbox`, `"agentMode": "auto"` default; blocks `~/.config`, `~/.git-credentials`, `~/.docker`, `~/.kube`, and `~/_netrc` reads by default) and respect `Deny > Ask > Allow`.
- Never commit directly to `main`/`master` without explicit user approval, never run `git reset --hard`, never force-push (`--force`, `-f`, `--force-with-lease`, `--force-if-includes`), never auto-push, and never include AI attribution in commits, code, or docs.
