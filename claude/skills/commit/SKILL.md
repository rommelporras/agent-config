---
name: commit
description: Create a git commit matching repository conventions. Use when the user explicitly asks to commit changes.
argument-hint: "[optional: commit message]"
disable-model-invocation: true
allowed-tools: Bash, Read, Grep, Glob
---

Create a git commit following these rules and `shared/AGENTS.md` (`~/.claude/rules/shared-standards.md`). Work through each step in order and stop immediately if a step reveals a problem.

## Arguments

If `$ARGUMENTS` is provided, treat it as the commit message (still apply formatting rules and run all steps).
If empty, determine the message from the staged/modified changes.

## Step 1 — Understand current state

Run these in parallel:
- `git status` — identify staged, unstaged, and untracked files
- `git diff` — unstaged changes
- `git diff --cached` — staged changes
- `git log --oneline -5` — confirm the repository's commit style convention in use

If there are no changes at all (nothing staged, nothing modified), stop here and say so. Do not create an empty commit.

## Step 2 — Branch safety check

Read the current branch from the `git status` output above.

If the branch is `main` or `master`:
1. Check the project `CLAUDE.md` / `AGENTS.md` for branching rules (`shared/AGENTS.md` requires explicit approval before committing directly to `main` or `master`, and `feature/*` branches + PRs on `github.com` remotes).
2. **Stop and ask the user to confirm** before doing anything else — do not stage, do not commit.

Say: "You are on `<branch>`. This branch is protected — [summarize the branching rule from `CLAUDE.md`/`AGENTS.md`, or 'direct commits to main/master require explicit approval']. Do you want to commit directly to `<branch>`?"

Only continue if the user explicitly confirms.

## Step 3 — Secret and privacy scan

Before staging anything, inspect modified and untracked text files for leaked secrets or private/machine identifiers:
- Private key headers: `-----BEGIN (RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----`
- AWS access key IDs: `(AKIA|ASIA)[0-9A-Z]{16}`
- GitHub tokens: `gh[pousr]_[A-Za-z0-9]{36,}`
- GitLab tokens: `glpat-`
- Slack tokens: `xox[baprs]-`
- Anthropic API keys: `sk-ant-api`
- OpenAI project keys: `sk-proj-`
- Personal usernames, hostnames, private account IDs, or `.env*` secrets (outside `.env.example`/`.env.template`)

Use `git diff`, `git diff --cached`, and untracked file reads (do not read binary files or credential files).
If a secret or privacy leak is found, **stop immediately**. Report the file and pattern, and do not proceed to staging.

## Step 4 — Verification gate

Run or confirm the repository's required verification checks for the changed files before committing. Never commit unverified behavior changes.

## Step 5 — Draft the commit message

Match the repository's existing commit style from `git log --oneline -5`. When no prior convention exists, use conventional commits (`type: short description`):

| Type | When to use |
|---|---|
| `feat:` | New feature or capability |
| `fix:` | Bug fix |
| `docs:` | Documentation only |
| `refactor:` | Code restructure, no behavior change |
| `chore:` | Build, tooling, config, dependencies |
| `infra:` | Infrastructure, deployment, CI/CD |

Rules:
- Subject line: concise, max 72 characters, lowercase after the colon, no trailing period
- Body: required for non-trivial changes — explain **why**, **what** changed, and **verification** run; blank line after subject, wrap at 72 chars
- **NEVER add AI attribution** — no "Co-Authored-By: Claude", no "Generated with Claude Code", no AI references of any kind

## Step 6 — Stage specific files

Stage files by name. **Never use `git add -A` or `git add .`** — they risk including unintended files.

Only stage files that are directly part of this commit's intent. If unrelated changes are mixed in, ask the user what to include before staging.

## Step 7 — Create the commit and verify

Pass the message via HEREDOC to preserve formatting:

```bash
git commit -m "$(cat <<'EOF'
type: subject line

Why / what / verification body when non-trivial.
EOF
)"
```

Then run `git log --oneline -1` and `git status` and show both outputs so the user can confirm.

## Hard stops

- **Pre-commit hook failure** — do not retry with `--no-verify`. Report the failure and ask the user how to proceed.
- **No changes** — do not create an empty commit.
- **Secret or privacy leak found** — stop before staging. Never suppress or bypass.
- **Never push** unless the user explicitly asks after the commit is created.
