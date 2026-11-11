# Antigravity CLI Architecture & Customization Guide

Authoritative technical architecture, runtime mechanics, configuration hierarchy, and integration reference for Antigravity CLI v1.5.4.

---

## 1. Executive Summary & Dual-Agent Topology

Modern AI-assisted engineering workflows demand a division of cognitive labor. High-tier reasoning models like Claude Sonnet 5.5 and Claude Opus excel at system architecture, security invariants, formal contract definitions, and complex incident triage. However, utilizing high-effort thinking models for repetitive, high-turn mechanical tasks—such as boilerplate scaffolding, unit test expansion, multi-file codebase indexing, and iterative linter-fix loops—rapidly depletes subscription token quotas and throttles developer velocity.

To solve this economic and operational challenge, this project establishes a **Dual-Agent Topology**:

- **Kiro CLI Pro+ (Lead Architect & Incident Commander)**: Operates at the apex of the engineering loop using Claude Sonnet 5.5 and Claude Opus with high-effort internal reasoning enabled. It governs system invariants, multi-stage planning, architectural decision records (ADRs), production SRE operations, and final code reviews.
- **Antigravity CLI (High-Throughput Autonomous Workhorse)**: Operates as an independent, standalone agent engine hosted under `~/personal/antigravity-config`. Powered by Gemini 4 Argon (deep code comprehension) and Gemini 3.8 Flash (rapid iterations and massive context sweeps), Antigravity CLI absorbs high-volume execution, sandboxed bash commands, test suite generation, and mechanical refactoring at negligible token cost.

```text
+---------------------------------------------------------------------------------+
|                          Kiro CLI Pro+ (Lead Architect)                         |
|  - Models: Claude Sonnet 5.5 / Opus                                             |
|  - Reasoning Effort: High / xHigh                                               |
|  - Domain: Architecture, Tier 3 Specs, SRE Incident Triage, Security Review     |
+---------------------------------------------------------------------------------+
                                   │           ▲
              Task Offload /       │           │  Validated Handoff Reports /
              Headless Invocation  ▼           │  Structured JSON Artifacts
+---------------------------------------------------------------------------------+
|                        Antigravity CLI (Workhorse Engine)                       |
|  - Location: ~/personal/antigravity-config                                      |
|  - Models: Gemini 3.8 Flash (rapid iterations) & Gemini 4 Argon (deep audits)   |
|  - Domain: Boilerplate, Test Scaffolding, Codebase Sweeps, Docs, CVE Audits    |
+---------------------------------------------------------------------------------+
```

### Zero-Pollution Repository Boundary
To maintain absolute portability and modularity, a strict **zero-pollution boundary** is enforced:
- Antigravity CLI configurations, steering rules, subagents, skills, lifecycle hooks, and settings reside exclusively within `~/personal/antigravity-config` (and system-linked into `~/.gemini/`).
- Zero Antigravity configuration files (`.agents/`, `AGENTS.md`, `GEMINI.md`, `hooks.json`, `mcp_config.json`) shall be written into the `kiro-config` repository.
- Communication between agents is strictly decoupled via standardized file handoffs, programmatic headless CLI invocations, or interactive terminal split-panes.

For practical delegation patterns and operational routing rules, see the companion [Task Delegation Guide](task-delegation-guide.md).

---

## 2. 3-Tier Configuration Hierarchy & Discovery Engine

Antigravity CLI v1.5.4 organizes configurations into a deterministic 3-tier hierarchy. This architecture allows developers to manage global user preferences, project-level customizations, and directory-scoped steering rules without configuration drift.

```text
+-----------------------------------------------------------------------------------+
| Tier 3: Workspace Project Level (<workspace>/.agents/ & Root Rules)               |
|  - Root steering rules: AGENTS.md, GEMINI.md                                      |
|  - Custom subagents: .agents/agents/*.md                                          |
|  - Scoped rules: .agents/rules/*.md                                               |
|  - Local skills: .agents/skills/<name>/SKILL.md                                   |
|  - Project hooks & MCP: .agents/hooks.json, .agents/mcp_config.json               |
+-----------------------------------------------------------------------------------+
                                         ▲
                                         │ Overrides
+-----------------------------------------------------------------------------------+
| Tier 2: Global Customizations Level (~/.gemini/config/)                           |
|  - Global discovery root: skills/, plugins/, rules/, agents/                      |
|  - Global MCP registry: mcp_config.json                                           |
|  - Explicit manifests: skills.json, plugins.json                                  |
+-----------------------------------------------------------------------------------+
                                         ▲
                                         │ Overrides
+-----------------------------------------------------------------------------------+
| Tier 1: Machine & CLI Runtime Level (~/.gemini/antigravity-cli/)                  |
|  - Host defaults & permissions: settings.json                                     |
|  - Statusline integration: statusLine command hook                                |
|  - Runtime storage: history.jsonl, conversation_summaries.db, log/                |
|  - Helper binaries: bin/agentapi, bin/webm_encoder                                |
+-----------------------------------------------------------------------------------+
```

### Detailed Tier Breakdown

1. **Tier 1 — Machine & Runtime Level (`~/.gemini/antigravity-cli/`)**:
   - `settings.json`: Governs machine-wide runtime policies, tool permission allow/deny/ask lists, custom statusline scripts, and trusted workspace directories.
   - Runtime databases: `history.jsonl` (raw input history for prompt cycling), `conversation_summaries.db` (SQLite store powering session resumption and `/fork` forks), and execution logs in `log/`.
   - Internal helper binaries: `bin/agentapi` (IPC bridge for local subprocess control) and `bin/webm_encoder` (video encoding for multi-modal sessions).

2. **Tier 2 — Global Customizations Level (`~/.gemini/config/`)**:
   - Machine-wide extension directory shared across all workspaces.
   - Discovered directories: `skills/` (modular operational capabilities), `plugins/` (packaged extensions), `rules/` (global steering rules), and `agents/` (custom subagent definitions).
   - Global manifests: `mcp_config.json` (system-wide Model Context Protocol server definitions), `skills.json` and `plugins.json` (explicit filesystem path manifests).

3. **Tier 3 — Workspace Project Level (`<workspace>/.agents/` & Root Rules)**:
   - Project-specific configuration directory located at the root of a code repository or project workspace.
   - The engine recognizes `.agents/`, as well as legacy aliases `.agent/`, `_agents/`, and `_agent/`.
   - Standalone root rules: `AGENTS.md` and `GEMINI.md` located at project root and subdirectory levels.
   - Scoped subcomponents: `.agents/agents/*.md`, `.agents/rules/*.md`, `.agents/skills/<name>/SKILL.md`, `.agents/plugins/<name>/plugin.json`.
   - Workspace interceptors: `.agents/hooks.json` and `.agents/mcp_config.json`.

### Authoritative Loading Precedence (1 to 5)

When Antigravity CLI initializes, it merges configurations according to a strict priority cascade. Higher-priority tiers take absolute precedence over lower tiers; conflicting components with identical identifiers are resolved in favor of the higher-priority tier:

| Priority | Layer | Location | Discovery Behavior | Overriding Scope |
| :--- | :--- | :--- | :--- | :--- |
| **1 (Highest)** | **Workspace Project** | `<workspace>/.agents/` & root `AGENTS.md`/`GEMINI.md` | Hierarchical directory walk from CWD upward to the repository root (`.git`). | Overrides matching global and built-in rules, skills, agents, and hooks. |
| **2** | **Workspace Declared** | `<workspace>/.agents/skills.json`, `plugins.json` | Explicitly registered component paths defined in workspace manifests. | Overrides global declarations and built-in defaults. Strictly confined to repo root. |
| **3** | **Global Discovery** | `~/.gemini/config/` (`skills/`, `rules/`, `agents/`, `mcp_config.json`) | Automatically discovered from user home across all workspaces on the host. | Overrides built-in defaults. |
| **4** | **Built-in Customizations** | `~/.gemini/antigravity-cli/builtin/` | Customizations packaged directly with the CLI binary (e.g. `agy-customizations`). | Base fallback capabilities. |
| **5 (Lowest)** | **Global Declared** | `~/.gemini/config/skills.json`, `plugins.json` | Explicit manifests registering external paths globally. | Fallback scan lists. |

### Repository Isolation & Security Boundary
To prevent malicious repositories from compromising the host system:
- In workspace configuration manifests (`skills.json`, `plugins.json`), the discovery engine strictly confines path resolution to the repository root.
- Any path attempting directory traversal (`../`) or referencing absolute paths outside the repository boundary is silently dropped by the engine.

---

## 3. CLI Invocation Patterns & Automation Modes

Antigravity CLI v1.5.4 provides a versatile runtime interface accommodating interactive pair programming, headless CI/CD automation, streaming inter-agent pipelines, and IDE integration.

### 3.1 Interactive TUI Mode
Invoked via `agy` or `agy -i "<prompt>"`. Features include:
- Full altscreen terminal user interface with ANSI color syntax highlighting and real-time streaming tokens.
- Interactive unified diff viewer: inspect and approve or reject model proposed file changes before application.
- Slash command picker: activate with `/` or `?` to trigger skills, agent switching (`/agent <name>`), model selection (`/model <name>`), plan mode (`/plan`), or session resets (`/clear`).
- Filename fuzzy-completion: trigger with `@` to autocomplete and embed workspace file contents directly into the prompt.
- Shell escape: prefix a prompt with `!` to execute a bash command directly on the host and pipe its output into the conversation context.
- Session persistence & branching:
  - `-c` or `--continue`: Resumes the most recent conversation in the current workspace.
  - `--conversation <id>`: Resumes a specific historical conversation by UUID.
  - `/fork`: Clones the current conversation state into a new independent thread.
  - `/rewind`: Reverts context to a previous conversation turn.

### 3.2 Headless / Print Mode (`-p` / `--print`)
For non-interactive execution, scripting, and pipeline integration, Antigravity CLI offers headless execution:

```bash
agy -p "<prompt>" [options]
```

- Flag `--print` or `-p` (or alias `--prompt`): Runs a single prompt to completion, writes the final output to stdout, and exits.
- Flag `--print-timeout <duration>`: Sets a maximum runtime (e.g. `--print-timeout 180s`). If the execution exceeds this limit, the CLI terminates background tasks, logs `[agy] print timeout after <duration>` to stderr, and exits immediately with exit code `3`. Setting `0` waits indefinitely.
- Flag `--disable-slash-commands`: Prevents accidental expansion of slash commands and skills during programmatic execution.

### 3.3 Structured Output Engine (`--output-format` & `--json-schema`)
Antigravity CLI can format its terminal output for machine consumption:
- `--output-format text`: Default human-readable text.
- `--output-format json`: Emits a single validated JSON envelope containing execution metadata, token counts, and the agent response.
- `--output-format stream-json`: Emits newline-delimited JSON (NDJSON) event streams for real-time turn monitoring.
- `--json-schema <schema-file-or-string>`: Strictly enforces that the model's final response adheres to a specified JSON Schema (RFC 7159). The engine validates output against the schema before emitting it to stdout; if schema constraints cannot be met, the invocation fails with a non-zero exit code.

### 3.4 Streaming NDJSON Pipeline Mode
By combining `--input-format stream-json` and `--output-format stream-json`, Antigravity CLI operates as a persistent UNIX pipeline filter:
- Reads newline-delimited JSON requests from stdin, executing an autonomous agent turn for each line.
- Writes corresponding newline-delimited JSON response events to stdout.
- Enables high-performance, process-persistent orchestration from Python, Go, or shell harnesses without repeated process startup latency.

### 3.5 Agent Client Protocol (ACP) Server
Invoked via:

```bash
agy acp
```

Starts an Agent Client Protocol JSON-RPC 2.0 daemon over standard input/output. This enables external IDEs (VS Code, JetBrains), remote control agents, and terminal multiplexers to drive Antigravity sessions through a standardized protocol.

### 3.6 Ephemeral Runtime Overrides
Runtime options can be overridden dynamically without modifying disk files:
- `--settings <json-or-file>`: Inlines session-only settings (e.g. `--settings '{"model": "gemini-3.8-flash-low"}'`).
- `--add-dir <path>`: Dynamically mounts secondary workspace directories into the active context (repeatable).
- `--agent <name>`: Boots directly into a specific custom subagent persona.

---

## 4. Execution Modes & Permission Security Engine

To balance autonomous throughput against host safety, Antigravity CLI implements four distinct execution automation modes coupled with a multi-layered permission security engine.

### 4.1 Execution Automation Modes Matrix

The `--mode` flag sets the baseline automation level for file operations and shell commands (omitting `--mode` selects default mode; passing `--mode default` will trigger an unrecognized flag warning):

| Mode Flag | File Modifications | Terminal Commands | Intended Use Case |
| :--- | :--- | :--- | :--- |
| *(omitted / default)* | Interactive review with unified diff approval | Prompts user before running | Interactive pair programming and manual exploratory coding |
| `--mode accept-edits` | Auto-approved inside workspace | Prompts user before running | High-velocity code scaffolding while keeping command execution gated |
| `--mode auto` | Auto-approved inside workspace | Auto-approved inside sandbox; reviews sandbox escapes with Flash | Autonomous task offloading from Kiro CLI with sandboxed safety |
| `--mode plan` | Prepends `/plan` enforcing plan generation | Pauses for user sign-off on plan | Complex multi-phase features and architectural refactoring |

> **Note on Default Mode**: Default execution mode is active when the `--mode` flag is omitted entirely. Running `--mode default` produces a CLI warning because `default` is not a flag argument.

### 4.2 Permission Evaluation Rules & Precedence

Permissions are configured under the `permissions` object in `~/.gemini/antigravity-cli/settings.json`. The rules engine evaluates tool requests using standard pattern matchers:
- `command(<pattern>)`: Matches shell command strings (supports wildcards `*`).
- `write_file(<pattern>)`: Matches filesystem write/edit paths.
- `read_url(<pattern>)`: Matches outbound HTTP requests.

The engine evaluates permissions using strict precedence:

$$\mathbf{Deny} > \mathbf{Ask} > \mathbf{Allow}$$

1. **Deny**: If a tool call matches any pattern in `deny`, execution is unconditionally blocked. No prompt is presented to the user, and the block cannot be bypassed.
2. **Ask**: If a tool call matches `ask` (and is not denied), the user is prompted for interactive confirmation.
3. **Allow**: If a tool call matches `allow` (and is not denied or asked), it proceeds automatically without confirmation.

Example `settings.json` permissions configuration:

```json
{
  "permissions": {
    "allow": [
      "command(git status)",
      "command(git diff *)",
      "command(pytest *)",
      "command(ruff check *)",
      "command(npm test)",
      "write_file(~/personal/antigravity-config/*)"
    ],
    "ask": [
      "command(git commit *)",
      "command(npm install *)",
      "command(pip install *)",
      "command(docker build *)"
    ],
    "deny": [
      "command(rm -rf /*)",
      "command(git push --force *)",
      "command(mkfs *)",
      "command(dd *)",
      "command(shutdown *)",
      "command(*terraform apply*)",
      "command(*kubectl apply*)"
    ]
  }
}
```

### 4.3 OS-Level Sandbox Isolation (`--sandbox`)
When invoked with `--sandbox`, Antigravity CLI isolates subprocess command execution using native operating system mechanisms (Linux kernel namespaces, cgroups, and macOS Seatbelt):
- Restricts filesystem writes strictly to authorized workspace paths (`CWD` and directories specified via `--add-dir`).
- Blocks unauthorized raw socket creation and prevents tampering with root host directories (`/etc`, `/boot`, `/usr`).
- Subprocess operations attempting out-of-bounds mutation fail with permission errors inside the sandbox.

### 4.4 Dangerous Skip Permissions Flag (`--dangerously-skip-permissions`)
When running automated pipelines in headless mode (`-p`), interactive prompts can hang unattended workflows. The `--dangerously-skip-permissions` flag auto-approves tool requests that would otherwise fall into the `ask` category.

**Crucial Security Invariant**: The `--dangerously-skip-permissions` flag **cannot** bypass explicit `deny` rules, cannot bypass the hardcoded system denylist, and cannot override enterprise review policies enforced by corporate tenancy controls.

---

## 5. Model Catalog & Reasoning Effort Configuration

Antigravity CLI provides access to premier frontier models optimized for distinct cost, speed, and analytical reasoning profiles.

### 5.1 Official Model Roster

| Model Identifier | Display Name | Cost / Token Profile | Strengths & Role in Dual-Agent Topology |
| :--- | :--- | :--- | :--- |
| `gemini-3.8-flash-low` | Gemini 3.8 Flash (Low) | Minimal | Ultra-fast AST/grep codebase indexing, symbol mapping, file renaming |
| `gemini-3.8-flash-medium` | Gemini 3.8 Flash (Medium) | Very Low | Workhorse tier: Boilerplate generation, DTO scaffolding, unit tests |
| `gemini-3.8-flash-high` | Gemini 3.8 Flash (High) | Low | Comprehensive documentation generation, Markdown guides, API references |
| `gemini-4-argon-low` | Gemini 4 Argon (Low) | Moderate | Rapid static analysis, test coverage gap identification |
| `gemini-4-argon-medium` | Gemini 4 Argon (Medium) | Moderate | Default model: Deep code audits, complex bug diagnosis, multi-file refactoring |
| `gemini-4-argon-high` | Gemini 4 Argon (High) | Moderate-High | Complex security audits, cross-model review, algorithm verification |
| `claude-sonnet-5-5-low` | Claude Sonnet 5.5 (Low) | High | Fallback in Antigravity when Claude syntax parity is explicitly needed |
| `claude-sonnet-5-5-medium` | Claude Sonnet 5.5 (Medium) | High | Balanced Claude reasoning within Antigravity |
| `claude-sonnet-5-5-high` | Claude Sonnet 5.5 (High) | Very High | Deep reasoning (normally reserved for Kiro CLI to conserve quota) |
| `claude-opus-5-5-high` | Claude Opus 5.5 (High) | Maximum | Deepest architectural reasoning (typically reserved for Kiro CLI) |
| `gpt-oss-120b-medium` | GPT-OSS 120B (Medium) | Low | Local / open-weights execution alternative |

### 5.2 Reasoning Effort Configuration (`--effort`)
Frontier models support internal deliberation loops before emitting responses. In Antigravity CLI, reasoning depth is controlled via the `--effort` flag:

```bash
agy --effort <low|medium|high|xhigh|max>
```

- `low`: Minimal reasoning deliberation. Ideal for rapid syntax generation, mechanical formatting, and high-throughput AST sweeps.
- `medium`: Balanced reasoning (default). Appropriate for unit test generation, boilerplate CRUD handlers, and standard refactoring.
- `high`: Deep reasoning deliberation. Recommended for multi-file bug diagnosis, security reviews, and static analysis sweeps.
- `xhigh` / `max`: Exhaustive internal reasoning chains. Reserved for formal verification, concurrency bug reproduction, and architectural auditing.

---

## 6. Lifecycle Hooks Engine (`hooks.json`)

Antigravity CLI includes a robust lifecycle hooks subsystem allowing external scripts to intercept, audit, gate, or augment agent operations at six distinct runtime events.

### 6.1 Hook Topology & Configuration
Hooks are defined in `.agents/hooks.json` (or within a plugin package root). Top-level keys are user-defined hook names mapping to event configurations:

```json
{
  "security-guard": {
    "enabled": true,
    "PreToolUse": [
      {
        "matcher": "run_command",
        "hooks": [
          {
            "type": "command",
            "command": "./scripts/guard-command.sh",
            "timeout": 30
          }
        ]
      }
    ]
  }
}
```

- Transport: Only `type: "command"` is supported. Commands are executed via the host shell (`sh -c` on Linux).
- Timeout: Specified in seconds (default `30`). If a command exceeds timeout, it is killed and the step fails.
- Working Directory: The hook command executes with `CWD` set to the directory containing `hooks.json`. The active workspace path of the agent is passed via the `cwd` field in the stdin JSON payload.

### 6.2 The 6 Lifecycle Events

1. **`SessionStart`**: Runs once per conversation thread upon initialization. Flat handler array (no matcher). Used to inject workspace metadata, validate environment prerequisites, or log session telemetry.
2. **`PreToolUse`**: Synchronous gate invoked immediately before executing any tool step. Requires a `matcher` regex targeting the tool name (e.g. `"run_command"`, `"write_file|edit_file"`, or `"*"`). Can allow, deny, ask, or overwrite tool arguments.
3. **`PostToolUse`**: Synchronous hook invoked immediately after a tool returns. Requires a `matcher` regex. Used for automated linting, test result logging, and telemetry ingestion.
4. **`PreInvocation`**: Invoked immediately before sending context to the model for an inference turn. Flat handler array. Can inject system or user messages into the context or terminate the turn.
5. **`PostInvocation`**: Invoked after the model finishes an inference turn. Can inject additional guidance steps, terminate the turn, or force continuation (`force_continue`).
6. **`Stop`**: Invoked when the agent loop is about to terminate. Can inspect the `terminationReason` (`NO_TOOL_CALL`, `MAX_INVOCATIONS`, `ERROR`) and force continuation (`"decision": "continue"`).

### 6.3 Protojson camelCase Protocol Contract
Communication between Antigravity CLI and hook handlers occurs via standard streams using strict **protojson camelCase** serialization:
- **Input (`stdin`)**: Serialized JSON payload containing session metadata and event details.
- **Output (`stdout`)**: Serialized JSON payload containing gating decisions or injected steps.
- **Formatting Requirement**: All field names must strictly use **camelCase**. Using snake_case keys causes JSON deserialization failure in the Go runtime.

#### Common Stdin Metadata Envelope
Every hook receives standard session metadata:

```json
{
  "conversationId": "c4b2-9a8f-431e-bf2d-001289ab76ce",
  "workspacePaths": ["$HOME/personal/antigravity-config"],
  "transcriptPath": "$HOME/personal/antigravity-config/.gemini/antigravity-cli/transcript.jsonl",
  "artifactDirectoryPath": "$HOME/personal/antigravity-config/.gemini/antigravity-cli/artifacts",
  "modelName": "gemini-4-argon-medium",
  "lastUserInput": "Offload task: generate unit tests for auth service",
  "hookEventName": "PreToolUse",
  "cwd": "$HOME/personal/antigravity-config"
}
```

#### `PreToolUse` Contract
- Stdin adds: `toolCall` (`id`, `name`, `args`) and `stepIdx`.
- Stdout schema:
  - `decision`: `"allow"`, `"deny"`, `"ask"`, or `"force_ask"`.
  - `reason`: Explanatory message returned to the agent if denied.
  - `overwrite`: Optional object performing shallow top-level merge on tool arguments.

Example `PreToolUse` denial:

Stdin to hook handler:
```json
{
  "toolCall": {
    "id": "call_98234",
    "name": "run_command",
    "args": {
      "CommandLine": "git push --force origin main"
    }
  },
  "stepIdx": 3,
  "conversationId": "c4b2-...",
  "cwd": "$HOME/personal/antigravity-config"
}
```

Stdout from hook handler:
```json
{
  "decision": "deny",
  "reason": "Force push operations to origin/main are strictly prohibited by security policy."
}
```

#### `PreInvocation` & `PostInvocation` Contract
- Stdout schema:
  - `injectSteps`: Array of steps to inject into model context (`systemMessage` or `userMessage`).
  - `terminationBehavior`: Set to `"terminate"` to halt turn execution, `"force_continue"` (in `PostInvocation`) to force another model turn, or `""` to proceed normally.

Example `PreInvocation` system message injection:

```json
{
  "injectSteps": [
    {
      "systemMessage": {
        "systemMessage": "REMINDER: All code modifications must adhere to PEP-8 and include complete pytest unit tests."
      }
    }
  ],
  "terminationBehavior": ""
}
```

#### `Stop` Contract
- Stdin adds: `terminationReason` (`"NO_TOOL_CALL"`, `"MAX_INVOCATIONS"`, `"ERROR"`) and `fullyIdle` (boolean).
- Stdout schema:
  - `decision`: Set to `"continue"` to force the agent back into the execution loop, or leave empty to permit stopping.
  - `reason`: Explanation for why continuation was enforced.

---

## 7. Model Context Protocol (MCP) Integration

Antigravity CLI provides comprehensive support for the Model Context Protocol (MCP), enabling external tool servers to expand agent capabilities dynamically.

### 7.1 Configuration & Discovery Hierarchy
MCP servers can be registered across multiple scopes:
- **Global Scope**: Defined in `~/.gemini/config/mcp_config.json`. Available across all workspaces.
- **Workspace Scope**: Defined in `.agents/mcp_config.json`. Confined to the active repository.
- **Dynamic CLI Management**: Using the `agy mcp` subcommand suite:
  ```bash
  agy mcp list
  agy mcp add <server-name> <command> [args...]
  agy mcp enable <server-name>
  agy mcp disable <server-name>
  agy mcp remove <server-name>
  ```

### 7.2 Supported Transports

1. **Stdio Transport (Local Executables)**:
   Spawns a local executable communicating via JSON-RPC 2.0 over standard input and output:

   ```json
   {
     "mcpServers": {
       "filesystem": {
         "command": "npx",
         "args": ["-y", "@modelcontextprotocol/server-filesystem", "$HOME/personal"],
         "env": {
           "NODE_ENV": "production"
         }
       }
     }
   }
   ```

2. **Streamable HTTP Transport (Remote Services)**:
   Connects to a remote HTTP endpoint implementing the Streamable HTTP transport:

   ```json
   {
     "mcpServers": {
       "remote-service": {
         "url": "https://mcp.example.com/sse",
         "headers": {
           "Authorization": "Bearer env:INTERNAL_MCP_TOKEN"
         }
       }
     }
   }
   ```

### 7.3 Incompatibility Warning: Legacy HTTP+SSE
**Crucial Architectural Restriction**: Antigravity CLI v1.5.4 does **not** support the legacy HTTP+SSE (Server-Sent Events) transport specification (MCP draft 2024-11-05). Configured endpoints must implement Streamable HTTP (typically served at `/mcp`).

If an external tool provider only exposes a legacy SSE endpoint (`/sse`), it must be bridged using a local stdio adapter like `mcp-remote`:

```json
{
  "mcpServers": {
    "legacy-bridge": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://legacy-server.company.com/sse"]
    }
  }
}
```

---

## 8. Statusline Integration Contract & Telemetry

Antigravity CLI supports real-time terminal telemetry through a custom statusline command configured in `~/.gemini/antigravity-cli/settings.json`.

### 8.1 Configuration
```json
{
  "statusLine": {
    "type": "command",
    "command": "$HOME/personal/antigravity-config/statusline/statusline.sh",
    "enabled": true
  }
}
```

### 8.2 Stdin Telemetry Contract
When enabled, the CLI executes the statusline script asynchronously after each turn, passing a structured JSON telemetry payload via `stdin`:

```json
{
  "cwd": "$HOME/personal/antigravity-config",
  "session_id": "9a7f-412e-84cb-3390beef1240",
  "agent_state": "executing",
  "context_window": {
    "used_percentage": 24.5,
    "current_tokens": 49000,
    "max_tokens": 200000
  },
  "vcs": {
    "branch": "main",
    "clean": false
  },
  "model": "Gemini 4 Argon (Medium)",
  "subagents": ["code-auditor"]
}
```

### 8.3 Stdout Contract & Async Resilience
- The script prints a single line of formatted text (optionally styled with standard ANSI escape codes) to `stdout`.
- The CLI captures this text and renders it persistently at the base of the terminal window.
- **Asynchronous Resilience**: The statusline process runs in the background with a strict execution timeout. If the script fails, outputs invalid text, or hangs, the CLI falls back gracefully to default telemetry display without interrupting the agent's work.

---

## 9. Context Budgeting Rules & Progressive Disclosure

To prevent system prompt bloat and guarantee deterministic model performance, Antigravity CLI enforces rigid context budgets and a progressive disclosure architecture.

### 9.1 Hard Per-File Rule Limit (24,000 Bytes)
- Every steering rule file—including root rules `AGENTS.md` and `GEMINI.md`, as well as scoped rules `.agents/rules/*.md`—is subject to a hard size cap of exactly **24,000 bytes** (24 KB).
- **Include Evaluation**: File includes using the `@[label](path)` syntax are recursively resolved and expanded before size evaluation.
- **Deterministic Truncation**: If a rule file exceeds 24,000 bytes after inclusion expansion, the engine truncates the content deterministically on the line boundary immediately preceding the 24,000-byte cap.

### 9.2 Shared Aggregate Rules Budget (20,000 Tokens)
- Antigravity CLI allocates a dedicated token budget of exactly **20,000 tokens** (`defaultRulesBudget`) for active steering rules.
- This budget covers all always-on directory rules (`AGENTS.md`, `GEMINI.md`) and modular rules with `trigger: always_on`.
- **Automatic Demotion Mechanism**: If the cumulative token count of active rules exceeds 20,000 tokens, the engine demotes over-budget rules from inlined system prompt text to filesystem pointers (e.g. `Refer to rule at path: <path>`). The agent must then spend explicit tool turns reading the rule file from disk on demand.
- **Built-in Exemption**: Rules packaged with built-in plugins are exempt from the budget and remain permanently inlined.

### 9.3 Skills Progressive Disclosure Architecture
Skills (`skills/<name>/SKILL.md`) follow progressive disclosure principles to maximize token efficiency:
1. **Startup Index**: At initialization, the engine reads only the YAML frontmatter (`name` and `description`) of all available skills. This metadata is inlined into the system index, consuming less than 100 tokens per skill.
2. **On-Demand Activation**: The full Markdown instructions in `SKILL.md` are loaded into context only when triggered semantically by user intent or explicitly invoked via a `/slash` command.
3. **Reference Subdirectories**: Verbose API documentation, reference schemas, and long-form guides must be placed in `references/` subdirectories and linked via relative Markdown links. The agent reads these reference files on demand using `read_file`, preventing prompt pollution.

---

## 10. Standalone Scaffolding & System Integration Blueprint

The configuration repository at `~/personal/antigravity-config` is designed to function as an independent, standalone Git repository while integrating seamlessly into the local user environment.

### 10.1 Repository Layout Blueprint

```text
antigravity-config/
├── .agents/
│   ├── agents/
│   │   ├── offload-worker.md        # Workhorse subagent for boilerplate & tests
│   │   ├── researcher.md            # Subagent for AST indexing & web sweeps
│   │   └── code-auditor.md          # Subagent for linting & CVE audits
│   ├── rules/
│   │   ├── delegation-rules.md      # Rules governing handoffs and boundaries
│   │   └── security-sandbox.md      # Command restrictions & sandbox gates
│   ├── hooks.json                   # Project lifecycle hook interceptors
│   └── mcp_config.json              # Project MCP server definitions
├── AGENTS.md                        # Root steering rules for standalone repo
├── GEMINI.md                        # Root Gemini personality directives
├── README.md                        # Quickstart, architecture, and maintenance guide
├── .gitignore                       # Repository ignore rules
├── setup.sh                         # Idempotent POSIX installer & symlink script
├── docs/
│   ├── architecture-guide.md        # This technical architecture manual
│   └── task-delegation-guide.md     # Operational task delegation guide
├── settings/
│   └── settings.json                # Starter machine settings template
├── mcp/
│   └── mcp_config.json              # Starter MCP configuration template
├── hooks/
│   └── hooks.json                   # Starter lifecycle hooks template
└── skills/
    ├── task-offload/                # Skill for processing work orders
    │   ├── SKILL.md
    │   └── references/
    ├── codebase-research/           # Skill for AST & symbol codebase indexing
    │   ├── SKILL.md
    │   └── references/
    ├── doc-synthesizer/             # Skill for API and reference doc generation
    │   ├── SKILL.md
    │   └── references/
    └── code-audit/                  # Skill for static analysis & test execution
        ├── SKILL.md
        └── references/
```

### 10.2 Dual Operational Modes
1. **Standalone Git Project Mode**:
   Running `cd ~/personal/antigravity-config && agy` treats the directory as an independent software repository. Developers can develop skills, tune subagent personas, and verify rule budgets within a self-governed environment.
2. **Host System Integration (`setup.sh`)**:
   Executing `./setup.sh` materializes local path overrides into gitignored `.local/` and links configuration files idempotently into the host Antigravity environment:
   - Symlinks `.local/settings.json` to `~/.gemini/antigravity-cli/settings.json`.
   - Symlinks `.local/mcp_config.json`, `skills/`, `.agents/rules/`, and `.agents/agents/` into `~/.gemini/config/`.
   - Ensures skills and rules are available system-wide across any code repository on the host while keeping workspace `hooks.json` scoped strictly to `.agents/hooks.json`.

---

## 11. Verification, Linting & Quality Assurance

To ensure configurations conform strictly to Antigravity CLI v1.5.4+ standards, execute the following verification steps:

### 11.1 CLI Environment & Model Catalog Verification
```bash
# Verify CLI binary version
agy --version
# Expected: 1.5.4 or 1.5.5+

# Verify model endpoints
agy models | grep -E "(gemini-4-argon|gemini-3.8-flash)"
```

### 11.2 JSON Schema & Configuration Linting
```bash
# Validate settings and configuration JSON files
jq empty settings/settings.json
jq empty hooks/hooks.json
jq empty mcp/mcp_config.json
```

### 11.3 Rule File Size & Context Budget Audit
```bash
# Verify that all rule files (root AGENTS.md, GEMINI.md, and scoped .agents/rules/*.md) strictly adhere to the 24,000-byte cap
find . -name "*.md" \( -path "*/rules/*" -o -name "AGENTS.md" -o -name "GEMINI.md" \) -exec wc -c {} + | awk '$1 > 24000 && $2 != "total" { print "VIOLATION: " $2 " is " $1 " bytes" }'
```

### 11.4 Plugin & Schema Validation

The repository is structured as a standalone workspace and configuration project rather than an installable plugin package (which requires a root `plugin.json` manifest). Running `agy plugin validate` directly on the repository root will exit with code 1 indicating that no `plugin.json` was found.

If developing or packaging modular extension plugins within `.agents/plugins/<plugin-name>/`, validate them using:

```bash
# Validate specific plugin directory under strict mode (when plugin.json exists)
if [ -d ".agents/plugins" ]; then
  for plugin in .agents/plugins/*; do
    if [ -f "$plugin/plugin.json" ]; then
      agy plugin validate "$plugin" --strict
    fi
  done
else
  echo "Standalone workspace configuration: no packaged plugins to validate."
fi
```

For workspace configuration validation, verify schema files using `jq empty` as demonstrated in Section 11.2.
