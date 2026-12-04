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

## 3. Desktop UI Permissions & Sync Tracker

Because Antigravity 2.0 Desktop stores GUI permissions separately from `~/.gemini/antigravity-cli/settings.json`, `./setup.sh` cannot sync them automatically.

Use [Antigravity Desktop Permissions (Copy-Paste & Sync Tracker)](desktop-permissions.md) as the single source of truth for:
- Tracking pending manual GUI updates against [settings.json](../settings/settings.json)
- Copy-pasting the 6 **`Deny`** and 3 **`Ask`** Terminal command `regex:...` rules on the **`This Computer`** tab
- Configuring absolute-path **File Permissions** (avoiding the `~` / glob sandbox error)
- Running the Desktop verification checklist

See also: [Desktop Permissions](desktop-permissions.md) · [Architecture & Safety](architecture-and-safety.md) · [Cheatsheet](cheatsheet.md) · [Orchestration & Models](orchestration-and-models.md)
