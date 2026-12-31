# Claude Code Configuration

Global [Claude Code](https://claude.ai/code) configuration managed inside `agent-config` as an **opt-in** harness.

- **Shared standards** — inherits universal engineering, security, credential, and branching/PR rules from [`../shared/AGENTS.md`](../shared/AGENTS.md) via `~/.claude/rules/shared-standards.md`
- **Security** — native Claude Code `sandbox` enabled, expanded `permissions.deny` for sensitive paths, and fail-closed `PreToolUse` hooks for credential paths, hardcoded secrets, and destructive Bash commands
- **Notifications** — OS notification + terminal bell fallback on macOS, Linux, and Windows subsystem terminals
- **Shared + Claude skills** — per-skill symlinks combine `shared/skills/*` (including `/ship` and `/handoff`) with Claude-specific `/commit`, `/push`, and `/explain-code`
- **Global agents** — `code-reviewer`, `planner`, `architect`, and `doc-updater`
- **Output styles** — `aware` and `aware-deep`
- **Status line** — project directory, model, context %, cost, lines changed, 5h rate limit, duration, worktree, and agent indicators
- **Catalog** — optional per-project agent and hook templates under `catalog/`

## Table of Contents

- [Architecture](#architecture)
- [Quick Start (Opt-In)](#quick-start-opt-in)
- [What's Included](#whats-included)
- [Security](#security)
- [Extending](#extending)
- [License](#license)

---

## Architecture

`claude/` is disabled by default so `~/.claude` stays untouched unless you explicitly opt in via [`.local/harnesses.env`](../harnesses.env.example) or `--harnesses`.

When `claude` is active, [`../setup.sh`](../setup.sh) installs managed symlinks inside `~/.claude/` without touching runtime state (`projects/`, `history.jsonl`, `.credentials.json`, `settings.local.json`) and links rules and skills per item so project-local overrides continue to work cleanly:

```
<agent-config>/
├── shared/
│   ├── AGENTS.md                  ──▶ ~/.claude/rules/shared-standards.md
│   └── skills/<skill>/            ──▶ ~/.claude/skills/<skill>/
└── claude/
    ├── CLAUDE.md                  ──▶ ~/.claude/CLAUDE.md
    ├── settings.json              ──▶ ~/.claude/settings.json
    ├── statusline-command.sh      ──▶ ~/.claude/statusline-command.sh
    ├── rules/*.md                 ──▶ ~/.claude/rules/*.md
    ├── hooks/                     ──▶ ~/.claude/hooks
    ├── agents/                    ──▶ ~/.claude/agents
    ├── output-styles/             ──▶ ~/.claude/output-styles
    ├── skills/<skill>/            ──▶ ~/.claude/skills/<skill>/
    └── catalog/                   (opt-in per-project templates, not symlinked)
```

---

## Quick Start (Opt-In)

From the repository root:

```bash
# Option A: persist opt-in locally in gitignored .local/harnesses.env
mkdir -p .local
cp harnesses.env.example .local/harnesses.env
# Edit .local/harnesses.env to set ACTIVE_HARNESSES="antigravity,claude" (or include codex)

# Preview, install, and verify
./setup.sh --dry-run
./setup.sh
./setup.sh --check
```

Or enable for a single invocation without editing `.local/harnesses.env`:

```bash
./setup.sh --harnesses antigravity,claude
./setup.sh --harnesses antigravity,claude --check
```

Restart Claude Code after installation.

---

## What's Included

| Path | Purpose |
|------|---------|
| [`CLAUDE.md`](CLAUDE.md) | Global Claude instructions layered over `~/.claude/rules/shared-standards.md` |
| [`settings.json`](settings.json) | Native sandbox, `permissions.deny`, `PreToolUse`/`Notification` hooks, `statusLine`, plugins, effort level |
| [`statusline-command.sh`](statusline-command.sh) | Custom status line with exact `$HOME` shortening (`~`) and session metrics |
| [`rules/tooling.md`](rules/tooling.md) | Package manager, TypeScript, testing, Docker, and repo-first commit format rules |
| [`rules/performance.md`](rules/performance.md) | Subagent model routing and context window management |
| [`hooks/protect-sensitive.sh`](hooks/protect-sensitive.sh) | Fail-closed `PreToolUse` (`Write\|Edit`) hook blocking `.env`/`.env.*` (allowing `.env.example`/`.env.template`), `.pem`, `credentials.json`, and SSH private keys |
| [`hooks/scan-secrets.sh`](hooks/scan-secrets.sh) | Fail-closed `PreToolUse` (`Write\|Edit`) hook blocking PEM keys, AWS (`AKIA`/`ASIA`), GitHub (`gh*_`), GitLab (`glpat-`), Slack (`xox*-`), Anthropic, and OpenAI tokens |
| [`hooks/bash-write-protect.sh`](hooks/bash-write-protect.sh) | Fail-closed `PreToolUse` (`Bash`) hook (with `hooks/lib/` path/segment helpers) blocking redirects/`tee` to sensitive files, `rm -rf /` (`/*`, `~`, wrappers), disk/fork-bomb ops, and `git push` (including `git -C ... push`) |
| [`hooks/notify.sh`](hooks/notify.sh) | Cross-platform attention notification with terminal bell fallback |
| [`skills/commit/SKILL.md`](skills/commit/SKILL.md) | `/commit` — repo-convention commit flow with branch safety, secret scan, and no AI attribution |
| [`skills/push/SKILL.md`](skills/push/SKILL.md) | `/push` — remote validation and user-run push instructions (respecting `bash-write-protect.sh`) |
| [`skills/explain-code/SKILL.md`](skills/explain-code/SKILL.md) | `/explain-code` — analogy, ASCII diagram, step-by-step walkthrough, and gotcha |
| [`output-styles/aware.md`](output-styles/aware.md) | Default concise experienced-engineer output style |
| [`output-styles/aware-deep.md`](output-styles/aware-deep.md) | Guided implementation style for hands-on coding |
| [`agents/code-reviewer.md`](agents/code-reviewer.md) | Tiered code reviewer aligned with `CLAUDE.md`, `AGENTS.md`, and `shared-standards.md` |
| [`agents/planner.md`](agents/planner.md) | Implementation planning specialist |
| [`agents/architect.md`](agents/architect.md) | System design and ADR specialist |
| [`agents/doc-updater.md`](agents/doc-updater.md) | Documentation and codemap sync specialist |
| [`catalog/agents/README.md`](catalog/agents/README.md) | Optional per-project agent templates |
| [`catalog/hooks/README.md`](catalog/hooks/README.md) | Optional per-project hook templates |

---

## Security

Security is enforced through three layers with standard interactive permission prompting preserved.

### Layer 1 — Native Sandbox (`settings.json`)

```json
"sandbox": {
  "enabled": true,
  "autoAllowBashIfSandboxed": true,
  "allowUnsandboxedCommands": false
}
```

On Linux, native sandboxing requires `bubblewrap` and `socat` installed on the host. Projects can extend `sandbox.network.allowedDomains` or `excludedCommands` in project `.claude/settings.json`.

### Layer 2 — Permission Deny Rules (`settings.json`)

Evaluated by Claude Code before tools execute:

- Secret files & credential directories: `Read(.env)`, `Read(.env.*)`, `Read(~/.ssh/**)`, `Read(~/.aws/**)`, `Read(~/.gnupg/**)`, `Read(~/.config/gh/**)`, `Read(~/.git-credentials)`, `Read(~/.docker/**)`, `Read(~/.kube/**)`
- Self-modification protection: `Edit`/`Write` denied on `~/.claude/settings.json`, `./.claude/settings.json`, `./.claude/settings.local.json`, `~/.claude/hooks/**`, and `./.claude/hooks/**`

### Layer 3 — Fail-Closed `PreToolUse` Hooks (`hooks/`)

- [`hooks/protect-sensitive.sh`](hooks/protect-sensitive.sh): basename/extension matching blocks sensitive writes while allowing `.env.example`, `.env.template`, `harnesses.env.example`, and `foo.env.ts`
- [`hooks/scan-secrets.sh`](hooks/scan-secrets.sh): blocks known private key and API token patterns in written/edited content
- [`hooks/bash-write-protect.sh`](hooks/bash-write-protect.sh): token-aware command inspection (sourcing `hooks/lib/bash_write_protect_{paths,segments,subst}.sh` fail-closed) blocks redirects, multi-arg `tee`, destructive `rm`/`chmod`/`mkfs`/`dd`/fork bombs (including `sudo`/`env`/`command` wrappers and `/bin/rm`), and `git push` (including `git -C ... push`) while allowing safe paths like `rm -rf /tmp/build`
- All three `PreToolUse` hooks exit `2` (fail-closed) if `jq` is unavailable or input JSON fails to parse

---

## Extending

- **Universal skills**: add to `shared/skills/<name>/SKILL.md` so all active harnesses receive per-skill links.
- **Claude-only skills**: add to `claude/skills/<name>/SKILL.md`.
- **Agents / Output styles / Rules**: add under `claude/agents/`, `claude/output-styles/`, or `claude/rules/`.
- **Per-project templates**: copy templates from [`catalog/agents/README.md`](catalog/agents/README.md) or [`catalog/hooks/README.md`](catalog/hooks/README.md) into a project's `.claude/` directory.
- **Local machine notes**: store private machine, host, or subscription notes only in gitignored `.local/`.

---

## License

See [`../LICENSE`](../LICENSE).
