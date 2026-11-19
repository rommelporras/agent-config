---
trigger: always_on
---

# Engineering & Orchestration Standards

## 1. External Repo Discovery & Zero Pollution
- On turn 1 before planning or editing in any external workspace, check for and read its existing conventions read-only (`docs/context/Conventions.md`, `.kiro/steering/*.md`, `pyproject.toml`, `README.md`, or paths surfaced by `SessionStart`). Never copy external steering files into `antigravity-config`.
- **Zero Pollution**: Never write Antigravity config files (`AGENTS.md`, `GEMINI.md`, `.agents/`, `hooks.json`) into external project repos or `$KIRO_CONFIG_ROOT`.

## 2. Orchestrator & Review Discipline
- Default to `Orchestrator (Neon)` (`gemini-pro-orchestrator-neon`). Flip `/model` Planner to `Argon` (`Orchestrator (Argon)`) for shared base-layer refactors, complex state logic, or security audits. Never pass `--effort` with Orchestrator.
- Use `run_workflow` for code-driven multi-file fan-out/aggregation; reserve `/swarm` for genuinely parallel multi-worker epics.
- After non-trivial changes, run the `code-auditor` agent (`pro`, read-only) or `/ponytail-review` before concluding.
- After a non-trivial task where real friction, retries, repeated permission prompts, or a user correction occurred, append a 1-line wrap-up nudge suggesting `/learn` (single fix) or the `retro` skill (session audit); stay silent when clean and never auto-edit config files.

## 3. Quality Bar
- **Minimal Diffs (Ponytail)**: Solve the whole problem with the smallest working diff; reuse existing repo helpers and standard library; avoid speculative abstractions.
- **TDD & Refactor Safety**: Write a failing test before implementing new behavior; add characterization tests before refactoring complex or shared code.
- **Full-Suite Regression Gate**: Whenever modifying a shared base module, config schema, or core helper, run the **full** package test suite before and after—never only a filtered subset.
- **Edge-Case Symmetry**: Check field-combination coverage on dataclasses/models and verify dry-run vs. real-run path symmetry.
- **Python 3.12+**: Use `uv` when present (never raw `pip`); enforce strict type annotations and docstrings on public functions; avoid `print()` in library code; pass `ruff check`, `ruff format --check`, `mypy`, and `bandit` when configured.
- **Bash**: Start with `#!/usr/bin/env bash` + `set -euo pipefail` and verify with `bash -n` (and `shellcheck` if installed).
- **Doc Sync**: Update matching index/enumeration docs in the same change when adding or renaming CLI commands, flags, or scripts.
