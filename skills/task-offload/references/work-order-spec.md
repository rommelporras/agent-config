# Work Order Specification & Schema Reference

This reference document defines the formal JSON work order contract used to offload coding and implementation tasks from the primary strategic CLI to Antigravity CLI.

## JSON Schema Specification

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "AntigravityWorkOrder",
  "type": "object",
  "required": ["taskId", "domain", "tier", "instructions", "verificationMethod"],
  "properties": {
    "taskId": {
      "type": "string",
      "description": "Unique task identifier (e.g., WO-2026-001)"
    },
    "domain": {
      "type": "string",
      "enum": ["coding", "research", "documentation", "audit"],
      "description": "Functional domain for specialized routing"
    },
    "tier": {
      "type": "string",
      "enum": ["flash", "argon", "high_reasoning"],
      "description": "Cost/model tier required for execution"
    },
    "instructions": {
      "type": "string",
      "description": "Detailed actionable task instructions"
    },
    "verificationMethod": {
      "type": "string",
      "description": "Exact command or criteria to verify completion"
    }
  },
  "additionalProperties": false
}
```

## Example Work Order

```json
{
  "taskId": "CODING-OFFLOAD-001",
  "domain": "coding",
  "tier": "flash",
  "instructions": "Implement utility function slugify(value: str) in src/slug.py handling ASCII normalization and non-alphanumeric character stripping.",
  "verificationMethod": "python3 -c 'from src.slug import slugify; assert slugify(\"Hello World!\") == \"hello-world\"'"
}
```

## Staging & Isolation Protocol

1. **Working Branch / Directory**: Staging occurs within isolated feature branches or dedicated scratch paths.
2. **Atomic Commits**: Stage only files explicitly modified for the given work order.
3. **Verification Command**: Execute the `verificationMethod` in a clean subshell before producing the handoff.
