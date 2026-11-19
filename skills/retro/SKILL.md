---
name: retro
description: >-
  Propose-only session retrospective and harness audit. Triggers on "retro",
  "self-review", "debrief", "reflect", "session audit", "what went wrong",
  "postmortem", "audit my config", or "review this session" to analyze transcripts,
  permissions, planner routing, rule bloat, and skill gaps.
---

# Session Retrospective (`retro`)

Analyze how this session (or a recent transcript) ran against your Antigravity CLI configuration and propose targeted, non-bloating improvements for user approval.

## 1. Sources to Inspect Read-Only
1. **Session transcript**: Current session `<appDataDir>/brain/<conversation-id>/.system_generated/logs/transcript.jsonl` (read matching step lines in `transcript_full.jsonl` only when `truncated_fields` is set). For past sessions, inspect recent `<appDataDir>/brain/*/.system_generated/logs/transcript.jsonl` if readable inside the sandbox (otherwise ask the user to attach or switch into the target session).
2. **Active harness configs**: Inspect repo configs (`settings/settings.json`, `.agents/rules/*.md`, `.agents/agents/*.md`, `skills/*/SKILL.md`, `hooks/`) when inside the config repo, or installed global configs (`~/.gemini/antigravity-cli/settings.json`, `~/.gemini/config/{rules,agents,skills,hooks.json}`) when invoked in an external repository.

## 2. Audit Dimensions
- **Planner & Orchestration**: Should `Orchestrator (Neon)` have flipped to `Argon` (`/model`), used `/plan`, or delegated to `research`, `code-auditor`, or `run_workflow`?
- **Permission & Sandbox Friction**: Repeated `ask` prompts on safe commands or overly broad `allow` rules in `settings.json`.
- **Verification & Failures**: Errors (`status: "ERROR"` in transcript), retries, or skipped test/lint gates.
- **Rule & Skill Gaps vs. Bloat**: Missing workflow triggers vs. rules to condense/delete so every rule file stays `<= 24,000` bytes, the config repo's combined always-on rules stay `< 4,000` tokens, and total active rules stay well within AGY's `20,000`-token `defaultRulesBudget`.
- **Positive Patterns**: Note up to 1 effective workflow pattern worth preserving.

## 3. Guardrails (Strict)
1. **Propose-Only**: Never edit rules, skills, agents, hooks, or `settings.json` without explicit user approval.
2. **Mandatory Named Target**: Every proposal must cite a concrete file and section (drop findings that lack a real target).
3. **Skip-If-Clean & Cap**: If nothing reusable surfaced, state `"Session clean — no config changes needed."` and stop. Otherwise keep at most **3–5** highest-signal proposals plus up to **1** effective pattern.
4. **Privacy Scrub**: Never quote raw secrets, tokens, account IDs, ARNs, hostnames, usernames, corporate domains, or private repo paths extracted from transcripts.

## 4. Output & Execution
1. Present a concise ranked summary (`Target` · `Observed` · `Root Cause` · `Proposed Change`).
2. Remind the user that single immediate corrections can also be captured interactively with `/learn`.
3. Only if the user approves specific items, apply minimal edits to the config repository and verify there with `./setup.sh --validate` and `./tests/run_tests.sh`.
