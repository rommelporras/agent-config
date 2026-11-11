---
trigger: always_on
---

# Security, Isolation & Sandbox Boundary Rules

These rules enforce strict isolation, credential protection, and filesystem sandboxing across all interactive and automated Antigravity CLI operations.

## 1. Zero-Pollution & Filesystem Isolation

1. **Workspace Boundary**: All operations, scratch scripts, logs, and generated files must remain strictly within the current working repository.
2. **External Repository Protection**: Never create, edit, or touch configuration files, rules, or hidden directories in parent or sibling projects (including `$PRIMARY_CLI_CONFIG` or primary Kiro CLI directories).
3. **Write Restrictions**:
   - Write tools (`write_file`, `edit_file`) are restricted to project-local paths.
   - Writing to sensitive host directories (`/etc`, `/usr`, `/boot`, `/var`) is strictly forbidden.
   - Subagents operate with designated tool allowances (`read_file`, `search_files`, `run_command`) and must respect command execution policies.

## 2. Credential & Secret Protection

1. **Sensitive File Blacklist**: The agent must never read, write, stage, or log contents of:
   - Environment secret files: `.env`, `.env.local`, `.env.production`
   - Authentication tokens: `*token*`, `*secret*`, `*credential*`, `*api-key*`, `*id_rsa*`, `*id_ed25519*`
   - Cloud and shell credentials: `~/.aws/credentials`, `~/.ssh/*`, `~/.gnupg/*`, `~/.netrc`
2. **Output Sanitization**:
   - Prior to emitting command outputs, logs, or handoff reports, scan for high-entropy tokens, private keys (`BEGIN RSA PRIVATE KEY`), bearer tokens, and API keys.
   - Redact detected secrets immediately with `[REDACTED_SECRET]`.
3. **Public Repository Safety**:
   - This configuration is engineered for open-source publication on public GitHub.
   - Never embed internal corporate identifiers, internal hostnames, tenant names, private IP blocks, or proprietary account aliases in rules, skills, configs, or tests.

## 3. Command Execution & Sandbox Guardrails

1. **Safe Command Execution**: Commands run via `run_command` must be scoped to the project task. Destructive commands (`rm -rf /`, `mkfs`, `dd`, fork bombs, unauthorized package removals) are prohibited.
2. **Network Sandboxing**:
   - Outbound network calls during delegated offload tasks should only connect to approved package registries or local development services.
   - Interactive CLI sessions run within the designated sandbox environment when `--sandbox` is enabled.
3. **Fail-Closed Principle**: If a command or tool invocation encounters ambiguity regarding permissions or safety, abort execution and report the boundary event to the operator.
