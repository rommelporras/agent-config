# Architecture, Hooks, Sandbox & Testing Guide

Technical reference for how `agent-config/antigravity` layers global vs. workspace customizations, enforces read-only cloud/IaC safety, and verifies everything with behavioral tests.

---

## 1. Customization Precedence & Scope

Antigravity CLI v1.5.12+ separates customization discovery from machine runtime settings:

- **Discovery Precedence (highest to lowest)**:
  1. **Workspace Project** (`<workspace>/.agents/`, root `AGENTS.md` / `GEMINI.md`; paths in `skills.json`/`plugins.json` are confined strictly inside the repository root).
  2. **Global Customizations** (`~/.gemini/config/`) — shared across every workspace on the machine.
  3. **Built-in Customizations** (`~/.gemini/antigravity-cli/builtin/`) — CLI-bundled skills (e.g. `run-workflow`, `swarm`, `agy-customizations`) and subagents (`self`, `research`).
- **Machine Runtime** (`~/.gemini/antigravity-cli/settings.json`) — default model, `agentMode`, `enableTerminalSandbox`, `permissions`, `statusLine`, and `trustedWorkspaces`.

### What `setup.sh` Materializes and Links

`antigravity/setup.sh` resolves relative template paths into gitignored `.local/` artifacts using your clone path and `.env.local` (`AGY_PRIMARY_WORKSPACE`, colon-separated `AGY_EXTRA_TRUSTED_WORKSPACES`), filters MCP filesystem directories to existing directories on disk, creates timestamped `.bak` backups on conflicting real files/directories, and cleans up any legacy `.agents/hooks.json` symlinks. Root `../setup.sh` resolves active harnesses (`--harnesses <list>`, `ACTIVE_HARNESSES` env var, `../.local/harnesses.env`, or default `antigravity`-only) and installs managed links per active harness:

| Source | Target in `$HOME` | Scope in External Repos |
|---|---|---|
| `settings/settings.json` | `~/.gemini/antigravity-cli/settings.json` (`0600` key-merged by root `../setup.sh`) | **Global** (syncs `enableTerminalSandbox`, `permissions`, `statusLine` with resolved `statusline.sh`; preserves `agy` runtime keys such as `model`, `orchestrator`, `trustedWorkspaces`) |
| `.local/mcp_config.json` | `~/.gemini/config/mcp_config.json` | **Global** (`filesystem` MCP server scoped to existing registered workspaces) |
| `.local/global-hooks.json` | `~/.gemini/config/hooks.json` | **Global** (`SessionStart` zero-copy convention discovery + active-harness mode label) |
| `.agents/rules/` | `~/.gemini/config/rules` | **Global** ([antigravity-workflow.md](../.agents/rules/antigravity-workflow.md) + generated `shared-standards.md` from [shared/AGENTS.md](../../shared/AGENTS.md)) |
| `.agents/agents/` | `~/.gemini/config/agents` | **Global** ([code-auditor.md](../.agents/agents/code-auditor.md), [upgrade-provenance-reviewer.md](../.agents/agents/upgrade-provenance-reviewer.md), [state-transition-reviewer.md](../.agents/agents/state-transition-reviewer.md), [delivery-boundary-reviewer.md](../.agents/agents/delivery-boundary-reviewer.md)) |
| `skills/*` + `../shared/skills/*` | `~/.gemini/config/skills/*` | **Global (21 symlinks: 6 dedicated + 15 shared)** ([blast-radius](../../shared/skills/blast-radius/SKILL.md), [checkpointed-code-audit](../../shared/skills/checkpointed-code-audit/SKILL.md), [checkpointed-slice-executor](../../shared/skills/checkpointed-slice-executor/SKILL.md), [commit](../skills/commit/SKILL.md), [correct](../../shared/skills/correct/SKILL.md), [design-spec](../skills/design-spec/SKILL.md), [diff-review](../../shared/skills/diff-review/SKILL.md), [go-systems-security](../../shared/skills/go-systems-security/SKILL.md), [handoff](../../shared/skills/handoff/SKILL.md), [humanizer](../../shared/skills/humanizer/SKILL.md), [in-your-own-words](../skills/in-your-own-words/SKILL.md), [investigate-first](../../shared/skills/investigate-first/SKILL.md), [migration](../../shared/skills/migration/SKILL.md), [milestone-signoff](../skills/milestone-signoff/SKILL.md), [no-comments](../../shared/skills/no-comments/SKILL.md), [python-systems-sre](../../shared/skills/python-systems-sre/SKILL.md), [react-vite-ts](../skills/react-vite-ts/SKILL.md), [retro](../skills/retro/SKILL.md), [ship](../../shared/skills/ship/SKILL.md), [spec-plan-critic](../../shared/skills/spec-plan-critic/SKILL.md), [surgical-patch](../../shared/skills/surgical-patch/SKILL.md)) |
| `.local/mcp_config.json` | `.agents/mcp_config.json` | **Standalone `antigravity/setup.sh` only** (not linked by root `../setup.sh` inside `agent-config`) |

> **Zero Pollution**: External projects inherit all global rules, agents, skills, `SessionStart` discovery, and `settings.json` permissions from `~/.gemini/` without writing AGY-only files (`GEMINI.md`, `.agents/`, `hooks.json`) into external repositories (while reading a repository's own vendor-neutral root `AGENTS.md` read-only when present).

---

## 2. Rule Budgets & Custom Agent Contract

- **Per-File Cap (`24,000` bytes)**: Every rule file is capped at `24,000` bytes on line boundaries.
- **Aggregate Rules Budget (`20,000` tokens)**: Always-on rules share AGY's `defaultRulesBudget`. `tests/hygiene_helpers.py` and `tests/test_rules_skills_and_docs.py` compute a conservative heuristic estimate (`~4` chars/token or `~1.33` words/token, not a deployment tokenizer) across deployed text, including the `128`-byte header from root `setup.sh` (`render_shared_rule()`):
  - **Global ceiling**: under `3,300` est. tokens (`shared/AGENTS.md`, generated header, and every `always_on` rule under `.agents/rules/`, excluding generated `shared-standards.md`).
  - **Combined ceiling**: under `4,000` est. tokens (global text plus `antigravity/AGENTS.md` and any root `AGENTS.md`/`GEMINI.md` or `antigravity/GEMINI.md`).
  - **Expiring override**: raising either cap requires lockstep updates to `MAX_GLOBAL_RULE_TOKENS` / `MAX_COMBINED_RULE_TOKENS` in `tests/schemas.py` and exactly one `rule-budget-override` HTML comment holding JSON (`approved_global_cap`, `approved_combined_cap`, `ablation_audit_ref`, `approved_by_human_pr`, non-placeholder `>= 20`-char `rejected_alternatives` for `mechanical_check`, `on_demand_skill`, and `model_decision_rule`, `approved_on`, and `expires_on` within `90` days and not expired). Hard ceilings are `3,700` global and `4,500` combined.
- **Custom Agent Frontmatter**:
  - **[code-auditor.md](../.agents/agents/code-auditor.md)**: `subagent: true` and `mainAgent: true` so both `invoke_subagent` and `agy agents` / `agy --agent code-auditor` discover it (`model: pro`, `commandExecutionPolicy: sandbox`, `tools: [read_file, run_command]`, supporting **Code/Config Audit** and **Spec Review** modes).
  - **Specialist Reviewers** ([upgrade-provenance-reviewer.md](../.agents/agents/upgrade-provenance-reviewer.md), [state-transition-reviewer.md](../.agents/agents/state-transition-reviewer.md), [delivery-boundary-reviewer.md](../.agents/agents/delivery-boundary-reviewer.md)): `subagent: true`, `mainAgent: false`, `model: inherit`, `commandExecutionPolicy: sandbox`, `tools: [read_file, run_command]`; invoked via `invoke_subagent` with full context to run isolated disposable-checkout fixtures without mutating candidate repo files.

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
| **`allow`** | Read-only inspection (`ls`, `grep`, `rg`, `wc`, `stat`, `jq`), read-only Git (`status`, `diff`, `log`, `show`, `ls-files`, `branch` listing/current, `rev-parse`, `rev-list`, `describe`, `tag -l/--list`, `remote -v`, `ls-remote`), read-only GitHub CLI (`gh pr view/list/checks`, `gh repo view`), offline `agy` validation (`agy plugin validate`, `agy agents`, `agy --version`), test & read-only lint/build runners (`pytest`, `unittest`, `ruff check/format --check`, `uvx ruff check`, `uvx mypy`, `mypy`, `bandit`, `bash -n`, `shellcheck`, `go vet`, `go test`, `go build`, `go list`, `go version`, `gofmt -l`, `staticcheck`, `govulncheck`, `make vet/test/test-go/test-web/test-privacy/test-browser/build`, `npm test`, `npm run typecheck/lint/build/test:browser`), and read-only IaC (`terraform validate`, `terraform fmt -check`, `helm lint`). Excludes `cat`, `find`, `make *`, `gofmt -w`, and `git branch -D`. |
| **`ask`** | Mutating local/remote state: `git commit/push (including non-force main/master)/checkout/switch/branch -d|-D`, GitHub PR/release mutations (`gh pr create/merge`, `gh release create`), package/module installs (`go get/install/mod tidy`, `uv pip install`, `uv add`, `uv sync`, `uv lock`, `pip/pip3 install`, `npm install/ci`), and `docker run/build`. |
| **`deny`** | Destructive host ops (`sudo`, `rm -rf /`, `rm --no-preserve-root`, fork bomb, `dd`, `mkfs`, `shutdown`, `reboot`), destructive Git (`--force`, `-f`, `--force-with-lease`, `--force-if-includes`, `+` force refspecs, `git clean -f`, `git reset --hard`), mutating Terraform (`apply/destroy/import/taint/untaint/force-unlock/state rm|mv|push|replace-provider`), mutating kubectl (`apply/create/delete/edit/patch/scale/exec/drain/cordon/uncordon/taint/run/cp/set/label/annotate/replace/expose/autoscale/debug/rollout restart|undo|pause|resume`), mutating Helm (`install/upgrade/delete/uninstall/rollback`), mutating or secret-reading AWS CLI (`create-/delete-/update-/put-/modify-/terminate-/start-/stop-/run-/invoke/register-/deregister-/enable-/disable-/attach-/detach-/tag-/untag-*`, `s3 rm/rb/mb/cp/mv/sync`, `cloudformation deploy`, `secretsmanager get-secret-value`, `ssm get-parameter*`, `ecr get-login-password`), and `agy` prompt/interactive/wrapper/path sessions (bare `agy`, positional prompts, `-p`, `--print`, `--prompt`, `--agent`, `--mode`, `--output-format`, `--json-schema`, `-c`, `--continue`, `--resume`, `--sandbox`, `--model`, `--settings`, `env`/`nice` wrappers, `*/agy`). |

> **`auto` + Sandbox vs. `--dangerously-skip-permissions`**: Plain `agy` (`auto` + OS sandbox) eliminates prompts on safe commands (`ls`, `rg`, `pytest`, workspace edits) while keeping `permissions.ask` gates intact. Under `--dangerously-skip-permissions`, `permissions.deny` rules and the system denylist still block forbidden commands, but `allow`/`ask` gates and non-workspace file prompts are bypassed.

3. **Global `SessionStart` Hook ([global-hooks.json](../hooks/global-hooks.json))**:
   - Uses protojson camelCase (`injectSteps`) via [session_start.sh](../hooks/scripts/session_start.sh) to emit fixed startup status text, fixed convention-presence labels (`AGENTS.md`, `docs/context/Conventions.md`, `.kiro/steering/*.md`) read-only, and a fixed active-harness mode label (`AGY-only`, `AGY+Codex`, `AGY+Claude`, or `AGY+Codex+Claude` parsed safely without `source`/`eval` from `../.local/harnesses.env`) without interpolating raw workspace paths, model names, filenames, env text, or repository symbols—with zero per-tool hook latency or unrequested `PreToolUse` auto-allows. (`hooks/scripts/repo_map.py` is available as an optional standalone CLI helper; disable via `AGY_REPO_MAP=0`, tune budget via `AGY_REPO_MAP_CHARS`.)

---

## 4. Statusline Telemetry ([statusline/statusline.sh](../statusline/statusline.sh))

Reads AGY's stdin JSON (`model`, `cwd`, `vcs.branch`, `context_window.used_percentage`, `context_window.current_usage`, `quota`/`quotas`, `subagents`) in one `jq` pass (with safe fallbacks when `jq` is absent), renders one ANSI status line defaulting to `Orchestrator (Neon)`, omits `| git:...` outside Git repositories, renders color-coded optional `| cache:<PCT>%` and lowest `| quota:<PCT>%` when present, and appends `| agents:<N>` when subagents are active.

---

## 5. Behavioral Test Harness ([tests/run_tests.sh](../tests/run_tests.sh))

Executed via `./tests/run_tests.sh`:

- **Schema & Config Integrity**: Validates `settings.json`, `mcp_config.json` (zero `/sse`, no hardcoded user paths), and `global-hooks.json` (`SessionStart` only, executable scripts, retired workspace hooks absent).
- **Live `agy` CLI Validation** (`tests/test_agy_validation.py`): Runs `agy plugin validate --strict` against two isolated temp bundles—a global bundle (all 4 agents, 2 rules, hooks, and merged `antigravity/skills/` + `shared/skills/`) and a repo-local bundle (root `.agents/skills/`)—and verifies `agy agents` discovers `code-auditor` (while `mainAgent: false` specialist reviewers stay subagent-only) inside an isolated temp `HOME`. Skipped by default unless `RUN_LIVE_AGY_TESTS=1` is set (and `agy` is on `PATH`).
- **Live Hook, Repo Map & Statusline Execution**: Feeds normal, adversarial, empty, and malformed JSON payloads plus temp steering dirs, `.local/harnesses.env` variants, and Git repos to `session_start.sh`, `repo_map.py`, and `statusline.sh` (verifying fixed startup status, active-harness mode labels, and convention-presence labels without raw path/model/filename/symbol/env interpolation, `$HOME` boundary handling, omitted `git:` outside repos, `cache`/`quota` telemetry thresholds, and `AGY_REPO_MAP` guards).
- **Offline Usage & Cache Analyzer**: Tests `skills/retro/scripts/analyze_usage.py` across synthetic multi-model JSONL transcripts (Turn-0 baseline tax, per-model cache hit %, all 5 waste detectors, `--strict-privacy` masking, and `markdown`/`json`/`csv` outputs).
- **Rules, Links & Privacy Hygiene**: Enforces `24,000`-byte per-file caps, dual deployed-header heuristic budgets (`< 3,300` est. tokens global / `< 4,000` est. tokens combined), a `< 2,500` est. token global AGY skill metadata budget (`antigravity/skills/` + `shared/skills/`, currently `~1,553` est. tokens), zero frontmatter in `AGENTS.md`, valid skill frontmatter (including optional boolean `disable-model-invocation`), balanced code fences, valid relative Markdown links across `docs/**/*.md` (and any root `docs/**/*.md` if present), rules, skills (including root `.agents/skills/`), and agents, and zero leaked secrets or private identifiers.
- **Installer & Zero-Pollution**: Runs `setup.sh` syntax, `--help`, `--dry-run`, `--validate`, isolated temp-`HOME` install/idempotency/space-path/backup tests, and verifies a seeded temporary Kiro config root is completely unchanged before vs. after install.

See also: [Cheatsheet](cheatsheet.md) · [Desktop App (Antigravity 2.0)](desktop-app.md) · [Desktop Permissions](desktop-permissions.md) · [Orchestration & Models](orchestration-and-models.md)
