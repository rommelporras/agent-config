# AST & Structural Search Patterns Reference

This document catalogs token-efficient structural search, AST inspection, and pattern-matching strategies for deep codebase research.

## Grep & Ripgrep Pattern Reference

### Symbol Definitions
- **Python Functions & Classes**: `^(async\s+)?def\s+([a-zA-Z0-9_]+)|^class\s+([a-zA-Z0-9_]+)`
- **TypeScript / JavaScript**: `^(export\s+)?(default\s+)?(function|class|interface|type)\s+([a-zA-Z0-9_]+)`
- **Go Structs & Interfaces**: `type\s+([A-Z][a-zA-Z0-9_]*)\s+(struct|interface)`

### Import & Dependency Mapping
- **Python Imports**: `^(from\s+[\w\.]+\s+import|import\s+[\w\.]+)`
- **ES Modules**: `^import\s+.*?\s+from\s+['"][^'"]+['"]`

## Token-Efficient Context Filtering

1. **Path-Scoped Sweeps**: Always apply file filters (`--glob '*.py'`, `--glob 'src/**'`) to limit search volume.
2. **Line Budgeting**: Use `-m <limit>` or output truncation to avoid flooding model context windows.
3. **Symbol Navigation**: Prefer looking up exact symbol definitions before reading entire files.
4. **Dependency Graph Generation**: Trace caller/callee trees selectively rather than performing broad full-repo dumps.
