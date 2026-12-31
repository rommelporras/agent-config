# Antigravity CLI Daily Cheatsheet

One-page operational reference for `agy` v1.5.12+, model switching, review/spec/git skills, and verification commands.

---

## 1. CLI Flags & Interactive Commands (`agy`)

> **Tip**: Launch plain `agy` instead of `--dangerously-skip-permissions`. With `agentMode: "auto"` and `enableTerminalSandbox: true`, safe workspace reads, edits, and tests run automatically while `ask` gates still protect commits, pushes, and package installs.

| Command / Flag | Purpose | Example |
|---|---|---|
| `agy` | Start TUI (`Orchestrator (Neon)`, `auto` mode, OS sandbox) | `agy` |
| `agy --sandbox` | Explicitly force OS namespace/cgroup terminal sandbox | `agy --sandbox` |
| `agy -p "<prompt>"` | Headless single-turn execution | `agy -p "Summarize module layout" --sandbox` |
| `agy --model <slug\|name>` | Override model (`--effort` forbidden with Orchestrator/compound slugs) | `agy --model gemini-4-neon-high` |
| `agy --effort <level>` | Set thinking depth (`low\|medium\|high\|xhigh`, standalone models only) | `agy --model gemini-4-hydrogen --effort medium -p "Lint"` |
| `agy --agent <name>` | Launch directly into a `mainAgent: true` custom agent | `agy --agent code-auditor -p "Audit staged diff"` |
| `agy --mode <mode>` | Override automation mode (`auto`, `accept-edits`, `plan`) | `agy --mode plan` |
| `agy --output-format json` | Emit structured JSON (`finished_reason` on early stop) | `agy -p "Audit" --output-format json --json-schema s.json` |
| `/model` (`←`/`→` or `Tab`) | Switch between `Orchestrator (Neon)` (default) and standalone `Gemini Neon (Medium\|High)` | `/model` |
| `/plan` | Enter read-only planning before edits (`exit_plan_mode`) | `/plan Refactor health checks` |
| `/grill-me` | Interactive design interview (no spec file created) | `/grill-me Split health checks` |
| `/boost` | Deep multi-perspective reasoning and rigorous verification | `/boost Audit shared base refactor` |
| `agy agents` / `agy models` | List discovered custom agents / live account models | `agy agents` |
| `agy changelog` | Read Antigravity CLI release notes | `agy changelog \| head -n 60` |

---

## 2. Quality, Spec & Git Skills (`21` Installed: `6` Dedicated + `15` Shared)

For lifecycle order, `"use X, not Y"` tie-breakers, and copy-paste example prompts, see the [Skills & Workflows Guide](skills-guide.md).

| Tool / Command | When to Use | What It Does |
|---|---|---|
| `code-auditor` | Before finishing `>= 3`-file or risky changes | Read-only `pro` agent (`sandbox`) for diff audits, linters, tests & Spec Review. |
| `upgrade-provenance-reviewer`, `state-transition-reviewer`, `delivery-boundary-reviewer` | Persisted-data/upgrade, lock/limit/async, or boundary changes | Subagent-only (`mainAgent: false`, `inherit`, `sandbox`) specialist reviewers running isolated temp-dir fixtures. |
| `milestone-signoff` (`/milestone-signoff`) | Before review handoffs or release signoff | Pins candidate SHA/diff, runs baseline + independent checks, records `[runtime]`/`[code inspection]` table & mode-aware handoff prompt. |
| `investigate-first` | Unknown causes, regressions, or `why` history questions | Checks git/PR history first, ranks hypotheses, and falsifies repeated failed premises before edits. [Skill](../../shared/skills/investigate-first/SKILL.md) |
| `surgical-patch` | Bug fixes or small behavior changes | Writes a failing regression test first and patches at the narrowest responsible layer. [Skill](../../shared/skills/surgical-patch/SKILL.md) |
| `migration` | Schema, data, API, protocol, or config transitions | Maps compatibility windows, forward paths, and rollback proof before editing. [Skill](../../shared/skills/migration/SKILL.md) |
| `spec-plan-critic` | Before implementing a spec or multi-step plan | Read-only critique for missing edge cases, naming/layout semantics, ordering & verification gaps. [Skill](../../shared/skills/spec-plan-critic/SKILL.md) |
| `diff-review` (`/diff-review`) | Read-only review of code or diffs | Separates required defects (Tier 1-2) from optional readability notes (Tier 3-4) with `file:line` evidence. [Skill](../../shared/skills/diff-review/SKILL.md) |
| `blast-radius` (`/blast-radius`) | Small or risky diff with hidden downstream impact | Traces breakage outside the diff and proves the core safety fact by running code. [Skill](../../shared/skills/blast-radius/SKILL.md) |
| `no-comments` (`/no-comments`) | Post-refactor or comment/suppression cleanup | Audits comments and lint/type suppressions (`KILL`, `FIX ROOT`, `ENCODE & DELETE`, `REVIEW`, `KEEP`). [Skill](../../shared/skills/no-comments/SKILL.md) |
| `humanizer` (`/humanizer`) | Human-facing docs, READMEs, guides, and prose | Strips AI writing tells and de-densifies prose while locking code, flags, tables, badges, and `#anchor` headings. [Skill](../../shared/skills/humanizer/SKILL.md) |
| `go-systems-security` | Go systems, CLI, `net/http`, FS/Git confinement | Enforces `openat`/`statfs` FD-bound checks, locking, offline Git bounds & loopback HTTP isolation. |
| `python-systems-sre` | Python 3.12+ CLI, AWS/cloud SRE, standalone scripts, localhost FastAPI | Enforces `uv`-only packaging, headless core boundaries, `ruff`/`mypy`, Boto3/SSO resilience & loopback UI guards. |
| `react-vite-ts` | React 19 + TypeScript + Vite SPA work | Enforces untrusted Markdown/diff safety, runtime API guards, devtool UX, a11y & compiled-bundle Playwright checks. |
| `design-spec` skill | Authoring a saved design spec / RFC | Enforces a no-code gate, 3-assumption stress test, spec skeleton & active-harness critic check. |
| `in-your-own-words` (`/in-your-own-words`) | Explicit goal restatement check | Restates the user's goals and problem in plain words before acting. [Skill](../skills/in-your-own-words/SKILL.md) |
| `/checkpointed-code-audit` | Explicit read-only audit across sessions | Records evidence, test gaps, and a parity plan in `spec.md`. [Skill](../../shared/skills/checkpointed-code-audit/SKILL.md) |
| `/checkpointed-slice-executor` | Explicit planning or execution from an audit spec | Saves decisions and checkpoints in `plan.md`, then commits one verified slice at a time after approval. [Skill](../../shared/skills/checkpointed-slice-executor/SKILL.md) |
| `commit` skill | When explicitly ready to commit | Matches repo commit conventions first, scans secrets/attribution, runs gates & writes commit bodies. |
| `handoff` (`/handoff`) | Before switching agents/harnesses or quota pause | Writes concise repo-root `HANDOFF.md` (< 60 lines), syncs checklists & outputs 1-line mode-aware resume prompt. |
| `ship` (`/ship`) | Landing `feature/*` or releasing on `main` | Pushes `feature/*`, creates/merges PR on green CI, or bumps SemVer, `CHANGELOG.md`, tag & GitHub Release. |
| `/learn` | Right after a single correction | Interactive AGY command creating a propose-only rule/skill diff (`learning_proposal.md`). |
| `/learn-brain-sweep` *(repo-local)* | Periodic cross-surface sweep in `tethys` | Explicit-only 4-stage sweep (`scan` -> 2A -> blind 2V -> `publish`); defaults to `0600` local digest, supports opt-in private backlog repo. [Skill](../../.agents/skills/learn-brain-sweep/SKILL.md) |
| `retro` skill | End of a friction-heavy session / weekly | Propose-only audit of `transcript.jsonl` (`analyze_usage.py`), permissions, planner routing, and rule bloat (`prose-ablation.md`). |
| `correct` (`/correct`) | Recurring mistakes inside a target repository | Mines git/review history and prevents mistake classes via architecture, types/lints/CI, tests, then docs. [Skill](../../shared/skills/correct/SKILL.md) |
| `/ponytail` (`lite\|full\|ultra`) *(optional `ponytail` plugin)* | Everyday implementation | Keeps diffs minimal (`full` default); `ultra` pushes back on bloat. |
| `/ponytail-review`, `-audit`, `-debt` *(optional `ponytail` plugin)* | Diff review / cleanup / tech debt | Reviews correctness & bloat, audits whole repos, or lists `shortcut:` debt. |

---

## 3. Multi-Agent Orchestration

| Tier | Mechanism | Best Use Case |
|---|---|---|
| **Tier 1 (Default)** | `Orchestrator (Neon)` | Single-session Plan (`Neon`) + Execute (`Hydrogen`) loop; switch to standalone `Gemini Neon (Medium\|High)` for direct effort control. |
| **Tier 2** | `agy -p --mode auto --sandbox` | Single-turn headless scripts, CI checks, structured `--json-schema` outputs. |
| **Tier 3** | `run_workflow` *(agent tool — ask the agent)* | Code-driven Python fan-out/aggregate (`agent()`, `parallel()`, `pipeline()`, `phase()`). |
| **Tier 4** | `/swarm "<task>"` + `/swarm board` (`alt+s`) | Preview & quota-heavy parallel workers on a shared board (`workspace:"share"\|"branch"`). |

---

## 4. Common Verification Loops (Go, TypeScript/Vite, Python, Bash, IaC)

```bash
# Go checks (pass GOCACHE=/tmp/go-build if sandbox blocks ~/.cache/go-build)
gofmt -l . && go vet ./... && go test -race ./...
staticcheck ./... && govulncheck ./...

# TypeScript / Vite / compiled-bundle browser checks
npm run typecheck && npm run lint && make test-browser

# Python checks (prefer uv run or .venv/bin/*)
uv run pytest tests/ -q
.venv/bin/pytest tests/ -v --cov --cov-report=term
uv run ruff check . && uv run ruff format --check .
uv run mypy src/ && uv run bandit -r src/

# Bash checks
bash -n script.sh && shellcheck script.sh

# Read-only IaC checks (mutating apply/destroy/delete are denied in settings.json)
terraform fmt -check && terraform validate && terraform plan
helm lint chart/
kubectl get pods
```

---

## 5. Harness Maintenance

Root `../setup.sh` resolves active harnesses in order: `--harnesses <list>` > `ACTIVE_HARNESSES` env var > `../.local/harnesses.env` (copied from [harnesses.env.example](../../harnesses.env.example)) > default `antigravity`-only. `SessionStart` surfaces the resolved mode (`AGY-only`, `AGY+Codex`, `AGY+Claude`, or `AGY+Codex+Claude`).

```bash
# Materialize .local/ configs, then link active harnesses and key-merged settings.json via root ../setup.sh
./setup.sh --materialize-only --work-dir ~/work/my-project
../setup.sh --dry-run                   # Preview setup without modifying disk
../setup.sh --check                       # Check convergence (exit 2 on drift)
../setup.sh                               # Apply idempotently (with ~/.tethys-backup/ rollback)
../setup.sh --harnesses antigravity,codex # Override active harnesses for this run
./setup.sh --plugins                      # Install/update optional third-party plugins in ~/.gemini/config/plugins/
./setup.sh --validate                     # Validate JSON, command(...) permissions, scripts & bash -n
./tests/run_tests.sh                      # Run full suite (live agy tests opt-in via RUN_LIVE_AGY_TESTS=1)
python3 ~/.gemini/config/skills/retro/scripts/analyze_usage.py --days 7 --format markdown  # Offline token/cache audit
```

To trust additional directories (including paths with spaces), set colon-separated `AGY_EXTRA_TRUSTED_WORKSPACES="/path/one:/path/with spaces"` in `.env.local` and re-run `./setup.sh --materialize-only` (plus `../setup.sh` to refresh `~/.gemini/` links).

See also: [Orchestration & Models](orchestration-and-models.md) · [Architecture & Safety](architecture-and-safety.md)
