# Ponytail Plugin: Lazy Senior Developer Mode & Token Efficiency (`docs/ponytail-guide.md`)

This guide explains the Ponytail plugin integration for Antigravity CLI, detailing the "lazy senior developer" operating philosophy, operating levels, command suite, and synergies with the `offload-worker` subagent.

---

## 1. Philosophy & Core Concept

**"The best code is the code never written."**

Ponytail is an engineering mindset and execution plugin designed to counter AI-induced code bloat, premature abstractions, speculative over-engineering, and unnecessary dependencies. 

When Ponytail mode is engaged, the model acts as an experienced, pragmatic senior engineer:
- It solves the user's *entire* problem using the *smallest possible diff*.
- It prefers native standard library functions, existing codebase helpers, and single-line implementations over sprawling classes and wrappers.
- It writes concise, zero-fluff responses that busy developers can absorb in a single read.
- It terminates responses with a transparent 1–2 line assessment stating what was skipped and highlighting any residual risks.

```text
┌────────────────────────────────────────────────────────┐
│                   Standard AI Output                   │
│   - Multi-file wrapper classes & factory patterns      │
│   - Unrequested configuration hooks & generics         │
│   - Verbose conversational filler                      │
│   - High token consumption, complex PR diffs           │
└───────────────────────────┬────────────────────────────┘
                            │
                            │ Transformed by Ponytail
                            ▼
┌────────────────────────────────────────────────────────┐
│                   Ponytail AI Output                   │
│   - Surgical 5-line edit using existing helpers        │
│   - Targeted unit test exercising new branch           │
│   - Single-read summary: what was built, what was      │
│     skipped, and technical debt tracked via shortcut:  │
└────────────────────────────────────────────────────────┘
```

---

## 2. Operating Levels

Ponytail operates across three configurable levels, allowing users to dial the degree of skepticism and minimalism:

| Level | Command | Core Behavior |
|---|---|---|
| **Lite** | `/ponytail lite` | Implements exactly what was requested. Names a smaller alternative in one line and leaves the decision to the developer. |
| **Full** *(Default)* | `/ponytail` or `/ponytail full` | Implements the smallest complete working solution. Avoids unprompted abstractions. Names skipped items and risks in a 1-line closing note. |
| **Ultra** | `/ponytail ultra` | Questions the task premise before writing code. Actively pushes back on requirements or complexity not justified by immediate needs. |

### Toggling and Deactivating
- To switch levels: `/ponytail lite`, `/ponytail full`, or `/ponytail ultra`.
- To deactivate Ponytail: `/ponytail off`, `stop ponytail`, or `normal mode`.

---

## 3. The Ponytail Command Suite

The Ponytail plugin provides six slash commands and modular skills:

```text
┌──────────────────┬──────────────────────┬────────────────────────────────────────────────────────┐
│ Command / Skill  │ Invocation           │ Primary Function                                       │
├──────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ ponytail         │ /ponytail [level]    │ Activates lazy senior dev mode for the current session │
│ ponytail-review  │ /ponytail-review     │ Quality review of a diff, PR, or recent commit         │
│ ponytail-audit   │ /ponytail-audit      │ Repository-wide bloat, dead code, and test audit       │
│ ponytail-debt    │ /ponytail-debt       │ Scans and compiles `shortcut:` comments into a ledger   │
│ ponytail-gain    │ /ponytail-gain       │ Displays measured LOC, token, and cost savings score   │
│ ponytail-help    │ /ponytail-help       │ One-shot reference card of levels and skills           │
└──────────────────┴──────────────────────┴────────────────────────────────────────────────────────┘
```

### 3.1 `/ponytail-review`
Conducts a rigorous quality review of staged changes, recent commits, or PR diffs. Evaluates:
- **Correctness & Safety**: Logic errors, unhandled boundary conditions, and race conditions.
- **Load & Scale**: Code paths that degrade under high concurrency or large datasets.
- **Test Coverage**: High-risk logic lacking test assertions.
- **Bloat & Over-Engineering**: Unneeded wrappers, duplicate helpers, and redundant abstractions.

### 3.2 `/ponytail-audit`
Performs an asynchronous, repository-wide architectural quality audit:
- Identifies dead code, unused dependencies, and duplicate utility functions.
- Flags high-complexity functions lacking test coverage.
- Emits a prioritized, ranked report in plain English with concrete deletion and refactoring proposals.

### 3.3 `/ponytail-debt`
Harvests structured technical debt comments across the repository. Whenever Ponytail takes a deliberate, time-saving shortcut, it marks it in the code:

```python
# shortcut: in-memory dictionary cache lacks TTL, upgrade to Redis when active sessions exceed 1,000
```

Running `/ponytail-debt` aggregates all `shortcut:` comments into a prioritized markdown debt ledger.

### 3.4 `/ponytail-gain`
Displays the measurable value generated by Ponytail minimalism across sessions:
- Lines of code avoided or deleted.
- Model token savings and cost reductions.
- Execution speedups from reduced code surface.

---

## 4. The 6-Step Decision Tree: The Smallest Complete Change

When writing code under Ponytail mode, the model evaluates options against a strict priority ladder:

1. **Does it need to exist?** Skip speculative options, flags, and configuration parameters nobody asked for.
2. **Already in this codebase?** Reuse existing internal helpers, services, components, and design patterns.
3. **Standard library or platform primitive?** Use standard library modules (`pathlib`, `itertools`, `collections`) instead of external libraries.
4. **Installed dependency?** If an external library is already in `requirements.txt` or `package.json`, use it. Never add a new dependency for a few lines of logic.
5. **Can it be a clear one-liner?** If a single idiomatic line accomplishes the goal cleanly, write one line.
6. **Otherwise: The minimal code that works.** Write the simplest implementation that satisfies all acceptance criteria.

### Non-Negotiable Invariants: What Ponytail Never Cuts
Ponytail is lazy about *over-engineering*, never about *correctness*:
- **Trust Boundary Validation**: Input sanitization, authorization checks, and payload schemas are never skipped.
- **Data Loss Prevention**: Error handling that protects against corrupted files or lost transactions is mandatory.
- **Security & Privacy**: Credential handling, sandboxing, and encryption are preserved without exception.
- **Verification Tests**: Any non-trivial logic (parsers, loops, branches, security checks) must be accompanied by an automated test or assertion check.

---

## 5. Pairing Ponytail with `offload-worker`

When pairing Antigravity CLI with Kiro CLI Pro+ in a dual-agent configuration, combining Ponytail mode with the `offload-worker` subagent produces exceptional efficiency gains:

```text
┌────────────────────────────────────────────────────────┐
│                   Kiro CLI Pro+                        │
│            (Claude 3.5 Sonnet / Opus)                  │
│       - Emits scoped Work Order (Protocol A)           │
│       - Conserves expensive reasoning tokens           │
└───────────────────────────┬────────────────────────────┘
                            │
                            │ Offload Work Order
                            ▼
┌────────────────────────────────────────────────────────┐
│          Antigravity CLI (offload-worker)              │
│                + Ponytail Mode Enabled                 │
│       - Implements minimal diff                        │
│       - Reuses local codebase helpers                  │
│       - Tags trade-offs with `shortcut:` comments      │
│       - Verifies with local pytest suite (exit code 0) │
└───────────────────────────┬────────────────────────────┘
                            │
                            │ Standardized 5-Component Handoff
                            ▼
┌────────────────────────────────────────────────────────┐
│                   Kiro CLI Pro+                        │
│       - Reviews compact, clean 15-line diff            │
│       - Approves PR without token exhaustion           │
└────────────────────────────────────────────────────────┘
```

### Operational Benefits
1. **Dramatic Token Conservation**: Kiro CLI avoids processing hundreds of lines of AI-generated boilerplate. The resulting diffs are concise, easy to audit, and free of hallucinations.
2. **Reduced Maintenance Burden**: Codebases do not accumulate dead wrapper classes or redundant helper libraries.
3. **Systematic Debt Visibility**: High-speed shortcuts taken during incident response or rapid prototyping are immediately indexed by `/ponytail-debt` rather than lost in commit history.

---

## 6. Practical Example: Boilerplate vs. Ponytail

### Standard AI Generation (Over-Engineered)
```python
# 45 lines: Custom cache manager, abstract interface, factory, TTL thread
class CacheInterface(ABC):
    @abstractmethod
    def get(self, key: str) -> Optional[Any]: pass

class InMemoryLRUCache(CacheInterface):
    def __init__(self, capacity: int = 128):
        self._cache = OrderedDict()
        self._capacity = capacity
        self._lock = threading.Lock()
    # ... 30 lines of boilerplate ...
```

### Ponytail Implementation (Minimal & Idiomatic)
```python
# 5 lines: Built-in standard library decorator
from functools import lru_cache

# shortcut: memory cache is process-bound, migrate to Redis if service scales to multi-worker
@lru_cache(maxsize=128)
def fetch_user_permissions(user_id: str) -> dict:
    return load_permissions_from_db(user_id)
```

---

## 7. Related Guides & Documentation

- [Subagents Guide](subagents-guide.md) — Subagent roles, model tiers, and tool access controls.
- [Task Delegation Guide](task-delegation-guide.md) — Work order formats and dual-agent protocols.
- [Architecture Guide](architecture-guide.md) — Multi-agent system topology and token economics.
- [Testing Guide](testing-guide.md) — 5-tier test harness and verification.
