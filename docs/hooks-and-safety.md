# Lifecycle Hooks, Sandboxing & Safety Governance Guide (`docs/hooks-and-safety.md`)

This guide provides a comprehensive technical reference for the lifecycle hooks architecture, event contracts, protojson schemas, and safety mechanisms that protect the host operating system and guarantee repository isolation in Antigravity CLI.

---

## 1. Lifecycle Hooks Architecture

Antigravity CLI provides an event-driven interception framework governed by `hooks/hooks.json`. Lifecycle hooks intercept tool executions, session transitions, and model invocations in real time, enforcing security invariants, injecting contextual guidance, and preventing destructive operations.

```text
┌────────────────────────────────────────────────────────┐
│                    Session Inception                   │
│              (Hook Event: SessionStart)                │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│                 LLM Prompt Ingestion                   │
│              (Hook Event: PreInvocation)               │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│                   Tool Call Proposed                   │
│               (Hook Event: PreToolUse)                 │
│         [Decision: allow | ask | deny]                 │
└───────────────────────────┬────────────────────────────┘
                            │ (allow)
                            ▼
┌────────────────────────────────────────────────────────┐
│                   Tool Call Executed                   │
│               (Hook Event: PostToolUse)                │
│              [Audit trace & Error check]               │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│                LLM Turn Finalization                   │
│              (Hook Event: PostInvocation)              │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│                  Session Termination                   │
│                  (Hook Event: Stop)                    │
│             [Check background task state]              │
└────────────────────────────────────────────────────────┘
```

---

## 2. Configuration & Schema Contract (`hooks/hooks.json`)

The hooks configuration file resides in `hooks/hooks.json` (and is symlinked or mirrored to `.agents/hooks.json` in the active workspace). It uses strict JSON Schema validation (`HOOKS_CONFIG_SCHEMA`):

```json
{
  "session-validator": {
    "enabled": true,
    "SessionStart": [
      {
        "type": "command",
        "command": "$HOME/personal/antigravity-config/hooks/scripts/session_start.sh",
        "timeout": 15
      }
    ]
  },
  "safety-filter": {
    "enabled": true,
    "PreToolUse": [
      {
        "matcher": "run_command",
        "hooks": [
          {
            "type": "command",
            "command": "$HOME/personal/antigravity-config/hooks/scripts/pre_tool_safety.sh",
            "timeout": 30
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "run_command|write_file|edit_file",
        "hooks": [
          {
            "type": "command",
            "command": "$HOME/personal/antigravity-config/hooks/scripts/post_tool_audit.sh",
            "timeout": 30
          }
        ]
      }
    ]
  },
  "execution-guard": {
    "enabled": true,
    "PreInvocation": [
      {
        "type": "command",
        "command": "$HOME/personal/antigravity-config/hooks/scripts/pre_invocation_guard.sh",
        "timeout": 15
      }
    ]
  }
}
```

### Schema Rules & Naming Invariants
1. **Protojson camelCase**: All hook event names and payload properties must strictly adhere to protojson `camelCase` naming conventions (`SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`).
2. **Matcher Patterns**: Regex strings matching tool identifiers (e.g. `run_command`, `run_command|write_file|edit_file`).
3. **Execution Timeouts**: Explicit timeout limits in seconds preventing hanging hook processes.

---

## 3. The 6 Lifecycle Hook Events & Payload Contracts

Hooks communicate with the CLI runtime via standard input (stdin) and standard output (stdout) using JSON payloads.

### 3.1 `SessionStart`
- **When Triggered**: Once at the beginning of an agent session or workspace binding.
- **Input Payload (stdin)**:
  ```json
  {
    "workspacePaths": ["/path/to/workspace"],
    "cwd": "/path/to/workspace"
  }
  ```
- **Output Contract (stdout)**: Emits `injectSteps` to inject initial system instructions or environment context.
  ```json
  {
    "injectSteps": [
      {
        "systemMessage": {
          "systemMessage": "Environment validated: Antigravity CLI workhorse active."
        }
      }
    ]
  }
  ```

### 3.2 `PreToolUse`
- **When Triggered**: Before any tool call is dispatched to the engine.
- **Input Payload (stdin)**:
  ```json
  {
    "toolCall": {
      "name": "run_command",
      "args": {
        "CommandLine": "rm -rf /"
      }
    }
  }
  ```
- **Output Contract (stdout)**: Emits a policy decision:
  - `"allow"`: Permitted to execute immediately.
  - `"ask"`: Pauses execution and prompts the user for explicit confirmation.
  - `"deny"`: Hard block; halts execution and returns error reason to the agent.
  ```json
  {
    "decision": "deny",
    "reason": "Security Gate: Destructive or root command blocked."
  }
  ```

### 3.3 `PostToolUse`
- **When Triggered**: Immediately after a tool completes execution.
- **Input Payload (stdin)**:
  ```json
  {
    "toolCall": {
      "name": "run_command",
      "args": { "CommandLine": "npm test" }
    },
    "result": "Ran 12 tests, 0 failures",
    "error": null
  }
  ```
- **Output Contract (stdout)**: Returns an empty object `{}`. Can log audit messages to stderr or record execution metrics.

### 3.4 `PreInvocation`
- **When Triggered**: Prior to submitting the prompt context to the Gemini LLM for an inference turn.
- **Output Contract (stdout)**:
  ```json
  {
    "injectSteps": [
      {
        "systemMessage": {
          "systemMessage": "GUIDANCE: Maintain zero pollution in kiro-config."
        }
      }
    ],
    "terminationBehavior": ""
  }
  ```

### 3.5 `PostInvocation`
- **When Triggered**: After the Gemini model completes its response turn.
- **Output Contract (stdout)**: Can inspect token consumption or enforce termination behavior.

### 3.6 `Stop`
- **When Triggered**: When the agent signals completion or task exit.
- **Input Payload (stdin)**:
  ```json
  {
    "terminationReason": "NO_TOOL_CALL",
    "fullyIdle": true
  }
  ```
- **Output Contract (stdout)**:
  - If background processes are still running (`fullyIdle: false`), the hook returns `{ "decision": "continue", "reason": "Awaiting background tasks" }` to keep the session alive.
  - If cleanly finished, returns `{ "decision": "" }` to allow graceful termination.

---

## 4. Deep Dive: The 6 Safety Scripts (`hooks/scripts/`)

The repository includes 6 modular POSIX scripts under `hooks/scripts/`:

### 1. `session_start.sh`
- **Purpose**: Workspace validation and persona priming.
- **Behavior**: Extracts the active workspace path from the incoming payload and injects a `SessionStart` system message confirming dual-agent coordination mode.

### 2. `pre_tool_safety.sh`
- **Purpose**: Autonomous bash command safety gate.
- **Behavior**: Inspects `CommandLine` arguments before bash execution:
  - **Hard Deny**: Uses regex word boundaries to block destructive commands (`sudo`, `dd`, `mkfs`, `rm -rf /`, `:(){ :|:& };:`, `git push --force`).
  - **Interactive Confirmation (`ask`)**: Catches state-modifying actions (`git commit`, `git push`, `npm install`, `pip install`, `docker run`).
  - **Auto-Allow**: Passes non-destructive read, test, and build commands.

### 3. `post_tool_audit.sh`
- **Purpose**: Post-execution anomaly and failure audit.
- **Behavior**: Checks `toolCall.name` and `error`. If a tool invocation failed with non-zero status or an unhandled exception, logs `[AUDIT] Tool <name> failed with: <error>` to standard error for operational visibility.

### 4. `pre_invocation_guard.sh`
- **Purpose**: Continuous alignment and zero-pollution guardrail.
- **Behavior**: Automatically injects a reminder before every model turn:
  `"GUIDANCE: Maintain zero pollution in kiro-config. Ensure all tests and linting pass before emitting completion handoff."`

### 5. `post_invocation_check.sh`
- **Purpose**: Turn completion validation.
- **Behavior**: Returns valid empty `injectSteps` allowing the CLI engine to transition cleanly into the next state.

### 6. `stop_validator.sh`
- **Purpose**: Prevents premature shutdown while background workers or asynchronous tests are executing.
- **Behavior**: Evaluates `fullyIdle`. If background tasks remain active, instructs the engine to `continue` execution until all background tasks terminate cleanly.

---

## 5. Security & Isolation Invariants

The hooks system works in tandem with OS-level primitives to enforce strict security boundaries:

```text
┌────────────────────────────────────────────────────────┐
│                  Linux Host Filesystem                 │
│                                                        │
│   ┌────────────────────────────────────────────────┐   │
│   │           OS Terminal Sandbox (--sandbox)      │   │
│   │    - Linux kernel user/mount namespaces        │   │
│   │    - Cgroup process restrictions               │   │
│   │                                                │   │
│   │   ┌────────────────────────────────────────┐   │   │
│   │   │          hooks/scripts/ Interceptor     │   │   │
│   │   │    - PreToolUse Deny > Ask > Allow     │   │   │
│   │   │    - Zero-pollution boundary checks     │   │   │
│   │   │                                        │   │   │
│   │   │   ┌────────────────────────────────┐   │   │   │
│   │   │   │   Target Workspace Directory   │   │   │   │
│   │   │   │   (Confined Writes Only)       │   │   │   │
│   │   │   └────────────────────────────────┘   │   │   │
│   │   └────────────────────────────────────────┘   │   │
│   └────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────┘
```

1. **Precedence Rule**: The engine evaluates permissions using strict precedence: `Deny > Ask > Allow`. A deny from any hook unconditionally terminates the tool call.
2. **Zero-Pollution Invariant**: Operations must never modify the primary CLI configuration repository (`kiro-config`) or parent directories.
3. **No Root Escalation**: All `sudo` and root modifications are strictly blocked.

---

## 6. Authoring Custom Hooks

To add a custom hook interceptor:

1. Create an executable POSIX script (`chmod +x`) in `hooks/scripts/custom_hook.sh`.
2. Ensure the script defensively reads stdin (`PAYLOAD=$(cat 2>/dev/null || true)`).
3. Emit strictly valid JSON conforming to the appropriate protojson camelCase payload.
4. Register the hook script under the relevant event in `hooks/hooks.json`.
5. Verify configuration validity against schema:
   ```bash
   ./tests/run_e2e_tests.sh --tier 1
   ```

---

## 7. Related Guides & Documentation

- [Architecture Guide](architecture-guide.md) — 3-Tier customization hierarchy and system execution modes.
- [Subagents Guide](subagents-guide.md) — Subagent roles, command execution policies, and tool permissions.
- [Testing Guide](testing-guide.md) — Multi-tier test harness and adversarial hardening.
- [Root Steering Rules](../AGENTS.md) — Authoritative repository-level security policies.
