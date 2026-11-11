# Antigravity CLI Quickstart Guide

Get up and running with Antigravity CLI as an autonomous secondary workhorse in under 5 minutes.

---

## Overview

This guide walks you through installing, configuring, and verifying **Antigravity CLI** (`agy`) alongside your primary strategic agent (such as Kiro CLI Pro+ with Claude Sonnet 5.5 / Opus).

By delegating mechanical implementation, test generation, and static audits to Antigravity CLI powered by Gemini 3.8 Flash and Gemini 4 Argon, you preserve high-reasoning tokens on your primary agent while accelerating development velocity.

---

## 5-Minute Step-by-Step Onboarding

### Step 1: Clone the Repository

Clone the standalone configuration harness to your preferred local development directory:

```bash
git clone https://github.com/your-username/antigravity-config.git ~/personal/antigravity-config
cd ~/personal/antigravity-config
```

---

### Step 2: Configure Your Workspace Environment

You can configure your local environment in either of two ways:

#### Option A: Automatic Registration via `setup.sh` (Recommended)
Specify your primary target code workspace using `--work-dir`. This automatically populates `.env.local` and registers the directory in runtime configuration:

```bash
./setup.sh --work-dir ~/work/my-project
```

#### Option B: Manual Environment Setup
Copy the provided template to `.env.local` and customize workspace paths:

```bash
cp .env.example .env.local
```

Edit `.env.local` to reflect your machine layout:

```bash
# Primary workspace directory for delegated task offloading
AGY_PRIMARY_WORKSPACE="$HOME/work/my-project"

# Optional: Space-separated additional trusted project paths
AGY_EXTRA_TRUSTED_WORKSPACES=""

# Primary strategic CLI configuration root (used for zero-pollution validation)
KIRO_CONFIG_ROOT="$HOME/.config/kiro"
```

---

### Step 3: Run Setup and Validate Installation

Execute `setup.sh` to initialize runtime symlinks into `~/.gemini/` and verify configuration integrity:

```bash
# Run idempotent installer
./setup.sh

# Verify all links, schemas, and permissions
./setup.sh --validate
```

You can also simulate the setup without altering files:

```bash
./setup.sh --dry-run
```

Expected validation output:
```text
[PREREQ] Verifying system prerequisites...
[OK] git detected: git version 2.43.0
[OK] jq detected: jq-1.7
[OK] python3 detected: Python 3.12.3
[OK] agy detected: 1.5.5
[VALIDATE] Validating JSON configuration syntax and schema rules...
[VALID] JSON syntax valid: ~/personal/antigravity-config/settings/settings.json
[VALID] JSON syntax valid: ~/personal/antigravity-config/mcp/mcp_config.json
[VALID] JSON syntax valid: ~/personal/antigravity-config/hooks/hooks.json
[VALID] Permissions syntax strictly conforms to command(...) pattern.
[VALIDATE] All configuration files validated successfully.
```

---

### Step 4: Run Your First Task Offload

Antigravity CLI provides a unified offloading CLI wrapper (`bin/agy-offload`) that coordinates execution, sandboxing, and handoff generation.

#### Test with a Dry Run
Simulate offloading to inspect the execution parameters before launching:

```bash
bin/agy-offload --dry-run
```

#### Offload a Coding & Test Task
Delegate a practical implementation task to the Gemini 3.8 Flash tier:

```bash
bin/agy-offload \
  --domain coding \
  --tier flash \
  --prompt "Implement email validation function in src/validators.py with comprehensive pytest suite" \
  --verify-cmd "pytest tests/test_validators.py -v"
```

#### Offload a Static Audit & Lint Loop
Offload a code audit and linter-fix loop:

```bash
bin/agy-offload \
  --domain audit \
  --tier flash \
  --prompt "Scan repository for lint errors and formatting violations" \
  --verify-cmd "ruff check ."
```

---

### Step 5: Verify the 5-Component Handoff

Every offload task generates a structured 5-component handoff report. Validate its structure and ensure no sensitive secrets leaked:

```bash
bin/validate-handoff.py tasks/examples/sample-handoff.md --verbose
```

Output checklist confirms:
```text
=== Handoff Validation Report: sample-handoff.md ===

[5 Mandatory Components]
  - Observation         : PASS
  - Logic Chain         : PASS
  - Caveats             : PASS
  - Conclusion          : PASS
  - Verification Method : PASS

[Sanitization & Secret Leaks Scan]
  - Zero leaked private identifiers or secrets detected: PASS

Result: VALID (Handoff passes all criteria)
```

---

## Zero-Pollution Guarantees

When operating dual-agent architectures, configuration contamination between tools can silently corrupt agent behaviors or leak workspace settings. Antigravity CLI enforces strict isolation invariants:

| Guarantee | Mechanism | Verification |
|-----------|-----------|--------------|
| **No Config Pollution** | Zero configuration files (`AGENTS.md`, `GEMINI.md`, `hooks.json`) are ever written to `$KIRO_CONFIG_ROOT` or `$PRIMARY_CLI_CONFIG`. | Tested by E2E test tier `test_f13_01_no_agents_md_in_kiro_root`. |
| **Sandboxed Execution** | Bash commands run inside kernel-isolated namespaces (`--sandbox`) restricting network and filesystem mutations. | Enforced by `PreToolUse` hooks in `hooks/hooks.json`. |
| **Strict Tool Allowlist** | Denies destructive operations (`rm -rf /`, `git push --force`, cloud mutations like `terraform apply`). | Evaluated using `Deny > Ask > Allow` permissions in `settings.json`. |
| **Secret Sanitization** | Automated scanning redacts high-entropy keys, AWS credentials, and private certificates before handoff delivery. | Verified via `bin/validate-handoff.py`. |

---

## Next Steps

Explore the complete documentation suite:

- [Architecture Guide](architecture-guide.md): In-depth breakdown of the 3-tier customization hierarchy, protocol contracts, and MCP server bridges.
- [Task Delegation Guide](task-delegation-guide.md): Delegation matrices, routing logic, and handoff contracts.
- [Dual-Agent Playbook](dual-agent-playbook.md): Real-world SRE, refactoring, and CI/CD offload recipes cutting primary agent token costs by 60–80%.
- [Cheatsheet](cheatsheet.md): One-page reference for CLI flags, slash commands, and test runners.
