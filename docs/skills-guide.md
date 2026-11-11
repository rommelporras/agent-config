# Modular Skills Architecture & Progressive Disclosure Guide (`docs/skills-guide.md`)

This guide details the design, configuration, security governance, and authoring workflow for modular skills within the Standalone Antigravity CLI system.

---

## 1. Skills Platform Overview

In Antigravity CLI, skills are self-contained packages of domain instructions, automated scripts, workflows, and reference materials. While subagents define *who* executes work (persona, model tier, and tool access), skills define *how* specific domain operations are carried out.

Skills exist at two distinct customization tiers:
1. **Global Customizations (`~/.gemini/config/skills/`)**: Available across all projects and CLI sessions on the host machine.
2. **Workspace-Local Skills (`skills/`)**: Specialized project-level skills committed directly to the repository (e.g., `skills/task-offload/`, `skills/codebase-research/`).

```text
skills/
├── task-offload/
│   ├── SKILL.md                  # Main entry point (<= 15KB, progressive disclosure)
│   └── references/
│       ├── work-order-spec.md    # Domain manual loaded on demand
│       └── sre-offload-templates.md
├── codebase-research/
│   ├── SKILL.md
│   └── references/
│       └── ast-search-patterns.md
├── doc-synthesizer/
│   ├── SKILL.md
│   └── references/
│       └── doc-conventions.md
└── code-audit/
    ├── SKILL.md
    └── references/
        └── audit-checklist.md
```

---

## 2. Progressive Disclosure Design Pattern

A critical constraint in frontier AI agent operations is the **context window budget**. Loading voluminous manuals, comprehensive grammar specs, and extensive examples into the active prompt wastes tokens, dilutes steering directives, and increases latency.

To solve this, Antigravity CLI implements the **Progressive Disclosure Pattern**:

```text
┌────────────────────────────────────────────────────────┐
│                        SKILL.md                        │
│               (Primary Instruction Entry)              │
│       - Size constraint: strictly <= 15,000 bytes      │
│       - Contains workflow steps & decision logic       │
│       - Directs model WHEN and WHERE to read manuals   │
└───────────────────────────┬────────────────────────────┘
                            │
                            │ "When encountering X, consult..."
                            ▼
┌────────────────────────────────────────────────────────┐
│               references/<topic>.md                    │
│             (Progressively Disclosed)                  │
│       - Detailed syntax tables & regex patterns        │
│       - In-depth checklists & security rules           │
│       - Loaded into context ONLY when needed           │
└────────────────────────────────────────────────────────┘
```

### Key Principles of Progressive Disclosure
1. **Size Invariant**: Root `SKILL.md` files must never exceed `15,000 bytes` (enforced by project standards and verified in tests).
2. **Deterministic Pointers**: When detailed domain data is needed, `SKILL.md` explicitly references companion files located under `references/`.
3. **Lazy Retrieval**: The model reads reference files via `read_file` only when a task demands specialized guidance, preserving context for code and analysis.

---

## 3. Frontmatter & Intent Routing

Antigravity CLI uses semantic intent matching to discover and activate skills. Every `SKILL.md` must begin with triple-dashed YAML frontmatter (`---`) containing a strictly formatted `name` and `description`:

```yaml
---
name: codebase-research
description: Use this skill when researching codebase architectures, exploring symbol definitions, dependency mapping, and executing AST/grep searches.
---
```

### The Third-Person Trigger Convention
Skill descriptions **must** be written in third-person imperative or descriptive form ("Use this skill when...", "Use this skill for..."). 

#### Why Third-Person Phrasing Is Mandatory
- **Intent Discovery**: During prompt ingestion, the agent evaluates the user prompt against all skill descriptions. Third-person phrasing provides clean declarative predicates (e.g. "Use this skill when parsing and executing offloaded work orders") that match user intents with high confidence.
- **Ambiguity Reduction**: First-person descriptions ("I can help you analyze code") create conversational confusion when ingested by orchestrators and subagents.
- **Automated Routing**: Enables the CLI's intent router to accurately select the correct skill without human intervention.

---

## 4. Security & Path Traversal Prevention

Autonomous skill execution involves dynamic file discovery and reference following. To prevent security vulnerabilities:

### 1. Workspace Boundary Confinement
All relative links and file reads initiated from skills must resolve strictly within the project workspace root. Any attempt to traverse out of the workspace via `../../` escapes is detected and blocked:

```text
skills/code-audit/references/audit-checklist.md   <-- ALLOWED (Inside repository)
../../../../etc/passwd                           <-- BLOCKED (Path Traversal Trap)
```

The E2E test suite includes an explicit adversarial verification test (`test_t5_05_path_traversal_prevention_in_relative_links`) that scans all links in skills and fails if any link resolves outside the target project root.

### 2. OS-Level Terminal Sandboxing
When a skill invokes command-line tools or test runners, it runs within the OS-level sandbox (`--sandbox`) using Linux kernel namespaces and cgroups. Destructive operations (`rm -rf /`, `mkfs`, raw socket modifications) are forbidden.

---

## 5. Built-in Starter Skills Reference

The repository provides 4 core skills aligned with the primary offload domains:

### 5.1 `task-offload` (`skills/task-offload/`)
- **Intent**: Receives, parses, executes, and stages offloaded work orders delegated from Kiro CLI Pro+ or the coordinator.
- **Core Workflow**:
  1. Validates incoming work order against `WORK_ORDER_SCHEMA` (`taskId`, `domain`, `tier`, `instructions`, `verificationMethod`).
  2. Scopes implementation changes strictly to assigned target files.
  3. Executes test runner or verification script to confirm exit code `0`.
  4. Synthesizes a standardized 5-component handoff report.
- **Companion References**:
  - `references/work-order-spec.md` — Formal schema specification and validation rules.
  - `references/sre-offload-templates.md` — Reusable offload recipes for SRE/DevOps tasks.

### 5.2 `codebase-research` (`skills/codebase-research/`)
- **Intent**: Token-efficient repository exploration, structural code mapping, and architectural discovery.
- **Core Workflow**:
  1. Traverses directory trees with glob and grep to locate symbol definitions.
  2. Maps file relationships, class hierarchies, and interface contracts.
  3. Cites exact file paths and line numbers without altering source files.
- **Companion References**:
  - `references/ast-search-patterns.md` — AST grep recipes, regex query patterns, and language-specific queries.

### 5.3 `doc-synthesizer` (`skills/doc-synthesizer/`)
- **Intent**: Authoring high-clarity technical documentation, markdown user guides, docstrings, and API references.
- **Core Workflow**:
  1. Scans codebase contracts, function signatures, and interface definitions.
  2. Synthesizes structured markdown following standard documentation conventions.
  3. Ensures all relative links resolve and code fences are balanced.
- **Companion References**:
  - `references/doc-conventions.md` — Markdown formatting rules, heading hierarchies, and docstring standards.

### 5.4 `code-audit` (`skills/code-audit/`)
- **Intent**: Static code analysis, security scanning, linting verification, and running unit test suites.
- **Core Workflow**:
  1. Runs configured linters (`ruff`, `flake8`, `shellcheck`, `eslint`) and records error counts.
  2. Executes unit and integration test suites, parsing test counts and stack traces.
  3. Scans for hardcoded secrets, dangerous shell constructs, and path traversal vectors.
  4. Emits structured audit verdicts: `PASS`, `PASS_WITH_WARNINGS`, or `BLOCK`.
- **Companion References**:
  - `references/audit-checklist.md` — Complete static analysis and security verification checklists.

---

## 6. How to Author a Custom Modular Skill

Follow this step-by-step procedure to create a new modular skill:

### Step 1: Create the Skill Directory Structure
Create a directory under `skills/<skill-name>/` with a `references/` subdirectory:

```bash
mkdir -p skills/kubernetes-manifest-validator/references
```

### Step 2: Author `SKILL.md`
Write the root instruction file. Ensure YAML frontmatter uses third-person phrasing, and keep the file strictly under `15,000 bytes`:

```markdown
---
name: kubernetes-manifest-validator
description: Use this skill when validating Kubernetes YAML manifests, Helm templates, and Kustomize overlays against cluster schemas and best practices.
---

# Kubernetes Manifest Validator Skill

This skill provides step-by-step procedures for validating Kubernetes resource definitions, catching configuration drift, and enforcing security policies.

## Validation Procedure

1. Identify all manifest files in the target directory (`*.yaml`, `*.yml`).
2. Run schema linting using local tools (`kubeconform -strict`, `helm lint`).
3. For detailed security benchmarks (readOnlyRootFilesystem, non-root users), consult [Security Checklist](references/k8s-security-checklist.md).
4. Report detected policy violations and suggested remediations.
```

### Step 3: Author Companion References
Place detailed schemas, policy lists, or tables into `references/`:

```markdown
# Kubernetes Security Checklist (references/k8s-security-checklist.md)

- [ ] `securityContext.runAsNonRoot: true`
- [ ] `securityContext.readOnlyRootFilesystem: true`
- [ ] `securityContext.allowPrivilegeEscalation: false`
- [ ] Explicit CPU and memory resource limits defined
```

### Step 4: Validate File Size and Relative Links
Verify that all links resolve and that the file size is compliant:

```bash
# Verify byte size is <= 15,000 bytes
wc -c skills/kubernetes-manifest-validator/SKILL.md

# Run E2E boundary tests to ensure all relative links resolve
./tests/run_e2e_tests.sh --tier 2
```

---

## 7. Related Guides & Documentation

- [Subagents Guide](subagents-guide.md) — Subagent definitions, model selection, and tool scoping.
- [Architecture Guide](architecture-guide.md) — 3-tier customization hierarchy and execution modes.
- [Task Delegation Guide](task-delegation-guide.md) — Dual-agent task delegation and handoff protocols.
- [Hooks & Safety Guide](hooks-and-safety.md) — Pre/post tool execution validation and isolation.
- [Testing Guide](testing-guide.md) — Verification harness, schema checks, and test runner options.
