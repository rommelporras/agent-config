# Skills & Workflows Guide

Human-facing lifecycle reference for the **21 installed Antigravity skills** (`6` dedicated + `15` shared), **4 custom agents**, and built-in AGY commands. This file is documentation only and consumes **0** tokens in agent prompts.

## How AGY Loads Customizations

| Tier | Examples | Cost per turn |
|---|---|---|
| **Persistent** (`always_on` rules) | `AGENTS.md`, `antigravity-workflow.md`, `shared/AGENTS.md` | Full text on every turn (stays `< 4,000` est. tokens here; AGY cap is `20,000`). |
| **Metadata only** | Skill `name` + `description`, custom agent `description` | Short summary on every turn (shares AGY's `20,000`-token customization budget). |
| **On-demand** | Full `SKILL.md` bodies, `references/*.md`, transient subagents | **0** tokens until matched, `@`-mentioned, or invoked with `/<name>`. |

---

## Workflow Lifecycle Map

### 1. Understand & Scope

| Skill / Command | Invocation | When to use |
|---|---|---|
| [in-your-own-words](../skills/in-your-own-words/SKILL.md) | Explicit `/in-your-own-words` | Force a plain-words restatement of goals before starting a hard or ambiguous task. |
| `/grill-me` *(built-in)* | Explicit `/grill-me` | Quick interactive alignment interview with no saved spec file. |
| [design-spec](../skills/design-spec/SKILL.md) | Auto / `/design-spec` | Brainstorming or authoring a saved design spec/RFC with a no-code gate and critic check. |
| [investigate-first](../../shared/skills/investigate-first/SKILL.md) | Auto / `/investigate-first` | Read-only diagnosis of unknown bugs, regressions, or *"why does X work this way?"* (`git log`/PR history first). |
| [spec-plan-critic](../../shared/skills/spec-plan-critic/SKILL.md) | Auto / `/spec-plan-critic` | Read-only critique of specs and implementation plans before coding starts. |
| [checkpointed-code-audit](../../shared/skills/checkpointed-code-audit/SKILL.md) | Explicit `/checkpointed-code-audit` | Multi-session read-only audit of a target folder writing a resumable `spec.md`. |

### 2. Build & Fix

| Skill / Command | Invocation | When to use |
|---|---|---|
| `Orchestrator (Neon)` / standalone `Gemini Neon (Medium\|High)` | Default `/model` | Connected multi-file feature or refactor inside one chat (`Orchestrator (Neon)` default; standalone `Gemini Neon (High)` for complex invariants/security). |
| `/boost` *(built-in)* | Explicit `/boost` | One deep, slippery bug with a real check that benefits from challenge-and-retry rounds. |
| [surgical-patch](../../shared/skills/surgical-patch/SKILL.md) | Auto / `/surgical-patch` | Bug fixes or small behavior changes with Proof of Red and narrowest-layer edits. |
| [migration](../../shared/skills/migration/SKILL.md) | Auto / `/migration` | Reversible schema, data, API, protocol, config, or dependency transitions requiring rollback proof. |
| [go-systems-security](../../shared/skills/go-systems-security/SKILL.md) | Auto | Security-critical Go 1.24+ systems, FS confinement, locking, bounded Git/subprocess, and loopback HTTP. |
| [python-systems-sre](../../shared/skills/python-systems-sre/SKILL.md) | Auto | Python 3.12+ CLIs, `uv` packaging, AWS/cloud automation, scripts, and localhost FastAPI backends. |
| [react-vite-ts](../skills/react-vite-ts/SKILL.md) | Auto | React 19 + TypeScript + Vite SPAs, untrusted rendering, runtime API validation, and Playwright checks. |
| [checkpointed-slice-executor](../../shared/skills/checkpointed-slice-executor/SKILL.md) | Explicit `/checkpointed-slice-executor` | Plan and execute approved atomic slices from an audit `spec.md` with 5-hour-limit resume via `plan.md`. |
| `/run-workflow` *(built-in)* | Explicit `/run-workflow` | Uniform checklist or staged script fanned out across many files with lighter models. |
| `/swarm` *(built-in)* | Explicit `/swarm` | Decoupled parallel tracks (2–3 workers + `@verifier`) coordinating on a shared board. |

### 3. Review & Harden

| Skill / Agent | Invocation | When to use |
|---|---|---|
| [diff-review](../../shared/skills/diff-review/SKILL.md) | Auto / `/diff-review` | Strictly read-only Tier 1–4 review of a code diff or PR with `file:line` evidence (`$diff-review` in Codex). |
| [blast-radius](../../shared/skills/blast-radius/SKILL.md) | Auto / `/blast-radius` | Small or risky diff where hidden breakage lives **outside** the diff; proves the core safety fact by running code. |
| [code-auditor](../.agents/agents/code-auditor.md) | Subagent / `--agent code-auditor` | Independent read-only `pro` auditor for `>= 3`-file diffs, linters, tests, and Spec Review mode. |
| [milestone-signoff](../skills/milestone-signoff/SKILL.md) | Explicit `/milestone-signoff` | Pinned SHA baseline + invariant table + mode-aware copy-ready handoff or release signoff. |
| [upgrade-provenance-reviewer](../.agents/agents/upgrade-provenance-reviewer.md) | Subagent | Earlier-writer + candidate-reader persisted-data and provenance checks in a `/tmp` checkout. |
| [state-transition-reviewer](../.agents/agents/state-transition-reviewer.md) | Subagent | Controlled interleaving tests for locks, auth, revisions, limits, and async editors. |
| [delivery-boundary-reviewer](../.agents/agents/delivery-boundary-reviewer.md) | Subagent | Inspect delivered bytes, metadata, and denied side effects across CLI/HTTP/browser/FS/export boundaries. |
| [no-comments](../../shared/skills/no-comments/SKILL.md) | Explicit `/no-comments` | Strip unnecessary comments and lazy lint/type suppressions while preserving unverified external claims under `REVIEW`. |
| [humanizer](../../shared/skills/humanizer/SKILL.md) | Auto / `/humanizer` | Rewrite and de-densify human-facing Markdown docs, guides, and prose while locking code, flags, tables, and `#anchor` headings. |

### 4. Land & Pause

| Skill / Command | Invocation | When to use |
|---|---|---|
| [commit](../skills/commit/SKILL.md) | Explicit / `/commit` | Local commit matching repo conventions with secret/attribution scan, checks, and mandatory bodies on non-trivial changes. |
| [ship](../../shared/skills/ship/SKILL.md) | Explicit `/ship` | Land a verified `feature/*` branch via PR/CI merge, or bump SemVer, `CHANGELOG.md`, tag, and GitHub Release on `main`. |
| [handoff](../../shared/skills/handoff/SKILL.md) | Explicit `/handoff` | Write a concise repo-root `HANDOFF.md` (`< 60` lines) before switching agents or pausing on quota limits. |

### 5. Improve

| Skill / Command | Invocation | When to use |
|---|---|---|
| `/learn` *(built-in)* | Explicit `/learn` | Capture a single session correction immediately as a reviewable rule or skill diff. |
| [retro](../skills/retro/SKILL.md) | Auto / `/retro` | Propose-only audit of session transcripts, cache/token waste, permissions, and rule bloat (includes `prose-ablation.md`). |
| [learn-brain-sweep](../../.agents/skills/learn-brain-sweep/SKILL.md) | Explicit `/learn-brain-sweep` *(repo-local)* | Cross-surface transcript sweep writing a sanitized `0600` local digest (default) or opt-in private-repo Issues; zero external-repo token cost. |
| [correct](../../shared/skills/correct/SKILL.md) | Explicit `/correct` | Mine a **target repository** for repeated agent mistakes and prevent them via architecture, types/lints/CI, tests, then docs. |

---

## Tie-Breakers ("Use X, Not Y")

| Confused pair | Pick this | Not that |
|---|---|---|
| Quick alignment vs. saved spec | `/grill-me` for fast Q&A in chat | `design-spec` when you want a saved spec, critic loop, and doc-ripple check |
| Unknown cause vs. known bug | `investigate-first` (read-only cause or `why` history) | `surgical-patch` once you know what to fix and want a Proof-of-Red patch |
| Reviewing a diff | `diff-review` for read-only Tier 1–4 code review | `blast-radius` to run real probes for breakage **outside** the diff |
| Diff review vs. full signoff | `code-auditor` / `diff-review` for routine PRs | `milestone-signoff` for pinned-SHA release gates and specialist reviewers |
| Spec critique vs. code critique | `spec-plan-critic` before writing code | `diff-review` after code changes exist |
| Code comments vs. rule bloat | `no-comments` for source comments & suppressions | `retro` (with `prose-ablation.md`) for agent-facing Markdown rules and docs |
| Human docs vs. code/rules | `humanizer` for human-facing Markdown guides, READMEs, and prose | `no-comments` (source comments) or `retro` / `prose-ablation.md` (agent rules & skills) |
| Commit vs. PR/Release | `commit` for local commits only | `ship` to push `feature/*`, open/merge PRs, or cut releases |
| Single fix vs. session vs. repo | `/learn` for 1 correction | `retro` for single-session telemetry; `/learn-brain-sweep` for batch cross-surface sweeps; `correct` to harden a target repo structurally |
| Single thread vs. multi-agent | `Orchestrator` for connected multi-file work | `/boost` (1 deep bug), `/run-workflow` (uniform fan-out), `/swarm` (parallel tracks) |

---

## Copy-Paste Example Prompts

```text
# Understand & scope
/in-your-own-words before we start redesigning the lock protocol.
/investigate-first why does retry backoff skip the first error here? Check git log before guessing.
/design-spec add offline cache pruning without deleting active workspace entries.
/spec-plan-critic review docs/specs/2026-12-28-cache/spec.md read-only.

# Build & fix
/boost this test flakes 1 in 20 runs under -race; reproduce first, challenge your hypothesis, and fix it.
/surgical-patch fix the empty-header panic with a failing regression test first.
/migration plan a reversible config v1 -> v2 upgrade preserving unknown legacy fields.

# Review & harden
/diff-review review git diff main...HEAD read-only.
/blast-radius what could this shared parser change break downstream? Prove the core safety fact by running code.
/no-comments audit only the files changed on this branch.
/humanizer docs/guide.md
/milestone-signoff verify HEAD against the spec and emit a reviewer handoff prompt.

# Land & pause
/commit
/ship
/handoff

# Improve
/learn
/retro audit this session's transcript for cache waste and rule bloat.
/learn-brain-sweep
/correct find the mistakes agents keep repeating in this repo and enforce each in code/lint/CI.
```

See also: [Cheatsheet](cheatsheet.md) · [Orchestration & Models](orchestration-and-models.md) · [Architecture & Safety](architecture-and-safety.md)
