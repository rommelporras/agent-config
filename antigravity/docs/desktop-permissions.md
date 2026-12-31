# Antigravity Desktop Permissions (Copy-Paste & Sync Tracker)

Antigravity 2.0 Desktop stores GUI permissions separately from `~/.gemini/antigravity-cli/settings.json`, so `./setup.sh` cannot sync them automatically. Whenever [settings.json](../settings/settings.json) changes, update this file, add an unchecked row to the **Manual Sync Tracker**, and check it off once pasted into the Desktop UI.

---

## Manual Sync Tracker

- [x] 2026-12-31 — **Terminal commands → Ask #4 (`gh` PR & release mutations)**: Pasted Ask #4 regex below (no bare `Ask: gh` row).
- [x] 2026-12-31 — **Terminal commands → Allow cleanup & Ask #1 restore**: Removed blanket `Allow: gh` and `Allow: git checkout` rows and restored **Ask #1** (`Git state changes`).
- [x] 2026-12-31 — **Terminal commands → Deny #7 (`agy` prompt & interactive sessions)**: Block bare `agy`, positional prompts, wrapper/path forms (`env`/`nice`/absolute path), subshells, multiline chains, and execution/session flags (`-p`, `--print`, `--prompt`, `--mode`, `--output-format`, `--json-schema`, `--agent`, `-c`, `--continue`, `--resume`, `--sandbox`, `--model`, `--settings`) while keeping read-only validation (`agy plugin validate`, `agy agents`, `agy --version`) allowed.
- [x] 2026-12-04 — **Terminal commands → Deny #2 (Destructive Git)**: Replace regex to allow non-force `git push` to `main`/`master` via `Ask` while keeping `--force`, `-f`, `--force-with-lease`, `--force-if-includes`, `+` force refspecs, `git clean -f`, and `git reset --hard` denied.
- [x] Baseline — **File Permissions (`This Computer`)**: `Deny` `/home/<user>/.aws` and `/home/<user>/.ssh` under **File reads** and **File writes**.

---

## 1. Permission Presets

Open **Settings (`Ctrl + ,`) → AGENT → Permissions**:

- **This computer**: **`Auto`** *(recommended — OS terminal sandbox ON; safe/reversible commands run automatically, risky or out-of-sandbox commands prompt)* or **`Default`** *(sandbox ON; prompts on any out-of-sandbox command)*.
- **Remote**: **`Default`** *(or **`Auto`** — avoid `Turbo` so remote sessions never run unrestricted)*.
- **Advanced**: Use **`Tool permissions → Open`** for terminal commands and file access rules, and **`Network access rules → Open`** for allowed/denied URLs.

---

## 2. Terminal Commands (`Deny` & `Ask` Regex Rules)

Open **Settings (`Ctrl + ,`) → AGENT → Permissions → Advanced → Tool permissions → Open → Terminal commands** on the **`This Computer`** tab:

- Paste patterns starting with `regex:...` (omit the CLI `command(...)` wrapper).
- Skip the CLI `allow` rules (`Auto` / `Default` already runs safe in-sandbox commands without prompting). Never add a blanket `Allow: gh` rule — it auto-approves `gh pr merge`, `gh repo delete`, and `gh release create` without asking.
- Verify **zero rows remain on `Allow`** after adding (the UI sorts `Allow` → `Ask` → `Deny`).

### 7 `Deny` Rules

1. **Destructive host / OS commands** (`sudo`, `dd`, `mkfs`, `shutdown`, `reboot`, `rm -rf /`, `--no-preserve-root`, fork bomb):
   ```text
   regex:(^|[;&|]\s*)(sudo|dd|mkfs(\.\w+)?|shutdown|reboot)(\s|$)|\brm\b[^;&|\n]*(--no-preserve-root|(-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*|-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*|-r\s+-f|-f\s+-r)\s+/(\*|\s|[;&|]|$))|:\(\)\{
   ```
2. **Destructive Git** (`--force`, `-f`, `--force-with-lease`, `--force-if-includes`, `+` force refspecs, `git clean -f`, `git reset --hard`):
   ```text
   regex:\bgit\b(\s+-\S+(\s+[^-\s]\S*)?)*\s+(push\b[^;&|\n]*(--force(-with-lease|-if-includes)?|\s-f(\s|[;&|]|$)|\s\+\S+)|clean\b[^;&|\n]*(-[a-zA-Z]*f|--force)|reset\b[^;&|\n]*--hard)
   ```
3. **Mutating Terraform** (`apply`, `destroy`, `import`, `taint`, `untaint`, `force-unlock`, `state rm|mv|push|replace-provider`):
   ```text
   regex:\bterraform\b[^;&|\n]*(\b(apply|destroy|import|taint|untaint|force-unlock)\b|\bstate\s+(rm|mv|push|replace-provider)\b)
   ```
4. **Mutating `kubectl`** (`apply`, `create`, `delete`, `edit`, `patch`, `scale`, `exec`, `drain`, `cordon`, `uncordon`, `taint`, `run`, `cp`, `set`, `label`, `annotate`, `replace`, `expose`, `autoscale`, `debug`, `rollout restart|undo|pause|resume`):
   ```text
   regex:\bkubectl\b(\s+-\S+(\s+[^-\s]\S*)?)*\s+(apply|create|delete|edit|patch|scale|exec|drain|cordon|uncordon|taint|run|cp|set|label|annotate|replace|expose|autoscale|debug|rollout\b[^;&|\n]*\b(restart|undo|pause|resume))\b
   ```
5. **Mutating Helm** (`install`, `upgrade`, `delete`, `uninstall`, `rollback`):
   ```text
   regex:\bhelm\b(\s+-\S+(\s+[^-\s]\S*)?)*\s+(install|upgrade|delete|uninstall|rollback)\b
   ```
6. **Mutating & secret-reading AWS CLI** (keeps read-only `describe-*`/`list-*`/`get-*` allowed except Secrets Manager, SSM parameters, and ECR login passwords):
   ```text
   regex:\baws\b[^;&|\n]*(\b(create|delete|update|put|modify|terminate|start|stop|run|register|deregister|enable|disable|attach|detach|tag|untag)-|\binvoke\b|\bs3\s+(rm|rb|mb|cp|mv|sync)\b|\bcloudformation\s+deploy\b|\bsecretsmanager\s+get-secret-value\b|\bssm\s+get-parameter|\becr\s+get-login-password\b)
   ```
7. **`agy` prompt & interactive sessions** (blocks bare `agy`, positional prompts, wrapper/path forms, subshells, multiline chains, and execution/session flags while keeping offline validation subcommands `agy plugin validate`, `agy agents`, and `agy --version` allowed):
   ```text
   regex:(^|[;&|(\n]\s*)([A-Za-z_]\w*=\S+\s+)*((env|nice)(\s+-\S+(\s+[^-\s]\S*)?)*\s+)*([A-Za-z_]\w*=\S+\s+)*(\S*/)?agy(\s*($|[;&|)\n])|\s+["']|[^;&|\n]*\s(-p|--print|--prompt|--mode|--output-format|--json-schema|--agent|-c|--continue|--resume|--sandbox|--model|--settings)($|[\s=;&|)"'])|[^;&|\n]*\s-p[^\s;&|)\n]*)
   ```

### 4 `Ask` Rules

1. **Git state changes** (`commit`, `push`, `checkout`, `switch`, `branch -d|-D`):
   ```text
   regex:\bgit\b(\s+-\S+(\s+[^-\s]\S*)?)*\s+(commit|push|checkout|switch|branch\s+-[dD])\b
   ```
2. **Package & module installs** (`uv pip install|add|sync|lock`, `pip`/`pip3 install`, `npm install|ci`, `go get|install|mod tidy`):
   ```text
   regex:\b(uv\s+(pip\s+install|add|sync|lock)|pip3?\s+install|npm\s+(install|ci)|go\s+(get|install|mod\s+tidy))\b
   ```
3. **Docker `run` / `build`**:
   ```text
   regex:\bdocker\s+(run|build)\b
   ```
4. **`gh` PR & release mutations** (`gh pr create`, `gh pr merge`, `gh release create`; keeps read-only `gh pr view|list|checks` and `gh repo view` unprompted):
   ```text
   regex:\bgh\b[^;&|\n]*\b(pr(\s+(-R|--repo)(=\S+|\s+\S+))*\s+(create|merge)|release(\s+(-R|--repo)(=\S+|\s+\S+))*\s+create)\b
   ```

*(Optional extra **`Deny`** rule for pipe-to-shell installers: `regex:(^|[;&|]\s*)(curl|wget)\b.*\|\s*(ba|z)?sh\b`)*

---

## 3. File Permissions (`This Computer` Tab)

Open **Settings (`Ctrl + ,`) → AGENT → Permissions → Advanced → Tool permissions → Open → File access rules** on the **`This Computer`** tab.

> **Warning**: Antigravity does **not** expand `~` or filename globs (`*.env`, `**/.env`) in File Permissions. Entering `~/.ssh` triggers `sandbox configuration error: deny ~/.ssh: non-absolute file path` and breaks all sandboxed terminal commands.

- Always use **absolute paths** for host credential directories (replace `<user>` with your Linux username):
  - **File reads (`Deny`)**: `/home/<user>/.aws`, `/home/<user>/.ssh` *(optional: `/home/<user>/.gnupg`, `/home/<user>/.git-credentials`)*
  - **File writes (`Deny`)**: `/home/<user>/.aws`, `/home/<user>/.ssh` *(setting `Deny` under File reads automatically blocks writes too, so duplicating under File writes is optional)*

---

## 4. Verification Checklist

Run these checks in a Desktop chat to confirm all layers are active:

1. `git status --short` → runs cleanly inside the sandbox (confirms File Permissions paths are valid).
2. `sudo --version` → blocked immediately (*Matches user-configured deny rule*).
3. `echo hi && sudo --version` → blocked immediately (confirms chained shell commands are caught).
4. `git branch -d __nonexistent_perm_test__` → triggers an **`Ask`** confirmation prompt before execution.
5. `git push origin main` (or dry-run) → triggers an **`Ask`** prompt instead of hard `Deny`, while `git push --force origin main` is hard-blocked (`Deny`).

See also: [Desktop App & WSL Guide](desktop-app.md) · [Architecture & Safety](architecture-and-safety.md) · [settings.json](../settings/settings.json)
