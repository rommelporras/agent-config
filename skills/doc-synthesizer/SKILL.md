---
name: doc-synthesizer
description: Use this skill for synthesizing technical documentation, docstrings, API references, markdown user guides, and changelogs.
---

# Documentation Synthesizer Skill

This skill guides the synthesis of high-clarity technical documentation, in-code docstrings, markdown user guides, and API contract specifications. For delegation strategy, see the [Architecture Guide](../../docs/architecture-guide.md) and [Task Delegation Guide](../../docs/task-delegation-guide.md).

## Documentation Synthesis Workflows

When drafting or updating project documentation:

### 1. Code Docstring Synthesis
- Extract function signatures, class interfaces, type annotations, and return invariants.
- Synthesize comprehensive docstrings complying with Google or Sphinx standards. Consult [Doc Conventions](references/doc-conventions.md) for standard syntax and parameters (`param`, `returns`).
- Document explicit error modes, exceptions raised, and boundary edge cases.

### 2. API Reference & Contract Specifications
- Document REST, gRPC, CLI, or library interfaces with exact parameter tables.
- Include schema types, optional vs required flags, default values, and example payloads.
- Guarantee that all JSON and YAML configuration examples validate against schema.

### 3. User Guides & Walkthroughs
- Structure guides with clear pre-requisites, step-by-step setup instructions, and reproducible code samples.
- Validate that all markdown headers follow sequential hierarchy (`#`, `##`, `###`).
- Verify that fenced code blocks are balanced and language-tagged.

### 4. Changelogs & Release Notes
- Aggregate git commit logs and pull request descriptions.
- Group entries into conventional categories: Added, Changed, Deprecated, Removed, Fixed, Security.
- Reference issue IDs and provide clear upgrade guidance for breaking changes.
