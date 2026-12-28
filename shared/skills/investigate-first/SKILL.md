---
name: investigate-first
description: Diagnose ambiguous failures and trace design rationale from git/PR history before editing. Use for unknown causes, intermittent behavior, regressions, or 'why does X work this way' questions. Don't use for directly applying fixes (use surgical-patch).
---

# Investigate first

Gather evidence before changing product code.

- Separate observed symptom from inferred cause.
- **Record before code (`why`)**: For design rationale, thresholds, or regressions, check `git log` and PR/issue history first; cite author statements, label inferences explicitly, and state what the record does not answer.
- Trace inputs, state transitions, ownership boundaries, and failure output.
- Rank hypotheses by evidence and cheap falsification value.
- **Attack the premise**: When 2 failed fixes share one premise, write that premise down in one sentence and falsify it directly before attempting a 3rd fix.
- Do not edit until one credible mechanism explains evidence.
- Stop exploration when evidence is sufficient to name cause or exact blocker.

Report cause and proof. Make no fix unless task authorizes implementation.
