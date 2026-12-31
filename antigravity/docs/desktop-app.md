# Antigravity 2.0 Desktop App & WSL Guide

Reference for running **Antigravity 2.0** alongside `agy` CLI on WSL Ubuntu, and mirroring the guardrails from [settings.json](../settings/settings.json) in the Desktop App UI.

---

## 1. CLI vs. Desktop Coexistence

Antigravity 2.0 and `agy` CLI share `~/.gemini/config/`, while conversation transcripts (`brain/`), runtime permissions, and terminal-only tooling stay separate:

| Capability | Antigravity 2.0 Desktop | `agy` CLI (WSL) |
|---|---|---|
| **Workspace `AGENTS.md` & global `.agents/rules/`** | Shared | Shared |
| **Global `skills/`, `code-auditor`, specialist reviewers, optional plugins** | Shared | Shared |
| **Global `SessionStart` hook (`session_start.sh`)** | Shared | Shared |
| **Transcripts (`retro` / `analyze_usage.py`)** | `~/.gemini/antigravity/brain/` (pass `--brain-dir ~/.gemini/antigravity/brain`) | `~/.gemini/antigravity-cli/brain/` (default `--brain-dir`) |
| **Runtime `settings.json` (`permissions`, `model`, `trustedWorkspaces`)** | GUI Settings (**This Computer** tab for WSL) | `~/.gemini/antigravity-cli/settings.json` |
| **Custom ANSI `statusline/statusline.sh`** | Not supported | Supported |
| **Headless `-p`, `agy plugin validate --strict`, `agy agents`** | Offline `agy plugin validate --strict` and `agy agents` allowed when `agy` is installed on WSL; headless `-p` stays blocked by policy | `agy plugin validate --strict` and `agy agents` allowed; headless `-p` blocked by policy |

> **WSL Scope Note**: When opening a WSL Ubuntu workspace in Antigravity 2.0, permission rules are evaluated from the **`This Computer`** tab (not `Remote`). Windows Desktop and WSL CLI maintain separate `$HOME` directories and separate `brain/` roots; verify `~/.gemini/config/` discovery on both surfaces before assuming they share transcripts.
>
> **Unattended `/learn-brain-sweep` Automation**: Use a local-only `sidecar.json` set to **`New conversation each run`** and **`Pro`** with explicit absolute paths (never `~` or middle globs). `--publish-mode local` needs zero network or unsandboxed grants; opt-in `--publish-mode github-issue` for a private backlog repo requires a tightly scoped `unsandboxed(python3 <abs-repo>/.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py publish ...)` rule because sandboxed `gh` cannot access `~/.config/gh` or subprocess HTTPS.

---

## 2. Permission Presets

Open **Settings (`Ctrl + ,`) → AGENT → Permissions**:

- **This computer**: **`Auto`** *(recommended — OS terminal sandbox ON; safe/reversible commands run automatically, risky or out-of-sandbox commands prompt)* or **`Default`** *(sandbox ON; prompts on any out-of-sandbox command)*.
- **Remote**: **`Default`** *(or **`Auto`** — avoid `Turbo` so remote sessions never run unrestricted)*.

---

## 3. Desktop UI Permissions & Sync Tracker

Because Antigravity 2.0 Desktop stores GUI permissions separately from `~/.gemini/antigravity-cli/settings.json`, `./setup.sh` cannot sync them automatically.

Use [Antigravity Desktop Permissions (Copy-Paste & Sync Tracker)](desktop-permissions.md) as the single source of truth for:
- Tracking pending manual GUI updates against [settings.json](../settings/settings.json)
- Copy-pasting the 7 **`Deny`** and 4 **`Ask`** Terminal command `regex:...` rules on the **`This Computer`** tab
- Configuring absolute-path **File Permissions** (avoiding the `~` / glob sandbox error)
- Running the Desktop verification checklist

See also: [Desktop Permissions](desktop-permissions.md) · [Architecture & Safety](architecture-and-safety.md) · [Cheatsheet](cheatsheet.md) · [Orchestration & Models](orchestration-and-models.md)
