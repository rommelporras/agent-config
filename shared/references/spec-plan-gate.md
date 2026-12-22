# Spec and Plan Gate

Use this reference for authoring, consolidating, or reviewing a spec and its implementation plan before work starts.

## Decisions and evidence

- Pin the spec, plan, and code revision used for the review. Include uncommitted or untracked drafts when they are the review target.
- Record the selected decision separately from its verification status. For a probe, capture the command, working directory, relevant runtime or sandbox, exit status, and observed result. Mark checks that never reached the relevant boundary as blocked or pending.
- For permission claims, verify an expected allow and an expected deny at the enforcement boundary. A schema check, startup failure, or model refusal alone does not establish runtime enforcement.

## Requirements and slices

- Preserve existing requirements and acceptance criteria when merging or freezing a spec. Record explicitly what an approved decision supersedes. Verify that the replacement still enforces the intended invariant.
- Map each acceptance criterion to a concrete slice, check, and observable result. A requirement ID in a traceability table does not establish coverage.
- For a behavioral regression, make the test fail for the expected reason before editing. Inject the failure below the implementation being verified and assert the outcome at the CLI, artifact, or other observable boundary.
- Keep affected callers and verification commands executable between slices. Bracket every slice that changes a shared dependency with the full relevant suite before and after the change.

## Strict read-only review

- Check whether commands write caches, bytecode, logs, locks, temporary fixtures, build outputs, or authenticated session state. Run only checks whose effects fit the requested mode. Record blocked checks and the boundary that stopped them.
- Give checks that require writes or authenticated runtime state a separate verification step in an authorized environment. Identify the earliest slice or release gate each pending check blocks.
