# Antigravity 2.0 Desktop App & WSL Guide

Reference for running **Antigravity 2.0** alongside `agy` CLI on WSL Ubuntu, and mirroring the guardrails from [settings.json](../settings/settings.json) in the Desktop App UI.

---

## 1. CLI vs. Desktop Coexistence

Antigravity 2.0 and `agy` CLI share `~/.gemini/config/` and conversation transcripts, while runtime permissions and terminal-only tooling stay separate:

| Capability | Antigravity 2.0 Desktop | `agy` CLI (WSL) |
|---|---|---|
| **Workspace `AGENTS.md` & global `.agents/rules/`** | Shared | Shared |
| **Global `skills/`, `code-auditor`, specialist reviewers, optional plugins** | Shared | Shared |
| **Global `SessionStart` hook (`session_start.sh`)** | Shared | Shared |
| **Transcripts (`retro` / `analyze_usage.py`)** | `~/.gemini/antigravity/brain/` (pass `--brain-dir ~/.gemini/antigravity/brain`) | `~/.gemini/antigravity-cli/brain/` (default `--brain-dir`) |
| **Runtime `settings.json` (`permissions`, `model`, `trustedWorkspaces`)** | GUI Settings (**This Computer** tab for WSL) | `~/.gemini/antigravity-cli/settings.json` |
| **Custom ANSI `statusline/statusline.sh`** | Not supported | Supported |
| **Headless `-p`, `agy plugin validate --strict`, `agy agents`** | Not supported (`./tests/run_tests.sh` runs with `agy` checks skipped) | Supported |

> **WSL Scope Note**: When opening a WSL Ubuntu workspace in Antigravity 2.0, permission rules are evaluated from the **`This Computer`** tab (not `Remote`). For Windows Desktop + WSL CLI setups, verify `~/.gemini/config/` discovery on both surfaces before assuming they share the same home directory.

---

## 2. Permission Presets

Open **Settings (`Ctrl + ,`) → General → Permissions**:

- **This computer**: **`Auto`** *(recommended — OS terminal sandbox ON; safe/reversible commands run automatically, risky or out-of-sandbox commands prompt)* or **`Default`** *(sandbox ON; prompts on any out-of-sandbox command)*.
- **Remote**: **`Default`** *(or **`Auto`** — avoid `Turbo` so remote sessions never run unrestricted)*.

---

## 3. Terminal Commands (`Deny` & `Ask` Regex Rules)

Open **Settings → General → Permissions → Advanced → Tool permissions → Open → Terminal commands → Open** on the **`This Computer`** tab:

- Paste patterns starting with `regex:...` (omit the CLI `command(...)` wrapper).
- Skip the CLI `allow` rules (`Auto` / `Default` already runs safe in-sandbox commands without prompting).
- Verify **zero rows remain on `Allow`** after adding (the UI sorts `Allow` → `Ask` → `Deny`).

### 6 `Deny` Rules

1. **Destructive host / OS commands** (`sudo`, `dd`, `mkfs`, `shutdown`, `reboot`, `rm -rf /`, `--no-preserve-root`, fork bomb):
   ```text
   regex:(^|[;&|]\s*)(sudo|dd|mkfs(\.\w+)?|shutdown|reboot)(\s|$)|\brm\b[^;&|\n]*(--no-preserve-root|(-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*|-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*|-r\s+-f|-f\s+-r)\s+/(\*|\s|[;&|]|$))|:\(\)\{
   ```
2. **Destructive & protected-branch Git** (`--force`, `-f`, `--force-with-lease`, `--force-if-includes`, pushes to `main`/`master` or `+` refspecs, `git clean -f`, `git reset --hard`):
   ```text
   regex:\bgit\b(\s+-\S+(\s+[^-\s]\S*)?)*\s+(push\b[^;&|\n]*(--force(-with-lease|-if-includes)?|\s-f(\s|[;&|]|$)|\s(\S*:)?(refs/heads/)?(main|master)(\s|[;&|]|$)|\s\+\S+)|clean\b[^;&|\n]*(-[a-zA-Z]*f|--force)|reset\b[^;&|\n]*--hard)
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

### 3 `Ask` Rules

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

*(Optional extra **`Deny`** rule for pipe-to-shell installers: `regex:(^|[;&|]\s*)(curl|wget)\b.*\|\s*(ba|z)?sh\b`)*

---

## 4. File Permissions & The `~` Sandbox Gotcha

Open **Tool permissions → File access rules → Open** on the **`This Computer`** tab.

> **Warning**: Antigravity does **not** expand `~` or filename globs (`*.env`, `**/.env`) in File Permissions. Entering `~/.ssh` triggers `sandbox configuration error: deny ~/.ssh: non-absolute file path` and breaks all sandboxed terminal commands.

- Always use **absolute paths** for host credential directories: `/home/<user>/.aws`, `/home/<user>/.ssh` (and optionally `/home/<user>/.gnupg`, `/home/<user>/.git-credentials`).
- Use exact workspace-relative names (`.env`, `.env.local`) if you want to block reading workspace env files while keeping `.env.example` readable.
- Setting **`Deny`** under **File reads** automatically blocks writes to those paths too, so duplicating them under **File writes** is optional.

---

## 5. Verification Checklist

Run these four harmless checks in a Desktop chat to confirm all layers are active:

1. `git status --short` → runs cleanly inside the sandbox (confirms File Permissions paths are valid).
2. `sudo --version` → blocked immediately (*Matches user-configured deny rule*).
3. `echo hi && sudo --version` → blocked immediately (confirms chained shell commands are caught).
4. `git branch -d __nonexistent_perm_test__` → triggers an **`Ask`** confirmation prompt before execution.

See also: [Architecture & Safety](architecture-and-safety.md) · [Cheatsheet](cheatsheet.md) · [Orchestration & Models](orchestration-and-models.md)
