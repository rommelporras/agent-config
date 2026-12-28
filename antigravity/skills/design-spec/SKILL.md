---
name: design-spec
description: >-
  Brainstorming and specification workflow that produces a saved design spec before any
  code edits (for quick alignment interviews with no saved spec file, use /grill-me).
  Triggers on "brainstorm", "let's design", "spec out", "define requirements",
  "write a spec", "RFC", "architecture design", "poke holes", "what am I missing",
  or "help me think through".
---

# Design & Spec (`design-spec`)

Turn ideas into verified, approved specs before writing implementation code. For quick alignment interviews that do not need a saved spec file, use built-in `/grill-me`.

## 1. Hard Gate
Never write application code, edit existing source files (except writing the finalized spec file on convergence), or begin implementation until the user explicitly approves the design.

## 2. Context First (Read-Only)
1. Inspect relevant codebase files, recent git history, existing spec directories (`docs/specs/`, `docs/rfcs/`, `specs/`), and repo conventions (`README.md`, `pyproject.toml`, `docs/context/Conventions.md`, optional `.kiro/steering/*.md`) read-only before proposing designs.
2. If the user attached notes or drafts, extract constraints and skip generic scoping—go directly to assumption testing.

## 3. Two Modes
- **Exploratory** (`brainstorm`, `poke holes`, `what am I missing`, `help me think through`): share early partial sketches, absorb constraints mid-stream, and confirm before formalizing (`"Ready to formalize into a spec, or keep exploring?"`).
- **Directed** (`spec out`, `write a spec`, `define requirements`, `RFC`, `architecture design`): ask one targeted question at a time (`ask_question` for multiple-choice trade-offs) and advance requirements → design → approval.

## 4. 3-Assumption Stress Test & Convergence
Before presenting any proposal, internally stress-test 3 key assumptions:
- What breaks if this assumption is wrong?
- What is the simplest YAGNI version that satisfies the goal?
- What are we optimizing for—and what are we giving up?

Lead with **one** recommended design and the single deciding fact instead of an open menu. Offer alternatives only when a genuine trade-off depends strictly on user priorities. Decompose multi-subsystem requests into distinct failure modes and scope only what existing rules and tools do not already cover.

## 5. Convergence & Spec Verification
Use the shared [Spec and Plan Gate](references/spec-plan-gate.md) when recording decisions, consolidating reviews, or handing a spec into implementation planning.

When formalizing a spec:
1. Run a doc-enumeration ripple check (identify any `README`, index, or steering docs that must update alongside the change).
2. Write the spec using the repo's existing spec path convention if one exists (`docs/specs/`, `docs/rfcs/`, `specs/`), defaulting to `docs/specs/YYYY-MM-DD-<topic>/spec.md` (confirm the path with the user first if no spec directory exists yet), strictly inside the active workspace.
3. Include these sections concisely: `Goal & Non-Goals`, `Design & Interfaces`, `Edge Cases & Failure Modes`, `Verification Plan`, and `Doc-Sync / Ripple Impact`.
4. If the spec references existing code, config schemas, or shared base-layer files, invoke `code-auditor` (`pro`, read-only) in **Spec Review mode** to verify claims against real files and cross-section consistency; fold critical/important findings in place.
5. When handing off a draft spec to an independent reviewer—following the active harness mode surfaced by `SessionStart` (`AGY-only`: `code-auditor` Spec Review or fresh-session AGY `spec-plan-critic`; `AGY+Codex`: Codex `$spec-plan-critic`; `AGY+Claude`: Claude peer review with `spec-plan-critic`)—emit a **strictly read-only `spec-plan-critic` review prompt first** (requesting tiered findings and a Suggested Plan Patch) rather than combining critique and implementation in one prompt. Never blindly absorb external critique: verify every finding against real source code and UX/product goals, fold evidence-backed fixes into the spec, and state explicit `file:line` or trade-off pushback for any disagreement. Loop back with a read-only re-review prompt until both sides converge (**CLEAR / CONVERGED**) with zero blocking disagreements (escalating unresolved product forks to the user)—never ask to start implementation before that clearance.
6. Present the spec for explicit user approval. Once approved, hand off cleanly into Orchestrator's planning/execution loop (`/plan` or `exit_plan_mode`). After implementation is verified and the commit body/living docs capture the rationale, delete the completed spec folder instead of keeping archived specs or `resolved.md` in HEAD.
