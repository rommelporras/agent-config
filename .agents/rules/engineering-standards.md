---
trigger: always_on
---

# Engineering & Orchestration Standards

## 1. External Repo Discovery & Zero Pollution
- On turn 1 before planning or editing in any external workspace, check for and read existing repo conventions read-only (`README.md`, `pyproject.toml`, `docs/context/Conventions.md`, or optional `.kiro/steering/*.md` when surfaced by `SessionStart`). Never copy external steering files into your global config repository.
- **Zero Pollution**: Never write Antigravity config files (`AGENTS.md`, `GEMINI.md`, `.agents/`, `hooks.json`) into external project repos or optional `$KIRO_CONFIG_ROOT`.

## 2. Orchestrator & Review Discipline
- Default to `Orchestrator (Neon)` (`gemini-pro-orchestrator-neon`). Flip `/model` Planner to `Argon` (`Orchestrator (Argon)`) for shared base-layer refactors, complex state logic, or security audits. Never pass `--effort` with Orchestrator.
- Use `run_workflow` for code-driven multi-file fan-out/aggregation; reserve `/swarm` for genuinely parallel multi-worker epics.
- Before concluding changes touching `>= 3` files, shared helpers/schemas, hooks/permissions, or non-trivial behavioral logic, run `code-auditor` (`pro`, read-only)—or `/ponytail-review` when the optional Ponytail plugin is installed.
- **Context & Input Hygiene**: Run noisy tools with concise flags (e.g., `pytest -q --tb=short`, `git diff --stat` before full diffs), read targeted `StartLine`/`EndLine` slices on files `> 300` lines when only one section is needed, and delegate broad multi-file exploration to the `research` subagent so large raw outputs stay out of the main cached prefix.
- Append a 1-line `/learn` (single fix) or `retro` skill (session audit) nudge ONLY after a user correction or `>= 2` retries/permission blocks on the same issue; stay silent when clean and never auto-edit config files.

## 3. Quality Bar
- **Minimal Diffs (Ponytail)**: Solve the whole problem with the smallest working diff; reuse existing repo helpers and standard library; avoid speculative abstractions. Before modifying shared helpers or signatures, grep callers first, and end non-trivial replies with one concise line noting anything skipped/unchecked and key residual risk.
- **TDD & Refactor Safety**: Write a failing test before new behavior or bug fixes, and add characterization tests before complex/shared refactors (pure docs and formatting tweaks exempt).
- **Full-Suite Regression Gate**: Whenever modifying a shared base module, config schema, or core helper, run the **full** package test suite before and after—never only a filtered subset.
- **Edge-Case Symmetry**: When applicable (models/dataclasses, CLI dry-run vs. real-run paths), verify field-combination coverage and path symmetry.
- **Python 3.12+**: Use `uv` when present (never raw `pip`); enforce strict type annotations and docstrings on public functions; avoid `print()` in library code; pass `ruff check`, `ruff format --check`, `mypy`, and `bandit` when configured.
- **Bash**: Start with `#!/usr/bin/env bash` + `set -euo pipefail` and verify with `bash -n` (and `shellcheck -S warning` if installed); in `grep`, pass `-e` before patterns that may begin with `-` and never combine `-P` with `-E`.
- **Doc Sync**: Update matching index/enumeration docs in the same change when adding or renaming CLI commands, flags, or scripts.
