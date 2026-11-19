# Antigravity CLI Daily Cheatsheet

One-page operational reference for `agy` v1.5.12+, Orchestrator model switching, built-in quality tools, and verification commands.

---

## 1. CLI Flags & Interactive Commands (`agy`)

| Command / Flag | Purpose | Example |
|---|---|---|
| `agy` | Start interactive TUI (`Orchestrator (Neon)`, `agentMode: auto`) | `agy` |
| `agy --sandbox` | Launch TUI with OS namespace/cgroup sandbox enabled | `agy --sandbox` |
| `agy -p "<prompt>"` | Headless single-turn execution | `agy -p "Summarize module layout" --sandbox` |
| `agy --model <slug\|name>` | Override model (`--effort` forbidden with Orchestrator/compound slugs) | `agy --model gemini-pro-orchestrator-g1-pro` |
| `agy --effort <level>` | Set thinking depth (`low\|medium\|high\|xhigh\|max`, standalone only) | `agy --model gemini-4-hydrogen --effort medium -p "Lint"` |
| `agy --agent <name>` | Launch directly into a `mainAgent: true` custom agent | `agy --agent code-auditor -p "Audit staged diff"` |
| `agy --mode <mode>` | Override automation mode (`auto`, `accept-edits`, `plan`) | `agy --mode plan` |
| `agy --output-format json` | Emit structured JSON (`finished_reason` on early stop) | `agy -p "Audit" --output-format json --json-schema s.json` |
| `/model` (`←`/`→` or `Tab`) | Toggle Orchestrator planner (`Planner [Neon] Argon`) inside TUI | `/model` |
| `/plan` | Enter read-only planning before edits (`exit_plan_mode`) | `/plan Refactor health checks` |
| `/grill-me` | Interactive design interview to resolve tradeoffs before planning | `/grill-me Split health checks` |
| `/boost` | Deep multi-perspective reasoning and rigorous verification | `/boost Audit shared base refactor` |
| `agy agents` / `agy models` | List discovered custom agents / live account models | `agy agents` |
| `agy changelog` | Read Antigravity CLI release notes | `agy changelog \| head -n 60` |

---

## 2. Quality, Review & Git Tools

| Tool / Command | When to Use | What It Does |
|---|---|---|
| `code-auditor` | Before finishing non-trivial work | Read-only `pro` agent (`sandbox`) running linters, tests, edge-case & doc-sync review. |
| `design-spec` skill | Brainstorming or authoring a `docs/specs/` spec | Enforces a no-code gate, 3-assumption stress test, `docs/specs/` spec, and `code-auditor` critique. |
| `/ponytail` (`lite\|full\|ultra`) | Everyday implementation | Keeps diffs minimal (`full` default); use `ultra` to push back on bloat. |
| `/ponytail-review` | Before committing | Reviews diff correctness, load/edge behavior, missing tests, and over-engineering. |
| `/ponytail-audit` | Periodic repo cleanup | One-shot repo-wide scan for bugs, security holes, slow paths, and dead code. |
| `/ponytail-debt` | Tech debt check | Compiles all `shortcut:` comments into a prioritized debt ledger. |
| `/learn` | Right after a single correction | Interactive AGY command creating a propose-only rule/skill diff artifact (`learning_proposal.md`). |
| `retro` skill | End of a non-trivial session / weekly | Propose-only audit of `transcript.jsonl`, permissions, `Neon`/`Argon` routing, and rule bloat. |
| `commit` skill | When explicitly ready to commit | Guards `main`/`master`, scans secrets/AI attribution, verifies tests/docs, drafts commit. |

---

## 3. Multi-Agent Orchestration Commands

| Tier | Command / Tool | Best Use Case |
|---|---|---|
| **Tier 1 (Default)** | `Orchestrator (Neon)` / `(Argon)` | 80%+ of tasks: single-session Plan (`Neon`/`Argon`) + Execute (`Hydrogen`) loop. |
| **Tier 2** | `agy -p --mode auto --sandbox` | Single-turn headless scripts, CI checks, structured `--json-schema` outputs. |
| **Tier 3** | `run_workflow` *(v1.5.9+)* | Code-driven Python fan-out/aggregate (`agent()`, `parallel()`, `pipeline()`, `phase()`). |
| **Tier 4** | `/swarm "<task>"` + `/swarm board` (`alt+s`) | Preview & quota-heavy parallel workers on a shared board (`workspace:"share"\|"branch"`). |

---

## 4. Common Verification Loops (Python, Bash, IaC)

```bash
# Python package checks (prefer .venv/bin/* or uv run)
.venv/bin/pytest tests/ -q
.venv/bin/pytest tests/ -v --cov --cov-report=term
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/mypy src/ && .venv/bin/bandit -r src/

# Bash checks
bash -n script.sh && shellcheck script.sh

# Read-only IaC checks (apply/destroy/delete are denied in settings.json)
terraform fmt -check && terraform validate && terraform plan
helm lint chart/
kubectl get pods
```

---

## 5. Harness Maintenance (`antigravity-config`)

```bash
./setup.sh --work-dir ~/work/my-project   # Register workspace & refresh ~/.gemini/ links
./setup.sh --validate                     # Validate JSON, permissions syntax & scripts
./setup.sh --dry-run                      # Preview setup without modifying disk
./tests/run_tests.sh                      # Run full behavioral test suite
```

See also: [Orchestration & Models Guide](orchestration-and-models.md) · [Architecture & Safety Guide](architecture-and-safety.md)
