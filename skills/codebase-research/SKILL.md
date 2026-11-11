---
name: codebase-research
description: Use this skill when researching codebase architectures, exploring symbol definitions, dependency mapping, and executing AST/grep searches.
---

# Codebase Research Skill

This skill provides procedures for token-efficient repository exploration, structural code mapping, and architectural investigation. For broader delegation context, see the [Architecture Guide](../../docs/architecture-guide.md) and [Task Delegation Guide](../../docs/task-delegation-guide.md).

## Research Procedures & Structural Mapping

When investigating unfamiliar codebases or servicing research offload requests:

### 1. Scoped Symbol Search & AST Exploration
- Search for symbol definitions, types, interfaces, and function signatures using targeted patterns. Consult [Search Patterns](references/ast-search-patterns.md) for optimized expressions.
- Prioritize structural AST inspection or selective grep sweeps over raw full-file reads to conserve model context.
- Delegate intensive read-only exploration workloads to the `researcher` subagent.

### 2. Dependency & Call-Graph Mapping
- Map architectural boundaries by analyzing import hierarchies and package entry points.
- Trace caller-callee relationships across modules systematically without reading irrelevant implementations.
- Construct clear dependency tables or ASCII/mermaid flow diagrams summarizing components.

### 3. Context & Token Budget Efficiency
- **Budget Discipline**: Limit search results with explicit file filters, specific glob patterns, and result caps to prevent token exhaustion.
- **Specific Lookups**: Avoid dump-and-read loops; read only the specific line ranges containing relevant logic (`StartLine` / `EndLine`).
- **Context Filtering**: Filter out compiled artifacts, vendor directories (`node_modules/`, `vendor/`), and cache folders.

### 4. Findings Synthesis
Compile research findings into a structured summary:
1. Executive Summary & Component Topology
2. Discovered Schemas, Symbol Definitions & Call Chains
3. Key File Locations & Entry Points
4. Potential Caveats, Bottlenecks, or Dependencies
