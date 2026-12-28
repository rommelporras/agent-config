---
name: surgical-patch
description: Fix bugs and small behavior changes at the narrowest responsible layer. Use when regression proof, preserved surrounding behavior, and task-relevant tests matter. Don't use for unknown root causes needing read-only diagnosis first (use investigate-first).
---

# Surgical patch

Write a failing regression test before fixing a bug or changing behavior. Exercise the affected entry point.

- **Proof of Red**: Run the new regression test on unpatched code (or assert a discriminating secondary invariant such as `MalformedLines == 0`) and observe it fail before applying the fix.
- **Real-producer fixtures**: Test cross-package consumers against the real producer instead of simplified mocks or stubs.
- Trace symptom to responsible mechanism.
- **Attack the premise**: After 2 failed fixes sharing one premise, stop patching, write the shared premise down, and test it directly before a 3rd attempt.
- Change narrowest layer that owns incorrect behavior.
- Preserve unrelated behavior and user changes.
- Avoid cleanup, renaming, and abstraction outside fix.
- Add only regression proof relevant to task.

## Post-Fix Regression Gate (Before Committing)
1. **Optional degradation**: Does error propagation break a best-effort/optional path (e.g., read-only mount + disposable cache)?
2. **Cache/dedup key completeness**: Do cache keys include all inputs affecting the cached result (identity, parser/format, freshness), and do dedup keys include every field needed to distinguish items that must be processed separately?
3. **Transform order**: Does redaction/validation run after normalization and before truncation?
4. **Shared-helper callers**: Did tightening a shared helper break a caller expecting pre-normalization state?

Run the focused regression test and the affected verification gates. For shared base modules, schemas, or core helpers, run the full package suite before and after the edit.
