# Prose Audit & Blinded Ablation Reference

> Adapted from `https://github.com/backnotprop/pstack` (`skills/no-prose/SKILL.md`, commit `9b5eeef585f29b34481320f858a28d4496cb623c`, MIT). Local adaptation keeps safety guardrails intact and aligns with `retro` propose-only workflow.

Load this reference only when running a multi-file audit of agent-facing rules, skills, or steering Markdown, or when justifying surviving prose via blinded ablation.

## 1. Inventory and Classify

List every unstructured agent-facing file in scope (`AGENTS.md`, `CLAUDE.md`, `.agents/rules/**`, `.agents/skills/**`, architecture/spec docs). Record each file's byte size and total bytes before and after edits.

Classify every individual claim (not just whole files) into one of three buckets:
1. **Restates code, types, or existing checks** — dead prose; propose deletion.
2. **Mechanically enforceable** — convertible into a type, typed API, lint whose error names the replacement, test, `settings.json` rule, or `hooks.json` hook.
3. **Irreducible judgment call** — cannot be checked mechanically; keep concise in an on-demand skill or path-scoped rule rather than always-on root files.

## 2. Enforce First and Delete Dead Prose

- Verify each new check fails on a real violation before removing the prose it replaces. Never leave duplicate prose beside the enforcing check.
- **Safety guardrail**: Never delete an operational, runtime, or security rule based on a speculative sketch or unedited code. Keep operational, risk, and policy guardrails until verified enforcing code exists and passes tests.
- Shrink always-on root files (`AGENTS.md`, `CLAUDE.md`, `antigravity-workflow.md`) to concise survivors checks cannot catch.

If zero prose survives Step 2, or the scope is one short file containing only concise operational/policy guardrails, stop here without running ablation.

## 3. Blinded Ablation Protocol (Surviving Prose)

1. Pick 1–2 representative real tasks from the repository, each with an objective rubric and automated probe/stress tests.
2. **Pre-register the prune rule** before running any condition (for example, drop the larger instruction set unless its median score beats the smaller set by at least 2 points with zero probe regressions).
3. Run 3 fresh isolated replicates per condition on clean commits differing only in the text under test:
   - **Condition A**: full current instructions and skills.
   - **Condition B**: domain-only instructions.
   - **Condition C**: minimal root instructions only (zero skills, zero extra docs).
4. Audit raw transcripts for actual file opens versus files merely sitting in the system prompt, and flag any cross-condition leak (reading git history, sibling branches, or other runs).
5. Grade blinded diffs and built artifacts only (strip branch names, commit SHAs, and agent notes). Score with automated probe tests plus an independent reviewer/judge, counterbalancing pairwise order.

## 4. Report and Prune

- Report the scorecard for Conditions A, B, and C (medians, spread, probe pass rates, and byte sizes before/after).
- List every doc/skill never opened, every transcript leak or blinding flaw, and where extra text helped or hurt.
- Delete every doc, rule, or skill that fails the pre-registered prune rule. Convert recurring failures across replicates into a test, type, or lint instead of adding new prose.
