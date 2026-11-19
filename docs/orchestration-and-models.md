# Orchestration & Models Guide (`agy` v1.5.12+)

How **Antigravity Orchestrator** works, which model or orchestration tier to choose for each workload, and how to handle rate limits and quota failover.

---

## 1. How Antigravity Orchestrator Works

Instead of sending an entire session to one static model, **Orchestrator** pairs a deep-reasoning planner with **Gemini 4 Hydrogen** inside a single continuous conversation:

```text
                       NATIVE AGY ORCHESTRATOR LOOP
┌────────────────────────────────────────────────────────────────────────┐
│ PLANNER TIER: Gemini 4 Neon / Gemini 4 Argon / Gemini 4 Carbon         │
│  • Read-only codebase exploration & convention discovery               │
│  • Produces concrete step-by-step plan & verification criteria         │
│  • Re-plans dynamically via [plan review] when friction appears        │
└──────────────────────────┬───────────────────────────▲─────────────────┘
                           │ exit_plan_mode            │ enter_plan_mode
                           ▼                           │ (2nd failure / scope change)
┌──────────────────────────────────────────────────────┴─────────────────┐
│ EXECUTOR TIER: Gemini 4 Hydrogen                                       │
│  • Fast, accurate edits (`edit_file` / `write_file`)                   │
│  • Runs tests, linters, and typecheckers inside `--sandbox`            │
│  • Reports verbatim exit codes and outputs back to the planner         │
└────────────────────────────────────────────────────────────────────────┘
```

### Selecting & Switching Planners
- **Default**: [settings.json](../settings/settings.json) sets `"model": "Orchestrator (Neon)"` (`gemini-pro-orchestrator-neon`).
- **Interactive `/model` menu (v1.5.10+)**: Available planners collapse into a single `Orchestrator` row (`Planner [Neon] Argon`); toggle with `←`/`→` or `Tab`.
- **CLI flags / settings**: Always pass full display names (`"Orchestrator (Neon)"`) or exact slugs (`gemini-pro-orchestrator-neon`, `gemini-pro-orchestrator-g1-pro`).
- **Effort rule**: Never pass `--effort` or `/effort` with Orchestrator models—Orchestrator manages planner/executor thinking budgets internally.

---

## 2. Official AGY v1.5.12 Model Roster (`agy models`)

| Model Slug (`--model`) | Display Name | Planner / Executor | `--effort` Support | Best For |
|---|---|---|---|---|
| `gemini-pro-orchestrator-neon` | **Orchestrator (Neon)** *(Default)* | Neon + Hydrogen | Internal only *(no `--effort`)* | Daily driver: features, script authoring, tests, refactors, docs. |
| `gemini-pro-orchestrator-g1-pro` | **Orchestrator (Argon)** | Argon + Hydrogen | Internal only *(no `--effort`)* | Shared base-layer refactors, concurrency bugs, deep audits. |
| *(Enterprise / ADC / Ultra)* | **Orchestrator (Carbon)** | Carbon (High) + Hydrogen (High) | Internal only *(no `--effort`)* | Long-horizon enterprise architecture when enabled on plan. |
| `gemini-4-neon-{low,medium,high,xhigh}` | Gemini 4 Neon | Standalone | `low\|medium\|high\|xhigh` | Direct single-model work needing manual `--effort` control. |
| `gemini-4-hydrogen-{low,medium,high,xhigh}` | Gemini 4 Hydrogen | Standalone (1M ctx) | `low\|medium\|high\|xhigh` | Fast mechanical lint-fix loops, repetitive edits, failover. |
| `gemini-4-argon-{low,medium,high}` | Gemini 4 Argon | Standalone | `low\|medium\|high` | Standalone deep static/security analysis. |
| *(Enterprise / ADC / API Key)* | Gemini 4 Carbon | Standalone | `low\|medium\|high` | Long-horizon reasoning on supported plans. |
| `gemini-3.8-flash-{low,medium,high}` | Gemini 3.8 Flash | Standalone (1M–2M) | `low\|medium\|high` | Broad read-only sweeps (`research`), bulk docs, quota failover. |
| `claude-sonnet-5-5-{low,medium,high}` | Claude Sonnet 5.5 | Standalone | `low\|medium\|high` | Cross-model review when Anthropic quota is available. |
| `claude-opus-5-5-{low,medium,high}` | Claude Opus 5.5 | Standalone | `low\|medium\|high` | Heaviest cross-model architectural review. |
| `gpt-oss-120b-medium` | GPT-OSS 120B (Medium) | Standalone | Fixed (`medium`) | Alternative open-weights endpoint. |

> **Compound Slug Rule**: Never combine compound slugs ending in `-low`, `-medium`, `-high`, or `-xhigh` with a conflicting `--effort` flag; use either `--model <base> --effort <level>` or the compound slug alone.

---

## 3. Task Routing Matrix

| Workload | Recommended Choice | Notes |
|---|---|---|
| **New feature / script / TDD suite** | `Orchestrator (Neon)` | Default; Neon plans boundaries + test cases, Hydrogen writes and runs `pytest`/`ruff`/`mypy`. |
| **Shared base module / tricky refactor** | `Orchestrator (Argon)` | Flip Planner to `Argon` via `/model` + `Tab`; catches subtle caller regressions upfront. |
| **Pre-commit independent code audit** | `code-auditor` (`pro`, `sandbox`) | Read-only second pair of eyes that cannot modify files. |
| **Mechanical `ruff`/`mypy` convergence** | `Gemini 4 Hydrogen (Medium)` | Skip planner overhead for pure syntax/type fix loops. |
| **Quick codebase search / read-only Q&A** | Built-in `research` subagent | Read-only sandbox exploration without cluttering main context. |
| **Multi-file independent fan-out** | `run_workflow` (Tier 3) | Parallel per-file analysis/edits returning strict JSON schemas. |
| **Parallel multi-worker epic** | `/swarm` + `/swarm board` (Tier 4) | Use only for genuinely decoupled workstreams needing peer/verifier boards. |

---

## 4. The 4-Tier Orchestration Spectrum

Select the lightest tier that solves the task cleanly:

1. **Tier 1 — Single-Session Orchestrator (`Orchestrator (Neon)` / `(Argon)`)**:
   Default for **80%+** of tasks. Zero inter-agent prompt duplication, shared conversation memory, automatic Plan ↔ Execute loops.
2. **Tier 2 — Headless CLI (`agy -p`)**:
   Non-interactive single-turn runs for scripts/CI with `--mode auto --sandbox`, `--output-format json`, `--json-schema`, and `finished_reason` (`print_timeout`, `interrupted`, `error` in v1.4.11+).
3. **Tier 3 — Dynamic Workflows (`run_workflow`, v1.5.9+)**:
   Bundled Python script using `agent()`, `parallel()`, `pipeline()`, `phase()`, `call_tool()`, and `trajectory()`. Ideal when orchestration is naturally a loop over N files or review angles; assign `model="flash"` or `"flash_lite"` for wide fan-out and `"pro"` for synthesis.
4. **Tier 4 — Native Swarms (`/swarm` / `/teamwork`, v1.5.5+)**:
   *(Preview & quota heavy.)* Spawns independent workers collaborating on a shared message board with `/swarm board` (`alt+s`), `workspace:"share"` (copies uncommitted Git changes too, v1.5.5+) or `"branch"`, live `swarm{action:"model"}` failover, and app-data state isolation (`/teamwork` state lives under CLI app data dir, not `.agents/teamwork/`).

---

## 5. Rate Limits & Quota Failover Playbook (v1.5.10+)

- **Automatic Transient Retry**: AGY CLI v1.5.10+ automatically waits and retries transient `429` / capacity delays up to **4 minutes** before failing a turn.
- **Hard Ceilings**: Weekly quota, prepaid balance, or spend-cap limits stop immediately. Step down smoothly without losing workspace changes:
  1. Preserve diffs if needed (`git diff > /tmp/in_flight.patch`).
  2. Step down the cascade: **`Orchestrator (Argon)` → `Orchestrator (Neon)` → `Gemini 4 Hydrogen (High/Medium)` → `Gemini 3.8 Flash (High)`**.
  3. Switch live via `/model`, ephemeral override (`agy --settings '{"model":"Gemini 4 Hydrogen (High)"}' -c`), or `swarm{action:"model", name:"<worker>", model:"gemini-4-hydrogen-high"}` inside swarms (never `kill` and re-`add` a quota-stalled worker).

---

See also: [Cheatsheet](cheatsheet.md) · [Architecture & Safety Guide](architecture-and-safety.md)
