# Project Roadmap & Teamwork Swarm Backlog (TODO.md)

This document tracks the master roadmap, public GitHub sanitization plan, local multi-workspace integration, SRE/DevOps offload automation, and documentation deliverables for the [`antigravity-config`](README.md) repository.

It is structured into **non-overlapping workstreams (WS-1 through WS-5)** specifically engineered for parallel execution via Antigravity's `/teamwork` swarm (`gemini-3.8-flash`).

---

## Architecture & Portability Design: Public Repo vs. Local Work Machine

To ensure this repository is **100% clean for public GitHub release** (zero hardcoded personal paths, zero company/SRE repo paths, zero personal usernames) while **working seamlessly out-of-the-box on your local work machine** (`~/work/my-project`) and for any other developer who clones it:

1. **Dynamic Path Resolution in Git-Tracked Templates**:
   - Git-tracked files (`AGENTS.md`, `GEMINI.md`, `docs/*.md`, `tests/e2e/*.py`, `hooks/hooks.json`, `mcp/mcp_config.json`, `settings/settings.json`) must use portable placeholders (`__AGY_CONFIG_DIR__`, `__HOME__`, or `$HOME/personal/antigravity-config`) or dynamic runtime resolution (`Path(__file__).resolve().parents[2]` in Python tests) instead of hardcoded personal absolute paths.
2. **Local Environment Config (`.env.local` — Gitignored)**:
   - Commit a sanitized `.env.example` template with documented variables:
     - `AGY_CONFIG_DIR` (defaults to repo root)
     - `AGY_PRIMARY_WORKSPACE` (e.g., `$HOME/work` by default; set to `~/work/my-project` in `.env.local` on your machine)
     - `KIRO_CONFIG_ROOT` (defaults to `$HOME/.config/kiro` or local Kiro config path)
   - `.env.local` is strictly listed in `.gitignore` so your local work path (`~/work/my-project`) never leaks to GitHub.
3. **Smart `setup.sh` Local Materialization**:
   - When `./setup.sh` runs, it loads `.env.local` (if present) or `$HOME` defaults, and generates/updates the runtime configurations in `~/.gemini/antigravity-cli/settings.json` (adding `AGY_PRIMARY_WORKSPACE` to `trustedWorkspaces`), `~/.gemini/config/mcp_config.json`, and `.agents/hooks.json` with resolved absolute paths for the local machine—without dirtying `git status` on tracked template files!

---

## Workstream 1 (WS-1): Public GitHub Sanitization & Dynamic Local Installer
**Owner Role**: `sanitizer-installer`
**Owned Files**: `setup.sh`, `.gitignore`, `.env.example` (new), `settings/settings.json`, `mcp/mcp_config.json`, `hooks/hooks.json`, `AGENTS.md`, `GEMINI.md`, `tests/e2e/common.py`, `tests/e2e/test_runner.py`

- [x] **1.1 Create `.env.example` & Update `.gitignore`**:
  - [x] Create `.env.example` documenting `AGY_PRIMARY_WORKSPACE`, `AGY_EXTRA_TRUSTED_WORKSPACES`, and `KIRO_CONFIG_ROOT` with generic examples (`$HOME/work/my-project`).
  - [x] Update `.gitignore` to ignore `.env.local`, `tasks/work-orders/*.json`, `tasks/work-orders/*.md` (except `examples/`), and `tasks/handoffs/*.md` (except `examples/`), while keeping all 5 F12 boundary tests passing (`!AGENTS.md`, etc. untouched).
- [x] **1.2 Remove All Hardcoded Personal Paths**:
  - [x] In `tests/e2e/common.py` and `tests/e2e/test_runner.py`: Replace default personal path with `str(Path(__file__).resolve().parents[2])`.
  - [x] In `AGENTS.md` and `GEMINI.md`: Replace hardcoded personal paths with `~/personal/antigravity-config` (keep both files strictly `<= 24,000 bytes` and zero YAML frontmatter).
  - [x] In `settings/settings.json`, `mcp/mcp_config.json`, and `hooks/hooks.json`: Replace personal paths with portable paths or have `setup.sh` render local paths dynamically while keeping the JSON files 100% valid against `SETTINGS_SCHEMA`, `MCP_CONFIG_SCHEMA`, and `HOOKS_CONFIG_SCHEMA`.
- [x] **1.3 Upgrade `setup.sh` for Multi-User & Work Machine Support**:
  - [x] Source `.env.local` if present; support `--work-dir <path>` CLI flag to register a local target workspace (such as `~/work/my-project`) into `.env.local` and `trustedWorkspaces`.
  - [x] Ensure `setup.sh --help`, `setup.sh --dry-run`, and `setup.sh --validate` pass all existing E2E tests.

---

## Workstream 2 (WS-2): Offload CLI Automation & SRE/DevOps Templates
**Owner Role**: `tooling-engineer`
**Owned Files**: `bin/agy-offload` (new), `bin/work-order-gen.py` (new), `bin/validate-handoff.py` (new), `schemas/work-order.schema.json` (new), `schemas/handoff-result.schema.json` (new), `skills/task-offload/references/sre-offload-templates.md` (new), `tasks/examples/` (new)

- [x] **2.1 Offload Wrapper CLI (`bin/agy-offload`)**:
  - [x] POSIX/Bash script (`set -euo pipefail`) that lets the user or Kiro CLI offload tasks targeting an external directory (e.g., `~/work/my-project` or `$AGY_PRIMARY_WORKSPACE`) **without creating any Antigravity config files in the target repo** (strict zero-pollution).
  - [x] Support flags: `--target-dir <dir>`, `--domain <coding|research|documentation|audit>`, `--tier <flash|argon>`, `--task-id <id>`, `--prompt <text>`, `--verify-cmd <cmd>`, `--dry-run`, `--help`.
  - [x] Store work orders and resulting 5-component handoff reports inside `antigravity-config/tasks/` so the target SRE repository stays 100% clean.
- [x] **2.2 Work Order Generator & Handoff Validator (`bin/work-order-gen.py` & `bin/validate-handoff.py`)**:
  - [x] `bin/work-order-gen.py`: CLI tool to scaffold valid JSON/Markdown work orders conforming to `WORK_ORDER_SCHEMA` (`taskId`, `domain`, `tier`, `instructions`, `verificationMethod`).
  - [x] `bin/validate-handoff.py`: Standalone validator checking that handoff reports contain all 5 mandatory sections (`Observation`, `Logic Chain`, `Caveats`, `Conclusion`, `Verification Method`) and zero leaked secrets.
- [x] **2.3 Generic SRE & DevOps Offload Templates (`skills/task-offload/references/sre-offload-templates.md`)**:
  - [x] Reusable, company-agnostic work order templates for daily SRE/DevOps token-saving tasks:
    1. **Python Lint & Typecheck Fix Loop**: Offloading `ruff check`, `mypy`, and `pytest` fixture generation.
    2. **Read-Only Infrastructure & Manifest Audit**: Offloading Terraform/Kubernetes/YAML static analysis and drift/schema checks (strictly read-only, never `apply`).
    3. **Codebase & Script Discovery Sweep**: Offloading AST/grep symbol mapping across automation scripts.
    4. **Runbook & Post-Incident Documentation Synthesis**: Offloading markdown runbook tables and documentation updates.
  - [x] Update `skills/task-offload/SKILL.md` with a valid relative link to `references/sre-offload-templates.md` (keeping `SKILL.md <= 15,000 bytes`).

---

## Workstream 3 (WS-3): Core Dual-Agent & Onboarding Documentation (`docs/` Part 1)
**Owner Role**: `docs-workflow`
**Owned Files**: `README.md`, `docs/architecture-guide.md`, `docs/task-delegation-guide.md`, `docs/quickstart.md` (new), `docs/dual-agent-playbook.md` (new), `docs/cheatsheet.md` (new)

- [x] **3.1 Sanitize Existing Docs (`docs/architecture-guide.md` & `docs/task-delegation-guide.md`)**:
  - [x] Replace hardcoded personal paths with portable `~` or `$HOME` paths while preserving all existing test invariants (24KB rule cap mention, 20,000 token budget mention, 4 domains, Protocols A/B/C, 5-component handoff, >4KB file size, balanced code blocks, valid relative links).
- [x] **3.2 Polish Root `README.md`**:
  - [x] Add Mermaid/ASCII dual-agent workflow diagram and Token Conservation Economics section.
  - [x] Document the new `.env.local` / `./setup.sh --work-dir` setup so any public GitHub user can configure their own target work directory in 1 command.
  - [x] Document `bin/agy-offload`, subagent catalog (`offload-worker`, `researcher`, `code-auditor`), modular skills catalog, and Ponytail usage.
- [x] **3.3 Author `docs/quickstart.md`**:
  - [x] 5-minute step-by-step onboarding guide from `git clone` → `.env.local` → `./setup.sh` → first offload task.
- [x] **3.4 Author `docs/dual-agent-playbook.md`**:
  - [x] Concrete operational recipes for Protocol A (File Handoff), Protocol B (Headless JSON CLI), and Protocol C (Split-Terminal tmux/WSL workflow).
  - [x] Practical examples showing how to cut Kiro CLI Pro+ token burn by 60–80% on daily SRE/engineering repositories while preserving zero repository pollution.
- [x] **3.5 Author `docs/cheatsheet.md`**:
  - [x] One-page command quick reference covering `agy` flags, `/teamwork`, `/ponytail`, subagent invocations, `bin/agy-offload` recipes, and test runner flags.

---

## Workstream 4 (WS-4): Customization, Hooks, Ponytail & Testing Guides (`docs/` Part 2)
**Owner Role**: `docs-platform`
**Owned Files**: `docs/subagents-guide.md` (new), `docs/skills-guide.md` (new), `docs/hooks-and-safety.md` (new), `docs/ponytail-guide.md` (new), `docs/testing-guide.md` (new), `docs/TEST_READY.md`, `docs/TEST_INFRA.md`

- [x] **4.1 Sanitize `docs/TEST_READY.md` & `docs/TEST_INFRA.md`**:
  - [x] Replace hardcoded user paths with portable repository paths while keeping all Feature 14 & Feature 15 test assertions passing.
- [x] **4.2 Author `docs/subagents-guide.md`**:
  - [x] Deep dive into `.agents/agents/*.md` frontmatter schema (`name`, `description`, `subagent`, `tools`, `model`, `commandExecutionPolicy`), least-privilege tool scoping, and how to add custom domain subagents.
- [x] **4.3 Author `docs/skills-guide.md`**:
  - [x] Guide to progressive disclosure (`SKILL.md <= 15KB` + `references/`), third-person trigger descriptions, path traversal prevention, and skill auto-discovery.
- [x] **4.4 Author `docs/hooks-and-safety.md`**:
  - [x] Complete reference for `hooks/hooks.json`, protojson camelCase payloads (`SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`), and how the 6 scripts in `hooks/scripts/` enforce safety and zero-pollution.
- [x] **4.5 Author `docs/ponytail-guide.md`**:
  - [x] Guide to Ponytail lazy senior dev mode (`lite`, `full`, `ultra`), `/ponytail`, `/ponytail-review`, `/ponytail-audit`, `/ponytail-debt`, `/ponytail-gain`, and combining Ponytail with `offload-worker` for minimal diffs.
- [x] **4.6 Author `docs/testing-guide.md`**:
  - [x] Guide to the 5-tier E2E test suite (`./tests/run_e2e_tests.sh`), explaining Tiers 1–5 and how to add new boundary/adversarial tests.

---

## Workstream 5 (WS-5): Public Release Audit & Full E2E Verification Gate
**Owner Role**: `verifier`
**Access Mode**: Read & Test Execution (`./tests/run_e2e_tests.sh`, `bin/validate-handoff.py`, `grep` audits)

- [ ] **5.1 Zero Personal/Company Data Audit**:
  - [ ] Run regex/grep scans across all git-tracked files to verify **zero occurrences** of personal usernames, work paths, or any private tokens/keys.
- [ ] **5.2 Full 171-Test E2E Harness Verification**:
  - [ ] Run `./tests/run_e2e_tests.sh` across all 5 tiers and verify 100% pass rate (`171/171 passed`).
  - [ ] Run `./setup.sh --validate` and `./setup.sh --dry-run` and verify exit code 0.
- [ ] **5.3 CLI Tooling & Markdown Link Verification**:
  - [ ] Test `bin/work-order-gen.py`, `bin/validate-handoff.py`, and `bin/agy-offload --dry-run`.
  - [ ] Verify every new and updated markdown file has balanced fenced code blocks (` ``` `) and zero broken relative links.
