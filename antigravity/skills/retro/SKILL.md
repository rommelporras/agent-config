---
name: retro
description: >-
  Propose-only session retrospective and harness audit. Triggers on "retro",
  "self-review", "debrief", "reflect", "session audit", "what went wrong",
  "postmortem", "audit my config", or "review this session" to analyze transcripts,
  permissions, planner routing, rule bloat, and skill gaps. Don't use for fixing
  recurring codebase mistakes inside a target repo (use correct).
---

# Session Retrospective (`retro`)

Analyze how this session (or a recent transcript) ran against your Antigravity CLI configuration and propose targeted, non-bloating improvements for user approval.

## 1. Sources to Inspect Read-Only
1. **Session usage & cache telemetry**: Run the offline usage analyzer against the current transcript first (`python3 ~/.gemini/config/skills/retro/scripts/analyze_usage.py --transcript <current-transcript>`, or `antigravity/skills/retro/scripts/analyze_usage.py` inside this repo; if `--brain-dir` sibling sessions are blocked by sandbox permissions, analyze `--transcript` standalone and note the boundary). When invoked from an external workspace where `~/.gemini/config` is hidden by the terminal sandbox, parse `<current-transcript>` directly with inline `python3` instead of bypassing the sandbox.
2. **Session transcript**: Current session `<appDataDir>/brain/<conversation-id>/.system_generated/logs/transcript.jsonl` (read matching step lines in `transcript_full.jsonl` only when `truncated_fields` is set). For past sessions, inspect recent `<appDataDir>/brain/*/.system_generated/logs/transcript.jsonl` if readable inside the sandbox (otherwise ask the user to attach or switch into the target session).
3. **Active harness configs**: Inspect repo configs (`antigravity/settings/settings.json`, `shared/AGENTS.md`, `antigravity/.agents/rules/*.md`, `antigravity/.agents/agents/*.md`, `{shared,antigravity}/skills/*/SKILL.md`, `antigravity/hooks/`) when inside the config repo, or installed global configs (`~/.gemini/antigravity-cli/settings.json`, `~/.gemini/config/{rules,agents,skills,hooks.json}`) when invoked in an external repository.

## 2. Audit Dimensions
- **Token, Cache & Thinking Efficiency**: Review Turn-0 baseline tax, per-model cache hit %, cache-miss spike causes (`model_switch`, `idle_ttl_gap`, `heavy_tool_output`, `context_shift`), overlapping duplicate `read_file` line ranges (separately from disjoint sibling slices), serial `read_file` calls, retry loops, and thinking-heavy steps.
- **Planner & Orchestration**: Should `Orchestrator (Neon)` have flipped to `Argon` (`/model`), used `/plan`, or delegated to `research`, `code-auditor`, or `run_workflow`?
- **Permission & Sandbox Friction**: Repeated `ask` prompts on safe commands, non-zero `status: "DONE"` sandbox/deny command failures (excluding `read_file` prose), or overly broad `allow` rules in `settings.json`.
- **Verification & Failures**: Errors (`status: "ERROR"` in transcript), retries, skipped test/lint gates, or bug fixes committed alongside their regression test in one pass without observing Red first.
- **Rule & Skill Gaps vs. Bloat**: Missing workflow triggers vs. rules to condense/delete so every rule file stays `<= 24,000` bytes, deployed always-on rules stay `< 3,300` est. tokens global / `< 4,000` est. tokens combined (including the `128`-byte `render_shared_rule()` header), and total active rules stay well within AGY's `20,000`-token `defaultRulesBudget`. Classify each audited rule claim three ways: *restates code/types/linters* (delete), *mechanically enforceable* (promote to a type, lint, test, `settings.json`, or `hooks.json` and remove duplicate prose), or *irreducible judgment call* (keep concise)—never delete operational, runtime, or security rules until verified enforcing code exists. For multi-file prose audits or surviving prose, use [prose-ablation.md](./references/prose-ablation.md).
- **Positive Patterns**: Note up to 1 effective workflow pattern worth preserving.

## 3. Guardrails (Strict)
1. **Propose-Only & No Live Drift**: Never edit rules, skills, agents, hooks, or `settings.json` without explicit user approval. Never edit installed `~/.gemini/config/` or `~/.gemini/antigravity-cli/settings.json` directly — apply approved changes only to tracked files in `agent-config` on a `feature/*` branch, deliver via PR, and sync via `./setup.sh` from the primary checkout after merge.
2. **Mandatory Named Target**: Every proposal must cite a concrete file and section (drop findings that lack a real target).
3. **Skip-If-Clean & Cap**: If nothing reusable surfaced, state `"Session clean — no config changes needed."` and stop. Otherwise keep at most **3–5** highest-signal proposals plus up to **1** effective pattern.
4. **Privacy Scrub**: Never quote raw secrets, tokens, account IDs, ARNs, hostnames, usernames, corporate domains, or private repo paths extracted from transcripts.

## 4. Output & Execution
1. Present a concise ranked summary (`Target` · `Observed` · `Root Cause` · `Proposed Change`).
2. Remind the user that single immediate corrections can also be captured interactively with `/learn`.
3. Only if the user approves specific items, apply minimal edits in the config repository on a `feature/*` branch, verify with `./antigravity/tests/run_tests.sh` and `python3 -m unittest discover -s tests -v`, commit via the `commit` skill, and deliver via a GitHub PR per `shared/AGENTS.md` (never direct-commit to `main` or auto-push).
