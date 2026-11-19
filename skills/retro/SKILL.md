---
name: retro
description: >-
  Propose-only session retrospective and harness audit. Use when the user asks for
  "retro", "self-review", "debrief", "reflect", or "session audit" to review
  transcripts, permissions, planner routing, rule bloat, and skill gaps.
---

# Session Retrospective (`retro`)

Analyze how this session (or a recent transcript) ran against your Antigravity CLI configuration and propose targeted, non-bloating improvements for user approval.

## 1. Sources to Inspect Read-Only
1. **Session transcript**: `<appDataDir>/brain/<conversation-id>/.system_generated/logs/transcript.jsonl` (only read matching step lines in `transcript_full.jsonl` when `truncated_fields` is set).
2. **Active harness configs** (when inside or linked from the config repo): `settings/settings.json`, `.agents/rules/*.md`, `.agents/agents/*.md`, `skills/*/SKILL.md`, and `hooks/`.

## 2. Audit Dimensions
- **Planner & Orchestration**: Should `Orchestrator (Neon)` have flipped to `Argon` (`/model`), used `/plan`, or delegated to `research`, `code-auditor`, or `run_workflow`?
- **Permission & Sandbox Friction**: Repeated `ask` prompts on safe commands or overly broad `allow` rules in `settings.json`.
- **Verification & Failures**: Errors (`status: "ERROR"` in transcript), retries, or skipped test/lint gates.
- **Rule & Skill Gaps vs. Bloat**: Missing workflow triggers vs. rules to condense/delete so always-on rules stay under `4,000` tokens total (`<= 24,000` bytes/file).
- **Positive Patterns**: Note up to 1 effective workflow pattern worth preserving.

## 3. Guardrails (Strict)
1. **Propose-Only**: Never edit rules, skills, agents, hooks, or `settings.json` without explicit user approval.
2. **Mandatory Named Target**: Every proposal must cite a concrete file and section (drop findings that lack a real target).
3. **Skip-If-Clean & Cap**: If nothing reusable surfaced, state `"Session clean — no config changes needed."` and stop. Otherwise keep at most **3–5** highest-signal proposals plus up to **1** effective pattern.
4. **Privacy Scrub**: Never include secrets, account IDs, ARNs, hostnames, usernames, corporate domains, or private repo paths.

## 4. Output & Execution
1. Present a concise ranked summary (`Target` · `Observed` · `Root Cause` · `Proposed Change`).
2. Remind the user that single immediate corrections can also be captured interactively with `/learn`.
3. Only if the user approves specific items, apply the minimal edits and verify with `./setup.sh --validate` and `./tests/run_tests.sh`.
