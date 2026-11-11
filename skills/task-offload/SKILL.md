---
name: task-offload
description: Use this skill when the agent parses and executes offloaded work orders from the primary CLI to stage changes, verify execution, and produce structured handoff summaries.
---

# Task Offload Skill

This skill guides the agent in receiving, processing, executing, and reporting on offloaded coding, research, documentation, and audit work orders delegated by the primary strategic CLI (Kiro CLI Pro+). For full architectural context, consult the [Task Delegation Guide](../../docs/task-delegation-guide.md) and [Architecture Guide](../../docs/architecture-guide.md).

## Offload Lifecycle Workflow

```
[Primary CLI: Work Order] -> [Parse & Stage] -> [Execute & Implement] -> [Verify] -> [5-Component Handoff]
```

### Stage 1: Ingest & Parse Work Order
1. Parse incoming task specifications conforming to the [Work Order Specification](references/work-order-spec.md) and [SRE Offload Templates](references/sre-offload-templates.md).
2. Validate required fields: `taskId`, `domain`, `tier`, `instructions`, `verificationMethod`.
3. If executed via subagent, route execution to the `offload-worker` subagent.

### Stage 2: Workspace Staging
1. Inspect target workspace files using read tools (`read_file`, `search_files`).
2. Identify dependencies and existing test suites.
3. Establish a clean working state before introducing code changes.
4. Ensure zero files or configurations are written into the primary CLI configuration repository.

### Stage 3: Implementation & Execution
1. Implement the requested functions, classes, or configuration fixes with minimal footprint.
2. Follow domain-specific patterns in [SRE Offload Templates](references/sre-offload-templates.md).
3. Maintain documentation integrity and conform to surrounding coding standards.
4. Keep changes scoped strictly to the work order requirements.

### Stage 4: Automated Verification
1. Run the specified `verificationMethod` command.
2. Verify zero regressions in surrounding test suites.
3. Ensure code formatting and static type checks pass.

### Stage 5: Handoff Report Generation
Construct the final handoff report using the mandatory 5-component format:
- **Observation**: Summarize initial state, findings, and tools run.
- **Logic Chain**: Outline step-by-step reasoning and modifications made.
- **Caveats**: Note edge cases, constraints, or assumptions.
- **Conclusion**: Affirm task completion and status.
- **Verification Method**: Provide the exact command to re-run verification.

## Reference Materials
- [Work Order Specification](references/work-order-spec.md)
- [SRE Offload Templates](references/sre-offload-templates.md)
