# Architecture, Hooks, Sandbox & Testing Guide

Technical reference for how `antigravity-config` layers global vs. workspace customizations, enforces read-only cloud/IaC safety, and verifies everything with behavioral tests.

---

## 1. Customization Precedence & Scope

Antigravity CLI v1.5.12+ separates customization discovery from machine runtime settings:

- **Discovery Precedence (highest to lowest)**:
  1. **Workspace Project** (`<workspace>/.agents/`, root `AGENTS.md` / `GEMINI.md`; paths in `skills.json`/`plugins.json` are confined strictly inside the repository root).
  2. **Global Customizations** (`~/.gemini/config/`) — shared across every workspace on the machine.
  3. **Built-in Customizations** (`~/.gemini/antigravity-cli/builtin/`) — CLI-bundled skills (e.g. `run-workflow`, `swarm`, `agy-customizations`) and subagents (`self`, `research`).
- **Machine Runtime** (`~/.gemini/antigravity-cli/settings.json`) — default model, `agentMode`, `enableTerminalSandbox`, `permissions`, `statusLine`, and `trustedWorkspaces`.

### What `setup.sh` Materializes and Links

`setup.sh` resolves relative template paths into gitignored `.local/` artifacts using your clone path and `.env.local` (`AGY_PRIMARY_WORKSPACE`, colon-separated `AGY_EXTRA_TRUSTED_WORKSPACES`), filters MCP filesystem directories to existing directories on disk, creates timestamped `.bak` backups on conflicting real files/directories, and cleans up any legacy `.agents/hooks.json` symlinks:

| Materialized Source | Target Symlink | Scope in External Repos |
|---|---|---|
| `.local/settings.json` | `~/.gemini/antigravity-cli/settings.json` | **Global** (default `Orchestrator (Neon)`, `auto` mode, sandbox, `permissions`, `statusLine`) |
| `.local/mcp_config.json` | `~/.gemini/config/mcp_config.json` | **Global** (`filesystem` MCP server scoped to existing registered workspaces) |
| `.local/global-hooks.json` | `~/.gemini/config/hooks.json` | **Global** (`SessionStart` zero-copy convention discovery) |
| `.agents/rules/` | `~/.gemini/config/rules` | **Global** ([engineering-standards.md](../.agents/rules/engineering-standards.md), [security-sandbox.md](../.agents/rules/security-sandbox.md)) |
| `.agents/agents/` | `~/.gemini/config/agents` | **Global** ([code-auditor.md](../.agents/agents/code-auditor.md)) |
| `skills/` | `~/.gemini/config/skills` | **Global** ([commit](../skills/commit/SKILL.md), [design-spec](../skills/design-spec/SKILL.md), [retro](../skills/retro/SKILL.md)) |
| `.local/mcp_config.json` | `.agents/mcp_config.json` | **This repo only** (workspace MCP wiring) |

> **Zero Pollution**: External projects inherit all global rules, agents, skills, `SessionStart` discovery, and `settings.json` permissions from `~/.gemini/` without writing `AGENTS.md`, `GEMINI.md`, or `.agents/` into external repositories.

---

## 2. Rule Budgets & Custom Agent Contract

- **Per-File Cap (`24,000` bytes)**: Every rule file is capped at `24,000` bytes on line boundaries.
- **Aggregate Rules Budget (`20,000` tokens)**: Always-on rules share AGY's `defaultRulesBudget`. This repo keeps `AGENTS.md` (no YAML frontmatter) plus both global `.agents/rules/*.md` files combined strictly under **`4,000` tokens** in tests to preserve maximum context headroom.
- **Custom Agent Frontmatter ([code-auditor.md](../.agents/agents/code-auditor.md))**:
  - `subagent: true` and `mainAgent: true` so both `invoke_subagent` and `agy agents` / `agy --agent code-auditor` discover it.
  - `model`: `pro` (valid aliases: `inherit`, `flash_lite`, `flash`, `pro`).
  - `commandExecutionPolicy`: `sandbox` (valid AGY enum: `off | auto | sandbox | eager`).
  - `tools`: `[read_file, run_command]` (omitting `write_file`/`edit_file`), supporting both **Code/Config Audit** and **Spec Review** modes.

---

## 3. Defense-in-Depth Safety & Read-Only Cloud Policy

Security relies on three complementary layers (`Deny > Ask > Allow` precedence):

1. **OS Terminal Sandbox (`"enableTerminalSandbox": true`, `--sandbox`, `"agentMode": "auto"`)**:
   - Uses Linux kernel namespaces/cgroups (or macOS Seatbelt) to confine filesystem writes to the active workspace and `--add-dir` paths.
   - Blocks sandboxed reads to `~/.config` (`XDG_CONFIG_HOME`), `~/.git-credentials`, `~/.docker`, `~/.kube`, and `~/_netrc` by default while keeping Git, Go, npm, and Python tool configs readable.
   - Under `agentMode: "auto"`, safe in-sandbox commands run without prompts while commands attempting to leave the sandbox are reviewed by Gemini 4 Hydrogen (Medium).
2. **`settings.json` Machine Permissions ([settings.json](../settings/settings.json))**:
   - All rules use strict `^command\(.+\)$` syntax:

| Tier | Scope Enforced |
|---|---|
| **`allow`** | Read-only inspection (`ls`, `grep`, `rg`, `wc`, `stat`, `jq`), read-only Git (`status`, `diff`, `log`, `show`, `ls-files`, `branch` listing/current), test & read-only lint runners (`pytest`, `unittest`, `ruff check/format --check`, `mypy`, `bandit`, `bash -n`, `shellcheck`, `npm test`), and read-only IaC (`terraform validate`, `terraform fmt -check`, `helm lint`). Excludes `cat`, `find`, and `git branch -D`. |
| **`ask`** | Mutating local/remote state: `git commit/push/checkout/switch/branch -d|-D`, package installs (`uv pip install`, `uv add`, `uv sync`, `uv lock`, `pip/pip3 install`, `npm install`), and `docker run/build`. |
| **`deny`** | Destructive host ops (`sudo`, `rm -rf /`, `rm --no-preserve-root`, fork bomb, `dd`, `mkfs`, `shutdown`, `reboot`), destructive/protected Git (`--force`, `-f`, `--force-with-lease`, `--force-if-includes`, exact `main`/`master` / `*:main` / `refs/heads/main` pushes, `+` force refspecs, `git clean -f`, `git reset --hard`), mutating Terraform (`apply/destroy/import/taint/untaint/force-unlock/state rm|mv|push|replace-provider`), mutating kubectl (`apply/create/delete/edit/patch/scale/exec/drain/cordon/uncordon/taint/run/cp/set/label/annotate/replace/expose/autoscale/debug/rollout restart|undo|pause|resume`), mutating Helm (`install/upgrade/delete/uninstall/rollback`), and mutating or secret-reading AWS CLI (`create-/delete-/update-/put-/modify-/terminate-/start-/stop-/run-/invoke/register-/deregister-/enable-/disable-/attach-/detach-/tag-/untag-*`, `s3 rm/rb/mb/cp/mv/sync`, `cloudformation deploy`, `secretsmanager get-secret-value`, `ssm get-parameter*`, `ecr get-login-password`). |

> **`auto` + Sandbox vs. `--dangerously-skip-permissions`**: Plain `agy` (`auto` + OS sandbox) eliminates prompts on safe commands (`ls`, `rg`, `pytest`, workspace edits) while keeping `permissions.ask` gates intact. Under `--dangerously-skip-permissions`, `permissions.deny` rules and the system denylist still block forbidden commands, but `allow`/`ask` gates and non-workspace file prompts are bypassed.

3. **Global `SessionStart` Hook ([global-hooks.json](../hooks/global-hooks.json))**:
   - Uses protojson camelCase (`injectSteps`) via [session_start.sh](../hooks/scripts/session_start.sh) to confirm the active workspace/model, list detected `docs/context/Conventions.md` or optional `.kiro/steering/*.md` paths read-only, and append a compact single-line symbol map from `hooks/scripts/repo_map.py` (disable via `AGY_REPO_MAP=0`, tune budget via `AGY_REPO_MAP_CHARS`)—with zero per-tool hook latency or unrequested `PreToolUse` auto-allows.

---

## 4. Statusline Telemetry ([statusline/statusline.sh](../statusline/statusline.sh))

Reads AGY's stdin JSON (`model`, `cwd`, `vcs.branch`, `context_window.used_percentage`, `context_window.current_usage`, `quota`/`quotas`, `subagents`) in one `jq` pass (with safe fallbacks when `jq` is absent), renders one ANSI status line defaulting to `Orchestrator (Neon)`, omits `| git:...` outside Git repositories, renders color-coded optional `| cache:<PCT>%` and lowest `| quota:<PCT>%` when present, and appends `| agents:<N>` when subagents are active.

---

## 5. Behavioral Test Harness ([tests/test_suite.py](../tests/test_suite.py))

Executed via `./tests/run_tests.sh`:

- **Schema & Config Integrity**: Validates `settings.json`, `mcp_config.json` (zero `/sse`, no hardcoded user paths), and `global-hooks.json` (`SessionStart` only, executable scripts, retired workspace hooks absent).
- **Live `agy` CLI Validation**: Runs `agy plugin validate --strict` against an isolated temp bundle and verifies `agy agents` discovers `code-auditor` inside an isolated temp `HOME`.
- **Live Hook, Repo Map & Statusline Execution**: Feeds normal, empty, and malformed JSON payloads plus temp steering dirs and Git repos to `session_start.sh`, `repo_map.py`, and `statusline.sh` (verifying `$HOME` boundary handling, omitted `git:` outside repos, `cache`/`quota` telemetry thresholds, and `AGY_REPO_MAP` guards).
- **Offline Usage & Cache Analyzer**: Tests `skills/retro/scripts/analyze_usage.py` across synthetic multi-model JSONL transcripts (Turn-0 baseline tax, per-model cache hit %, all 5 waste detectors, `--strict-privacy` masking, and `markdown`/`json`/`csv` outputs).
- **Rules, Links & Privacy Hygiene**: Enforces `24,000`-byte per-file caps, `< 4,000`-token combined always-on rules, zero frontmatter in `AGENTS.md`, balanced code fences, valid relative Markdown links across all tracked docs (`docs/**/*.md`), rules, skills, and agents, and zero leaked secrets or private identifiers.
- **Installer & Zero-Pollution**: Runs `setup.sh` syntax, `--help`, `--dry-run`, `--validate`, isolated temp-`HOME` install/idempotency/space-path/backup tests, and verifies zero AGY files exist inside `$KIRO_CONFIG_ROOT`.

See also: [Cheatsheet](cheatsheet.md) · [Desktop App (Antigravity 2.0)](desktop-app.md) · [Orchestration & Models](orchestration-and-models.md)
