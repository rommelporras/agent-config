---
name: commit
description: Create a git commit following conventional commit format with pre-commit secret scans, branch checks, and structured commit messages. Use when the user explicitly asks to commit changes.
---

# Git Commit Skill

Create a git commit following these rules exactly. Work through each step in sequence and halt immediately if any step reveals an issue.

## Arguments

- If the user provides a commit message in their prompt, use it as the base message (still format properly and execute all verification steps).
- If no message is provided, determine the appropriate message from the staged and modified diffs.

## Step 1 — Understand Current Repository State

Inspect repository state by running:
- `git status` — identify staged, unstaged, and untracked files
- `git diff` — review unstaged modifications
- `git diff --cached` — review staged changes
- `git log --oneline -5` — check commit message style conventions in use

If there are no changes at all (working tree clean and index empty), stop immediately and inform the user. Never create an empty commit.

## Step 1.5 — Branch Safety Check

Determine the current branch from `git status`.

If the branch is `main` or `master`:
1. Check repository rules for branch protection or trunk-based policies.
2. Confirm with the user if committing directly to `main` is intended:
   > "You are currently on `<branch>`. Do you want to commit directly to `<branch>`?"
3. Only proceed if the user has explicitly requested or approved committing to `main`. Otherwise, halt or recommend creating a topic branch.

## Step 2 — Pre-Commit Secret & Leak Scan

Before staging files, scan all modified and untracked files for accidentally leaked credentials or private tokens:
- Private keys: `-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----`
- AWS access keys: `\bAKIA[0-9A-Z]{16}\b`
- GitHub tokens: `\bgh[pousr]_[A-Za-z0-9_]{36,}\b`
- Slack tokens: `\bxox[baprs]-[0-9a-zA-Z]{10,48}\b`
- OpenAI / Anthropic keys: `\bsk-[a-zA-Z0-9]{20,}\b` or `\bsk-ant-api\b`
- Private user paths: `/home/<user>` or hardcoded private usernames

If any unredacted credential or secret pattern is detected, **stop immediately**. Report the file name and line number. Never stage or commit leaked secrets.

## Step 2.5 — Test Suite & Verification Gate

Before staging code changes, run the repository test suite to verify zero regressions:
```bash
./tests/run_e2e_tests.sh
```
If any test fails or errors, halt immediately. Never commit broken code or bypass verification gates.

## Step 3 — Draft the Commit Message

Follow Conventional Commits: `<type>: <short description>`

### Commit Types

| Type | When to Use |
|---|---|
| `feat:` | New feature, capability, or customization asset |
| `fix:` | Bug fix or security patch |
| `docs:` | Documentation changes only |
| `refactor:` | Code restructuring without behavioral changes |
| `chore:` | Maintenance, tooling, dependencies, or configuration |
| `test:` | Adding or refactoring unit, boundary, or E2E tests |
| `infra:` | CI/CD, sandboxing, MCP bridges, or setup installer |

### Formatting Rules

1. **Subject Line**:
   - Maximum 72 characters.
   - Lowercase immediately following the type colon (`feat: add ...`, not `feat: Add ...`).
   - Imperative mood ("add", "fix", "update", not "added" or "fixing").
   - No trailing period.
2. **Commit Body**:
   - Add a commit body whenever:
     - 4 or more files are changed.
     - A new feature, tool, or subagent is introduced.
     - A bug fix involves non-obvious root causes or security gates.
     - A major architectural refactor touches multiple components.
   - Separate subject line and body with a single blank line.
   - Wrap body text at 72 characters.
   - Explain **why** the change was made and summarize key capabilities.
   - Include a metrics / stats line (e.g. test counts, pass rates) when applicable.
3. **Strict Attribution Invariant**:
   - **NEVER include AI attribution lines** (no `Co-Authored-By: Claude / Gemini`, no `Generated with...`, and no references to AI models or tools in commit metadata).

## Step 4 — Stage Specific Files

Stage files explicitly by path. **Never run `git add -A` or `git add .`** to avoid accidentally staging untracked scratchpads, credentials, or transient logs:
```bash
git add <file1> <file2> ...
```

## Step 5 — Create the Commit

Use a heredoc to preserve commit message formatting and line breaks:

```bash
git commit -m "$(cat <<'EOF'
type: concise subject line under 72 chars

Detailed body explaining why and what changed.

- Component 1: specific change description
- Component 2: specific change description
EOF
)"
```

## Step 6 — Verify & Report

Verify the newly created commit by running:
```bash
git log -1 --stat
git status
```

Report the verbatim output to the user so the commit SHA, subject line, and clean status are confirmed.

## Hard Stops

- **Secret Detected**: Abort immediately. Never stage or commit secrets.
- **Test Failure**: Abort immediately. Never commit broken code.
- **No Changes**: Do not create an empty commit.
- **Never Push**: Never execute `git push` unless the user explicitly requests it after the commit is created.
