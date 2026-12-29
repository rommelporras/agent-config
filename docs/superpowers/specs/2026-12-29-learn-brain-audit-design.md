# Design: Cross-Session Brain Audit & Strict 4k Rule Budget Gate

**Status:** Draft (pending final skill name, open decisions below, and user approval)
**Branch:** `feature/learn-brain-audit`
**Working Skill Name:** `learn-brain-audit` (`.agents/skills/learn-brain-audit/`)

> [!IMPORTANT]
> Do not implement product code, edit `settings.json`, or alter hooks until the final skill name, open decisions, and this design doc are approved.

## Intent & Why

Antigravity's built-in `/learn` command already turns a single live session correction into a reviewable rule or skill proposal. The only friction point is having to remember to run `/learn` before closing an important window.

This design removes that manual habit without weakening `agent-config`'s existing safety or budget guardrails:

1. Add a **repo-local, on-demand deep session-mining skill** (working name `learn-brain-audit`) that reads local transcripts across `~/.gemini/` (Desktop, CLI, and IDE), deduplicates against prior sweeps and existing `learning_proposal.md` artifacts, and files sanitized, actionable GitHub Issues so proposals can be reviewed or implemented later from a phone, AGY Cloud, or another device when quota is available.
2. Enforce a **strict 4,000-token always-on rule budget gate** with a required written override justification before any bump (and a separate global vs. repo-combined readout), because the repository is currently at **~3,985 / 4,000 est. tokens** (~15 tokens of headroom).

## Goals, Non-Goals & Anti-Goals

**Goals**
- Eliminate remembering to run `/learn` at the end of Desktop/CLI/IDE sessions.
- Support both unattended **Antigravity Desktop `/automation`** runs (targeting `agent-config`) and manual invocation from **AGY CLI** inside `agent-config`.
- Keep global `retro` lean and distinct (zero duplication of single-session telemetry audits).
- Keep proposals reviewable from any device via desensitized GitHub Issues on `rommelporras/agent-config`.
- Stop rule creep by making 4,000 est. tokens an enforced gate requiring documented justification to exceed.

**Non-Goals**
- Auto-editing rules, skills, agents, hooks, or `settings.json` without human approval.
- Adding per-turn `Stop`, `PostToolUse`, `PreToolUse`, `PreInvocation`, or `PostInvocation` hooks.
- Adding any skill metadata overhead to external third-party repositories.
- Building a cross-harness memory database for Codex or Claude Code.
- Guaranteeing automated detection of arbitrary English private business terms in free text (addressed structurally via zero-quote proposals + optional local blocklist + fail-closed checks).

**Anti-Goals**
- Leaking raw prompts, transcript snippets, error logs, external repo names/paths, secrets, usernames, hostnames, emails, or client codenames into a public GitHub Issue or PR.
- Spamming duplicate GitHub Issues on repeated sweeps.
- Silently bumping `MAX_COMBINED_RULE_TOKENS` without proving why the rule cannot be a skill, `model_decision` rule, or mechanical check.
- Running un-sanitized `gh` mutations, unattended branch pushes/PRs, or direct commits to `main`.

## Constraints

- **Antigravity platform:**
  - No `SessionEnd` hook exists; `Stop` fires after every turn, and all command hooks run synchronously.
  - `/schedule` lives only inside a single conversation; persistent scheduled runs require Antigravity Desktop **`/automation`** (`~/.gemini/config/sidecars/<automation-id>/sidecar.json` locally on the laptop).
  - Local automations require the laptop awake and Antigravity Desktop open (`Prevent sleep` and `Keep in menu bar` under `Settings > General > Application`). Cloud automations cannot read local `~/.gemini/*/brain/` directories.
  - Unattended automations auto-deny any tool or command that would normally ask for approval; required permissions must be recorded once during the guided test run (`agent_permissions`).
  - Under `"enableTerminalSandbox": true`, reading `~/.gemini/antigravity*/brain/` from shell commands may be blocked unless allowed by `agent_permissions` (automation) or interactive approval (CLI).
  - Local transcript roots (from Antigravity customization docs):
    - Desktop App: `~/.gemini/antigravity/brain`
    - CLI: `~/.gemini/antigravity-cli/brain`
    - IDE: `~/.gemini/antigravity-ide/brain`
- **Repository rules:**
  - Keep `antigravity/hooks/global-hooks.json` `SessionStart`-only (`antigravity/tests/test_suite.py` enforces no `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, or `Stop`).
  - Public-repo privacy: no secrets, tokens, emails, account IDs, ARNs, usernames, local hostnames, local `/home/*` or `/Users/*` paths, personal timezones, or corporate identifiers in tracked files or GitHub Issues.
  - Zero AI attribution in commits, code, docs, or generated Issues.
  - Never invoke `agy` from scripts, hooks, tests, or delegated agents.
  - All changes to `main` go through `feature/*` pull requests.

## Role Boundary (No Overlap With Existing Tools)

| Tool | Scope | Purpose |
|---|---|---|
| `/learn` *(built-in)* | 1 live correction | Immediate in-window rule or skill draft |
| `retro` *(global)* | 1 session (any repo) | Fast debrief: usage, cache hits, permissions, rule bloat |
| `learn-brain-audit` *(repo-local)* | All recent `~/.gemini/` sessions | Deep cross-session mining → desensitized GitHub Issues for `agent-config` |
| `correct` *(shared)* | 1 target repo's codebase | Structural prevention (architecture → lint/CI → tests → docs) |

## Approaches Considered

1. **Scheduled batch sweep via Desktop `/automation` + repo-local on-demand skill *(Selected)***
   - Zero per-turn overhead, zero mid-task interruption, captures sessions even if a window is closed abruptly, keeps `global-hooks.json` `SessionStart`-only, and adds 0 metadata tokens to external workspaces (following `.agents/skills/ship/SKILL.md`).
   - Trade-off: runs asynchronously rather than while the original chat is open; requires laptop awake (or manual **Run Now** / CLI run) to read local `~/.gemini/` files.
2. **Quiet `Stop` hook → local queue + `SessionStart` count *(Deferred)***
   - Tracks sessions across all surfaces via `transcriptPath` with zero model tokens on clean turns.
   - Trade-off: requires relaxing the `SessionStart`-only test invariant, adds a synchronous script at the end of every turn, and still leaves the user to trigger a review manually. Can be layered later if directory discovery ever proves insufficient.
3. **Auto-propose via `Stop` hook (`decision: "continue"`) *(Rejected)***
   - Closest to live automatic `/learn`, but because `Stop` fires on every finished turn rather than window close, it risks interrupting normal work and spending tokens mid-task.
4. **Extending global `retro` instead of a new repo-local skill *(Rejected)***
   - User wants global `retro` kept focused and separate, and wants a deeper cross-session analysis skill scoped to `agent-config`.

## Design

### Part A — Repo-Local Skill (`.agents/skills/learn-brain-audit/`)

```text
.agents/skills/learn-brain-audit/
├── SKILL.md                     # On-demand workflow, zero-quote contract, Desktop automation guide
└── scripts/
    └── scan_brain_sessions.py   # Stage 1 deterministic scanner, watermark, dedup & Issue sanitizer
```

*(Note: reuse helpers or CLI output from `antigravity/skills/retro/scripts/analyze_usage.py` rather than duplicating transcript parsing. Keep any edit to `analyze_usage.py` minimal and backwards-compatible, e.g., accepting repeatable `--brain-dir` or importing its pure helpers.)*

#### Stage 1: Deterministic Read-Only Scan (`scan_brain_sessions.py`)

- Scans all three standard brain roots (`~/.gemini/antigravity/brain`, `~/.gemini/antigravity-cli/brain`, `~/.gemini/antigravity-ide/brain`), skipping surfaces that do not exist yet without counting missing surfaces as errors.
- Supports `--brain-dir` (repeatable) and `--state-file` overrides for testing and alternate installs.
- Uses a **rolling 30-day lookback window** (override via `--days N`) for Stage 1 deterministic cross-session counts, while the watermark separates already-swept sessions from new ones (so a pattern seen once in week 1 and once in week 2 still reaches `>= 2` without storing signal metadata):
  - Default watermark path: `~/.local/state/agent-config/learn-brain-audit.json` (outside the repo, `0600` when created).
  - Stores only `{surface, session_hash, mtime_iso, status, last_sweep_at}` — **zero** prompt text, code, titles, paths, error messages, or signal hashes.
  - Updates the watermark only after a sweep completes cleanly (or marks individual sanitized findings as filed/skipped).
- Extracts objective signals per session (no raw text persisted in watermark):
  - Usage/error/retry/duplicate-read/serial-read/thinking metrics via `analyze_usage.py` helpers.
  - User-correction cues in `USER_INPUT` records (explicit pushback/reversal phrasing and rapid follow-up corrections).
  - Failed-then-fixed sequences (an error step followed by a succeeding edit or command on the same tool/target).
  - Repeated permission or sandbox denials.
  - Skill/agent usage and post-invocation retry counts.
  - Presence of `learning_proposal.md` artifacts in the session folder so already-captured `/learn` proposals are flagged for dedup.
- Groups signals across sessions inside the rolling window (Desktop + CLI + IDE combined) to distinguish recurring patterns (`>= 2` sessions) from one-off noise; Stage 2 LLM synthesis reads only **new/unreviewed** flagged sessions plus those cross-session counts. *(Single-session explicit corrections vs. `>= 2` hard gate: see Open Decision #5.)*
- If sandbox permissions block reading a brain root, reports the unreadable surface cleanly and exits without bypassing the sandbox.

#### Stage 2: Targeted Synthesis (LLM, Flagged Sessions Only)

- Reads only flagged sessions — and only the specific lines of `transcript_full.jsonl` referenced when `truncated_fields` is set — to avoid blowing context.
- Checks existing `agent-config` files (`shared/AGENTS.md`, `antigravity/.agents/rules/*.md`, `antigravity/skills/*/SKILL.md`, `shared/skills/*/SKILL.md`, `antigravity/.agents/agents/*.md`, `antigravity/settings/settings.json`) so proposals update/condense existing targets instead of duplicating rules.
- Applies a 3-way enforcement hierarchy:
  1. **Mechanical check** (`settings.json`, hook, lint, or test) — preferred, 0 rule tokens.
  2. **On-demand skill or `trigger: model_decision` rule** — 0 always-on tokens (or minimal metadata).
  3. **Always-on rule prose** — tighten or replace existing text first; flag any net increase against the 4,000-token gate (Part B).
- Caps output to the top **5–7** highest-signal findings. If nothing actionable remains, outputs `"Clean sweep — N sessions checked (Desktop/CLI/IDE), no config changes needed."` and opens no Issue.

#### Public-Repo Desensitization & GitHub Issue Publishing

*(Default proposal below — see Open Decisions #2 and #3.)*

- **Issue-only on unattended runs** (no unattended Draft PRs or branch pushes): lightweight, no stale branch conflicts while waiting for quota, and ready to implement later from phone/AGY Cloud (*"implement issue #N"* → `feature/*` branch → PR per `shared/AGENTS.md`).
- **Dedup before creating:** query `gh issue list --state all` for a stable deterministic fingerprint marker (e.g., `<!-- learn-brain-audit:fp=<hash> -->` computed from normalized `target_path + signal_class`):
  - **Open match:** add a brief sanitized recurrence comment (if session count increased) instead of opening a duplicate.
  - **Closed as `not planned` (rejected):** suppress permanently — do not re-create.
  - **Closed as `completed`:** suppress for sessions with `mtime <= closedAt`; file a fresh Issue referencing `#N` only when new post-close sessions repeat the pattern.
- **Three-layer fail-closed sanitization gate** before any `gh issue create` / `gh issue comment`:
  1. **Structural zero-quote contract:** Issue bodies may contain *only*:
     - `Target` (relative path inside `agent-config`)
     - `Category` & counts (e.g., surface counts + `>= 2` sessions; no timestamps revealing private schedules if avoidable, no raw session IDs)
     - **Generalized** engineering pattern & root cause (no quoted user prompts, assistant replies, error messages, stack traces, command outputs, external file paths, or external repo/service names)
     - `Enforcement Level` and `Token Impact` (estimated delta vs. 4,000-token gate)
     - Acceptance criteria / suggested verification commands
  2. **Deterministic sanitizer check (`scan_brain_sessions.py --check-issue-body`):** scans the final drafted Markdown and **rejects** on any match for:
     - Private keys, AWS/GitHub/Slack/API token patterns (`gh[pousr]_`, `AKIA`/`ASIA`, `sk-`, `xox*`, etc.)
     - Email addresses, URLs (except public `rommelporras/agent-config` links), IPv4/IPv6 addresses, AWS ARNs / 12-digit account IDs
     - Local absolute paths (`/home/...`, `/Users/...`, `C:\Users\...`), hostnames/usernames derived from current env
     - Suspicious high-entropy secret-like strings
     - AI attribution strings (`Co-Authored-By`, `Generated by`, model credits)
     - Custom terms from an optional gitignored `.local/privacy-blocklist.txt` (client names, internal project codenames, org domains)
  3. **Fail-closed fallback:** if the sanitizer fails, crashes, times out, or flags any pattern, refuse to call `gh issue create` / `gh issue comment`, retain nothing public, and print a short local summary (`"held back: sanitization check failed (<category only>)"`).
- **Residual risk disclosure:** No automated check can catch every unlisted plain-English business term. The zero-quote structural contract is the primary defense; the optional `.local/privacy-blocklist.txt` and manual review gate (if chosen in Open Decision #3) further reduce exposure.

#### Desktop `/automation` & Manual AGY CLI Usage

- **Desktop `/automation` (local only, never committed):**
  - Points at the user's `agent-config` clone with `CRON_TZ=<IANA-zone>` and a chosen cadence (e.g., weekly or daily).
  - Guided test pass records read-only access to `~/.gemini/*/brain/` plus `gh issue list`, `gh issue view`, `gh issue create` (and `gh issue comment` if dedup comments are enabled).
  - Documented laptop reminders: `Prevent sleep` / `Keep in menu bar`, and **Run Now** as fallback after sleep.
- **Manual AGY CLI:**
  - Inside `agent-config`, invoke `/learn-brain-audit` (supports optional flags such as dry-run / `--days N` to inspect proposals in chat without touching GitHub).

### Part B — Strict 4,000-Token Always-On Rule Budget Gate

Verified baseline on `main`:

| File | Scope | Est. Tokens (`estimate_tokens`) |
|---|---|---:|
| `shared/AGENTS.md` | Global | ~2,538 |
| `antigravity/.agents/rules/antigravity-workflow.md` | Global | ~710 |
| **Global subtotal** | External repos | **~3,248** |
| `antigravity/AGENTS.md` | `agent-config` only | ~736 |
| **Combined total** | Inside `agent-config` | **~3,985 / 4,000** |

Changes to `antigravity/tests/test_suite.py` and `antigravity/docs/architecture-and-safety.md`:

1. Keep **4,000 est. tokens** as the default strict combined ceiling (`DEFAULT_MAX_COMBINED_RULE_TOKENS = 4000`).
2. Compute and report **global always-on** (`shared/AGENTS.md` + `antigravity-workflow.md`) separately from **repo-combined** (`+ antigravity/AGENTS.md`), noting clearly that `estimate_tokens()` (`max(len(text) // 4, int(len(text.split()) * 1.33))`) is a heuristic estimate rather than a deployment tokenizer.
3. Enforce a **justified-override gate** if `MAX_COMBINED_RULE_TOKENS` is ever raised above `4,000`:
   - Require a structured entry in `antigravity/docs/architecture-and-safety.md` (exact format left to builder, e.g., table or key-value block) specifying:
     - Approved cap (must be `<= HARD_MAX_COMBINED_RULE_TOKENS`, proposed **6,000** est. tokens)
     - Non-empty justification explaining why the addition could not live in an on-demand skill, a `trigger: model_decision` rule, or a mechanical check (`settings.json` / hook / lint / test)
     - PR reference or date
   - `test_suite.py` fails when combined est. tokens exceed `4,000` without a valid override record, or when the cap exceeds `HARD_MAX_COMBINED_RULE_TOKENS`.
   - Include unit tests (negative controls) proving: missing reason fails, placeholder/whitespace reason fails, and cap above hard ceiling fails.

## Open Decisions (Confirm Before Planning)

1. **Final skill name:** `learn-brain-audit` (working name — accurate for read-only analysis of `brain/`), or adjust the suffix (`learn-brain-review`, `learn-brain-backlog`, `learn-brain-sync`).
2. **GitHub output mode:** **Issues-only** *(proposed default)* for unattended runs, or also support optional Draft PRs?
3. **Publishing gate:** **Auto-create Issues** once all 3 sanitization layers pass *(proposed default — enables phone/AGY Cloud pickup without babysitting the laptop)*, or always hold drafts locally for approval before posting?
4. **Hard ceiling for justified overrides:** **`6,000` est. tokens** *(proposed default)*, or another number?
5. **Single-session corrections vs. `>= 2` gate:** allow **1-session explicit user corrections** (catching missed `/learn` fixes) while requiring `>= 2` distinct sessions for passive friction like retries/errors/duplicate reads *(proposed default)*, or enforce `>= 2` distinct sessions as a hard gate for all findings?

## Spec Calls Made (Check While Reviewing)

- **Global `antigravity/settings/settings.json`:** left **untouched** by default so global permissions across external repos do not change (`agent_permissions` handles Desktop `/automation`; CLI prompts normally for `gh issue` commands). Override if you want global `gh issue list/view` in `allow` and `gh issue create/comment` in `ask`.
- **Cross-sweep recurrence:** Stage 1 uses a rolling 30-day lookback window so the watermark stays strictly free of signal hashes or metadata.
- **Closed-issue dedup:** `gh issue list --state all` suppresses `not planned` issues permanently and suppresses `completed` issues unless new post-close sessions repeat the pattern.

## Left to the Builder

- Exact regex patterns, entropy thresholds, and positive/negative control test fixtures for `scan_brain_sessions.py --check-issue-body` (must reuse/match existing privacy patterns in `antigravity/tests/test_suite.py` and `antigravity/skills/commit/SKILL.md` where applicable).
- Exact CLI flag names and watermark JSON schema for `scan_brain_sessions.py`.
- Exact GitHub Issue label (reuse existing `enhancement` or document creating `learning` — check during implementation).
- Exact minimal helper refactor or import pattern to reuse `antigravity/skills/retro/scripts/analyze_usage.py` without changing global `retro` behavior.
- Exact machine-readable format for the override record in `antigravity/docs/architecture-and-safety.md`.
- Doc sync updates in `README.md`, `antigravity/AGENTS.md`, `antigravity/docs/skills-guide.md`, and `antigravity/docs/cheatsheet.md` (applying `humanizer` to modified human-facing guide prose per `shared/AGENTS.md`).
- Full verification via `./setup.sh --validate`, `python3 -m unittest discover -s tests -v`, and `./antigravity/tests/run_tests.sh` (with `PATH` excluding `agy`).
