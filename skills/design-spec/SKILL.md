---
name: design-spec
description: >-
  Brainstorming and specification workflow before any creative or architectural work.
  Enforces a read-only design gate before code edits and triggers on "brainstorm",
  "let's design", "spec out", "define requirements", "write a spec", "poke holes",
  or "what am I missing".
---

# Design & Spec (`design-spec`)

Turn ideas into verified, approved designs or specs before writing implementation code. For quick alignment interviews that do not need a saved spec file, use built-in `/grill-me`.

## 1. Hard Gate
Never write application code, edit existing source files (except writing the finalized spec file on convergence), or begin implementation until the user explicitly approves the design.

## 2. Context First (Read-Only)
1. Inspect relevant codebase files, recent git history, and repo conventions (`docs/context/Conventions.md`, `.kiro/steering/*.md`, `README.md`, `pyproject.toml`) read-only before proposing designs.
2. If the user attached notes or design drafts, extract constraints and skip generic scoping—go directly to assumption testing.

## 3. Two Modes
- **Exploratory** (`brainstorm`, `let's think about`, `poke holes`, `what am I missing`): share early partial sketches, absorb constraints mid-stream, and check before formalizing (`"Ready to formalize into a spec, or keep exploring?"`).
- **Directed** (`spec out`, `write a spec`, `define requirements`): ask one targeted question at a time (`ask_question` for multiple-choice trade-offs) and advance requirements → design → approval.

## 4. 3-Assumption Stress Test & Convergence
Before presenting any proposal, internally stress-test 3 key assumptions:
- What breaks if this assumption is wrong?
- What is the simplest YAGNI version that satisfies the goal?
- What are we optimizing for—and what are we giving up?

Lead with **one** recommended design and the single deciding fact instead of an open menu. Only offer alternatives when a genuine trade-off depends strictly on user priorities. Decompose multi-subsystem or outcome-shaped requests into distinct failure modes and scope only what existing rules and tools do not already cover.

## 5. Convergence & Spec Verification
When formalizing a spec:
1. Run a doc-enumeration ripple check (identify any `README`, index, or steering docs that must update alongside the change).
2. Write the spec to `docs/specs/YYYY-MM-DD-<topic>/spec.md` (strictly scoped inside the active workspace).
3. If the spec references existing code, config schemas, or shared base-layer files, invoke `code-auditor` (`pro`, read-only) to verify claims against real files and check cross-section consistency; fold critical/important findings in place.
4. Present the spec for explicit user approval. Once approved, hand off cleanly into Orchestrator's planning/execution loop (`/plan` or `exit_plan_mode`).
