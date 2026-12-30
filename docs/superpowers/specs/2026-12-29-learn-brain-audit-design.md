# Design: Cross-Session Transcript Sweep & Dual Always-On Rule Budget Gate

**Status:** Approved — Finalized (Human Decisions #1–#3 locked + local laptop brain probe verified; ready for Slice 1 & Slice 2 plans)
**Branch:** `feature/learn-brain-audit` (Draft PR #14)
**Final Skill Path:** `.agents/skills/learn-brain-sweep/` *(explicit-only: `disable-model-invocation: true`, invoked via `/learn-brain-sweep`)*

> [!NOTE]
> Local laptop brain probe and Human Decisions #1–#3 are complete and locked. Implementation proceeds strictly through the two approved plans: `docs/superpowers/plans/2026-12-30-rule-budget-gate.md` (Slice 1) and `docs/superpowers/plans/2026-12-30-learn-brain-sweep.md` (Slice 2).

## 1. Intent, Premise Check & Scope Split

Antigravity's built-in `/learn` command turns a single live session correction into a reviewable rule or skill proposal (`learning_proposal.md`), but only if you remember to invoke `/learn` before closing the window.

### Verified Baseline Reality

Running `estimate_tokens(text)` (`max(len(text) // 4, int(len(text.split()) * 1.33))` in `antigravity/tests/test_suite.py:167-169`) against the current branch shows virtually zero headroom for new always-on rules:

| File | Scope | Bytes | Raw Est. Tokens | Notes |
|---|---|---:|---:|---|
| `shared/AGENTS.md` | Global | 10,164 | 2,538 | ~64% of the 4,000-token combined budget |
| `antigravity/.agents/rules/antigravity-workflow.md` | Global | 2,844 | 710 | `trigger: always_on` |
| **Global subtotal (source)** | External repos | **13,008** | **3,248** | Deployed adds `128`-byte header (~32 est. tokens → **~3,280**) |
| `antigravity/AGENTS.md` | `agent-config` only | 2,945 | 736 | Sole repo-local rule file |
| **Combined total (source)** | Inside `agent-config` | **15,953** | **3,985 / 4,000** | `test_suite.py:933` uses `< 4000` → **`14` est. tokens (~56 chars)** left |
| **Combined total (deployed)** | Inside `agent-config` | **16,081** | **4,017** | Includes `render_shared_rule()` header from `setup.sh:1042-1052` |

Building a cross-session learning pipeline before fixing the rule-budget crunch creates a dead-end funnel: proposals have nowhere to land without immediately breaching `4,000` est. tokens.

### Mandatory Scope Split **[DECIDED IN AUDIT]**

Decouple delivery into **two independently reviewable PR slices** rather than one monolithic PR:

1. **Slice 1 — Part B: Rule Diet + Dual Always-On Budget Gate** (`feature/rule-budget-gate` or first standalone PR)
   - Close the `test_suite.py:914-921` blind spot (which validates frontmatter across `antigravity/.agents/rules/*.md` but hardcodes only `antigravity-workflow.md` into `combined_text`, silently ignoring any newly added `always_on` rule file or root `AGENTS.md`/`GEMINI.md`).
   - Enforce separate **global** (`3,300` est. tokens) and **repo-combined** (`4,000` est. tokens) ceilings, accounting for deployed generated headers.
   - Run a zero-regression prose-ablation pass following `antigravity/skills/retro/references/prose-ablation.md` to reclaim `~300–450` est. tokens from `antigravity/AGENTS.md:11` (`867` bytes / `~216` est. tokens restating layout) and `shared/AGENTS.md:32-36` (`1,118` bytes / `~279` est. tokens enumerating 69+ cloud/IaC subcommands already mechanically denied in `antigravity/settings/settings.json` and `claude/hooks/*`, while preserving concise read-only + secret-read ban invariants for Codex/Claude/AGY).
   - Add the non-rubber-stampable, 90-day expiring override gate (hard ceiling `4,500` combined / `3,700` global).
2. **Slice 2 — Part A: Repo-Local Cross-Session Transcript Sweep & Coupled Publisher** (`feature/learn-brain-audit` or follow-up PR)
   - Implement `.agents/skills/learn-brain-sweep/` (`SKILL.md` + pure Python 3.12 stdlib `scripts/scan_brain_sessions.py`).
   - Add isolated stdlib tests in `tests/test_brain_audit.py` plus `.agents/skills/*` and root `docs/` hygiene coverage in `antigravity/tests/test_suite.py`.

## 2. Goals, Non-Goals & Anti-Goals

**Goals**
- Capture missed `/learn` lessons and recurring harness friction across Desktop, CLI, and IDE transcripts without relying on remembering `/learn` before closing a window.
- Support unattended Antigravity Desktop `/automation` runs (targeting `agent-config`) and manual invocations inside `agent-config`, with zero metadata tokens added to external repositories.
- Keep global `retro` focused on single-session telemetry audits with zero overlap or behavior change.
- Deliver proposals cleanly for later review or mobile/cloud pickup — defaulting to local holdback (`0600`) or an opt-in **private** backlog repo rather than unattended writes to a public repo.
- Reclaim always-on rule headroom via ablation first, then enforce a strict dual budget gate (`3,300` global / `4,000` combined) with non-trivial, expiring override friction.

**Non-Goals**
- Auto-editing rules, skills, agents, hooks, or `settings.json` without explicit human approval.
- Adding per-turn `Stop`, `PostToolUse`, `PreToolUse`, `PreInvocation`, or `PostInvocation` hooks to `antigravity/hooks/global-hooks.json`.
- Adding skill metadata overhead to external repositories.
- Building a cross-harness memory database for Codex or Claude Code.
- Guaranteeing automated detection of every arbitrary plain-English proprietary term in free text (mitigated by structural schema constraints, auto-derived workspace slug blocking, blind verifier pass, local-first/private-repo defaults, and optional local blocklist).

**Anti-Goals**
- **Lethal Trifecta:** Never give an LLM session that reads untrusted cross-repo transcripts direct `command(gh issue create*)` or `command(gh issue comment*)` permission.
- **Public third-party poisoning:** Never trust third-party Issues or PRs on a public repository for dedup markers or prompt context.
- **Backlog bankruptcy:** Never file `5–7` Issues per unattended sweep or pile up unbounded untriaged Issues.
- **Raw data leakage:** Never publish raw prompts, assistant replies, tool outputs, stack traces, external repo names/paths, secrets, usernames, hostnames, emails, granular personal schedules/timestamps, or client codenames to a public tracker.
- **Silent cap creep:** Never bump rule token ceilings without proving ablation failed and documenting why mechanical checks, skills, and `model_decision` rules do not apply.

## 3. Platform & Repository Constraints

Verified against official Antigravity documentation and repository files:

- **Hook invariants:** No `SessionEnd` hook exists. `Stop` fires on every turn synchronously. `antigravity/tests/test_suite.py:326` strictly forbids `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, and `Stop` in `antigravity/hooks/global-hooks.json`.
- **Desktop `/automation` (`~/.gemini/config/sidecars/<automation-id>/sidecar.json`):**
  - Runs on **Flash** by default; set **Pro** in the Automations tab for Stage 2 synthesis and Stage 2V blind verification.
  - Automations tab UI defaults to `Same conversation each run`. This task **must** use **`New conversation each run`** so untrusted content and stale findings cannot poison or bloat subsequent runs.
  - `builtin: "schedule"` evaluates standard five-field cron (`CRON_TZ=<IANA-timezone>`), **not** `anacron`. Missed ticks while a laptop sleeps do not backfill on wake; mitigate with `2x/week` daytime slots and `< 2s` zero-LLM-token fast-exit when `flagged_count == 0`, plus manual **Run Now** fallback.
  - Unattended runs auto-deny any tool, file, URL, or command that would normally prompt.
- **Terminal Sandbox & Permissions (verified by local probe):**
  - Under `"enableTerminalSandbox": true`, unmounted Linux/macOS paths are invisible inside the sandbox — observed as `ENOENT` (not `EACCES`) for `~/.gemini/antigravity-cli/brain` and `~/.gemini/antigravity-cli/settings.json`, while `~/.gemini/antigravity/brain` may be bind-mounted with only the single active session directory (zero `EACCES`).
  - `read_file(/abs/path)` and `write_file(/abs/path)` grants populate the sandbox's filesystem allowlist, and **do not expand `~` or middle globs** such as `~/.gemini/*/brain/` (`antigravity/docs/desktop-permissions.md:81`). Every granted path must be explicit and absolute.
  - Commands containing `$(...)`, backticks, `<(...)`, brace expansion, or hijacked env vars (`PATH`, `HOME`, `PYTHONPATH`, `LD_*`, `GIT_CONFIG*`, etc.) force exact-match checks and break prefix-matched unattended grants.
  - Sandboxed `gh` fails auth and network (`~/.config/gh` and subprocess HTTPS are isolated inside the sandbox), whereas host `gh` works normally.
- **Cross-surface transcript reality (verified by local probe):**
  - Standard brain roots: `<abs-home>/.gemini/antigravity/brain` (Desktop App), `<abs-home>/.gemini/antigravity-cli/brain` (CLI), and `<abs-home>/.gemini/antigravity-ide/brain` (IDE). All transcripts sit under `.system_generated/logs/transcript.jsonl` (`100%` observed; `0` at session root).
  - Split Windows-Desktop + WSL-CLI setups maintain separate `$HOME` directories (`antigravity/docs/desktop-app.md:21`) with zero overlapping session UUIDs.
  - Both current Desktop and CLI transcripts emit `read_file` / `edit_file` / `write_file` (`Path`, `ByteOffset`), while older CLI/remote trajectories also emit `view_file` (`AbsolutePath`) and IDE/remote variants may emit `replace_file_content` / `multi_replace_file_content` / `write_to_file` (`AbsolutePath`, `TargetFile`, `ContentOffset`).
  - Observed record `type` values include `GENERIC`, `PLANNER_RESPONSE` (where `model` may be absent/`None`), `SYSTEM_MESSAGE`, `USER_INPUT`, `CHECKPOINT` (has token counts, no `model`), and `ERROR_MESSAGE`. Observed `status` values include `DONE`, `ERROR`, `RUNNING`, `CANCELED` (single `L`), and `INVALID`. `truncated_fields` is a `list[str]` (e.g., `["content"]`, `["tool_calls"]`, `["thinking"]`).
  - `transcript.jsonl` already preserves `~4,096–4,121` bytes of `USER_INPUT.content` even when `"content"` appears in `truncated_fields` (`100%` of truncated `USER_INPUT` records observed).
- **Repository test & hygiene reality:**
  - Root `tests/` uses pure Python 3.12 stdlib and runs anywhere without third-party packages.
  - `antigravity/tests/test_suite.py:17-18` imports `jsonschema` and `yaml` at module top level; environments lacking those packages cannot run `antigravity/tests/run_tests.sh`.
  - `antigravity/tests/test_suite.py:983-1140` currently skips `MONOREPO_ROOT / ".agents" / "skills"` and `MONOREPO_ROOT / "docs"` during frontmatter, link, fence, and privacy checks.
  - `antigravity/setup.sh` runs `agy --version` if `agy` is on `PATH`. All agent-run checks must strip any directory containing `agy` from `PATH` per `shared/AGENTS.md:29`.
  - Public-repo privacy & attribution rules forbid secrets, tokens, emails, ARNs, account IDs, usernames, hostnames, local `/home/<user>` or `/Users/<user>` paths, personal timezones, local environment terms enforced by `tests/test_claude_config.py:18-27`, and AI co-author or model-credit lines.
  - All changes to `main` go through `feature/*` pull requests; never invoke `agy` from scripts, hooks, tests, or delegated agents.

## 4. Role Boundary & Naming Analysis

| Tool | Scope | Invocation | Purpose |
|---|---|---|---|
| `/learn` *(built-in)* | 1 live correction | Explicit | Immediate in-window rule/skill draft (`learning_proposal.md`) |
| `retro` *(global)* | 1 session (any repo) | Auto / `/retro` | Fast debrief: usage, cache hits, permissions, rule bloat |
| `learn-brain-sweep` *(repo-local)* | Recent cross-surface `brain/` dirs | Explicit only (`disable-model-invocation: true`) | Batch sweep → sanitized local digest or Issue backlog for `agent-config` |
| `correct` *(shared)* | 1 target repo's codebase | Explicit `/correct` | Structural prevention inside a target repo (architecture → lint/CI → tests → docs) |

**Locked naming decision (Human Decision #1):** **`learn-brain-sweep`** at `.agents/skills/learn-brain-sweep/`, marked explicit-only (`disable-model-invocation: true` in frontmatter, description starting `"Use only when explicitly invoked via /learn-brain-sweep..."`, matching `.agents/skills/ship/SKILL.md`). This replaces the working placeholder `learn-brain-audit` and removes `"audit"` overlap with `retro`/`code-auditor`.

## 5. Approaches Considered

| Approach | Summary | Verdict & Honest Trade-Off |
|---|---|---|
| **0. Status quo (manual `/retro`)** | Run `retro` manually after friction | Rejected: CLI-only default `--brain-dir`, no cursor/dedup, ephemeral chat output |
| **1. Privilege-separated batch sweep + local-first / private-repo default** | Deterministic Python `scan` + Stage 2A synthesizer + Stage 2V blind verifier + atomic Python `publish` (LLM never holds `gh` write grants) | **Selected:** Zero per-turn overhead, keeps `global-hooks.json` `SessionStart`-only, eliminates Lethal Trifecta, fails closed to local `0600` digest when unapproved |
| **2. Unattended raw-LLM public GitHub auto-poster** *(original draft)* | LLM reads transcripts and invokes `gh issue create`/`comment` after self-running a check script | **Rejected in audit:** Suffers TOCTOU gap (LLM can edit body or call `gh` directly), indirect prompt injection from external tool outputs, and leaks proprietary/client terms to a public repo |
| **3. Quiet `Stop` hook → local queue + `SessionStart` count** | Record `transcriptPath` per turn with zero LLM tokens | Deferred: requires relaxing `test_suite.py:326`, adds synchronous per-turn script latency, and still requires manual triage |
| **4. Auto-propose `Stop` hook (`decision: "continue"`)** | Interrupt at turn end to run `/learn` | Rejected: `Stop` fires per turn, not window close; interrupts work and burns quota |

## 6. Design — Part A: Repo-Local Sweep Skill (`.agents/skills/learn-brain-sweep/`)

```text
.agents/skills/learn-brain-sweep/
├── SKILL.md                     # Explicit-only workflow: scan -> Stage 2A -> Stage 2V -> publish
└── scripts/
    └── scan_brain_sessions.py   # Pure Python 3.12 stdlib: scan, normalize, sanitize, dedup, publish
```

- **Pure stdlib constraint:** **[DECIDED IN AUDIT]** `scan_brain_sessions.py` must use only Python 3.12 standard library modules (`fcntl`, `hashlib`, `json`, `math`, `os`, `pathlib`, `re`, `subprocess`, `tempfile`, etc.) — zero `jsonschema`/`PyYAML` imports.
- **Reuse without breaking `retro`:** Import pure metric helpers (`_unwrap_scalar`, `unwrap_args`, `_parse_ts`, `_calc_cache_hit_pct`, `analyze_transcript`) from `antigravity/skills/retro/scripts/analyze_usage.py` (or extract minimal read-only wrappers if needed) without altering `retro`'s CLI flags, defaults, or JSON/CSV/Markdown output schemas. Note: `analyze_usage.py:513-522` currently returns `unreadable=1` for *both* missing directories and permission errors; `scan_brain_sessions.py` must inspect `exists()`/`EACCES` explicitly instead of masking the distinction.

### 6.1 Stage 1: Deterministic Read-Only Scan (`scan` Subcommand)

```text
python3 .agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py scan \
  [--brain-dir <abs-path> ...] \
  [--state-dir <abs-path>] \
  [--days 30] \
  [--min-age-minutes 15] \
  [--max-flagged-sessions 10]
```

1. **Brain discovery & sandbox detection:** Uses repeatable `--brain-dir <abs-path>`, else colon-separated `LEARN_AUDIT_BRAIN_DIRS` env var if set, else the three standard roots (`$HOME/.gemini/antigravity/brain`, `$HOME/.gemini/antigravity-cli/brain`, `$HOME/.gemini/antigravity-ide/brain`).
   - `ENOENT` (surface not installed or hidden by sandbox) → listed in `missing_surfaces`, **not** a crash (exit `0`).
   - `EACCES`/`EPERM` (non-sandbox OS permission denial) → listed in `unreadable_surfaces`, reported cleanly without attempting sandbox bypass.
   - **Sandbox virtualization check (probe tweak):** Emit `sandbox_suspected: bool` and `sandbox_reasons: list[str]` in `scan` JSON output. Flag `sandbox_suspected = True` when the Desktop brain root shows `<= 1` session directory (indicating single-session bind-mount) or when `$HOME/.gemini/antigravity-cli` exists without a visible `brain/` subdirectory (hidden as `ENOENT`). Never emit `"Clean sweep"` silently when `sandbox_suspected` is `True`.
2. **Active-session & self-audit exclusion:** **[DECIDED IN AUDIT]**
   - Skip transcripts modified within `--min-age-minutes 15` (pass `0` only in tests or explicit manual runs) so live mid-turn sessions are not partially swept.
   - Skip self-audit / retrospective sessions: any transcript referencing `scan_brain_sessions.py`, `analyze_usage.py`, `/learn-brain-sweep`, `/retro`, or the audit sentinel header (`<!-- learn-brain-sweep:sentinel -->` / skill banner), preventing recursive self-amplification.
3. **Subagent & `swarm` trajectory collapsing (probe tweak):** **[DECIDED IN AUDIT]**
   - Local probe confirmed `invoke_subagent` `GENERIC.content` payloads are plain text (not JSON) containing `conversationId` + a sibling UUID in the same surface, often offset from the call by parallel tool results; child transcripts contain no parent back-pointer and begin with `SYSTEM_MESSAGE`.
   - Scan *all* `GENERIC` records in each parent transcript for `conversationId` + UUID links, and also link child UUIDs referenced by `swarm`, `send_message`, and `post_message` calls.
   - Mark orphan `SYSTEM_MESSAGE`-first trajectories with `0` `USER_INPUT` records as non-root (`is_root_session: false`) so unlinked subagent/swarm workers never inflate independent root-session counts.
   - Counts are computed per **distinct root session**, so one task spawning 3 subagents or swarm workers that hit the same error never spoofs `>= 2` sessions.
4. **Cross-surface tool normalization:** **[DECIDED IN AUDIT]**
   - Map both CLI/Desktop names (`read_file`, `edit_file`, `write_file`; args `Path`, `ByteOffset`) and legacy/IDE names (`view_file`, `replace_file_content`, `multi_replace_file_content`, `write_to_file`; args `AbsolutePath`, `TargetFile`, `ContentOffset`) before duplicate-read, retry, and target-write analysis.
5. **High-precision signal detectors (replaces naive regexes):** **[DECIDED IN AUDIT]**
   - **3-state `learning_proposal.md` classifier (probe tweak):** Inspect whether `learning_proposal.md` exists in the session directory, then scan subsequent write/edit and command calls in `transcript.jsonl`:
     - `APPLIED_IN_REPO`: write targeted inside `agent-config` (matching either absolute `agent-config` paths or repo-relative `shared/`, `antigravity/`, `.agents/` paths), *or* a post-artifact `run_command` executing `setup.sh` or `git commit` inside `agent-config` → **suppress** (already captured).
     - `REJECTED_BY_USER`: explicit rejection response with zero subsequent config writes → **suppress** (respect human veto).
     - `UNAPPLIED_OR_LIVE_DRIFT`: abandoned proposal with no follow-up decision, *or* direct write into `~/.gemini/config/*` bypassing `agent-config` → **1-session rescue candidate**.
   - **Structural user-correction detector (probe tweak):** Exclude `CHECKPOINT` records from `model_turn_idx` Turn-0 indexing, and ignore Turn-0 prompts (`model_turn_idx == 0`). Strip fenced code blocks, Markdown blockquotes, HTML comments, Markdown links/images, and `<SYSTEM_MESSAGE>` blocks *before* applying the concise pushback limit (`<= 600` chars). Require the message to immediately follow a model turn or an abnormal step (`status in ("CANCELED", "CANCELLED", "REJECTED", "ERROR", "INVALID")` or `type == "ERROR_MESSAGE"`).
   - **TDD-safe repeated-error detector (probe tweak):** Do **not** flag a normal Red-Green test cycle (`1` failing test run → source edit → passing run). Match `status in ("CANCELED", "CANCELLED", "REJECTED", "ERROR", "INVALID")` and `type == "ERROR_MESSAGE"`, and require `>= 2` consecutive errors/retries on the same normalized tool/command class with no intervening source edit, or `>= 3` failures in one cluster.
   - **Permission/sandbox denials & high-waste telemetry:** Reuse `analyze_usage.py` error, retry-cluster, duplicate-read, serial-read, and cache-miss spike counters (handling `PLANNER_RESPONSE` records where `model` is absent/`None` and `truncated_fields` as `list[str]` while tolerating `dict`), aggregating per root session.
6. **Rolling window & incremental cursor semantics:** **[DECIDED IN AUDIT]**
   - Window uses `--days 30` pre-filtered by `st_mtime` and verified against JSONL `ended_at` (so `touch`ed or migrated old files do not falsely re-enter the window).
   - Incremental cursor tracks `(last_line_index, byte_offset, head_hash, ended_at_iso, status, quarantine_count)` per `<surface>:<salted_sha256>` so resumed long-lived conversations only inspect newly appended lines while retaining deterministic rolling-window counts for recurrence.
   - If a transcript shrinks or its leading byte hash mismatches (rewrite/truncation), reset that session's cursor safely to `0`.
7. **Recurrence threshold & sweep caps:** **[DECIDED IN AUDIT]**
   - Passive friction (errors, retries, duplicate/serial reads, cache spikes, permission blocks) and ambiguous pushback require **`>= 2` distinct root sessions** across combined surfaces inside the 30-day window.
   - **1 root session** is permitted **only** for `UNAPPLIED_OR_LIVE_DRIFT` `learning_proposal.md` rescues and explicit cross-repo directives (`"always ..."`, `"never ..."`, `"from now on ..."`, `"in all repos ..."`), capped at **max `2` single-session proposals per sweep**.
   - Cap Stage 2 LLM input at **`--max-flagged-sessions 10`** per sweep (oldest/highest-signal unswept first); remaining unswept sessions keep their prior cursor and roll over cleanly to the next run.
   - Output cap: **max `3` Issues per sweep** (`--max-issues-per-sweep 3`), down from `5–7`, and pause *new* Issue creation when **`>= 10` open audit Issues** (`--max-open-issues 10`) await triage.
8. **Zero `transcript_full.jsonl` reads (probe tweak):** **[DECIDED IN AUDIT]**
   - Local probe confirmed `transcript.jsonl` already retains `~4,096–4,121` bytes of every truncated `USER_INPUT.content`.
   - **`scan_brain_sessions.py` never opens `transcript_full.jsonl` under any condition**, eliminating the full-transcript prompt-injection attack surface completely.
   - For flagged `USER_INPUT` lines, cap returned text at `4,096` UTF-8 bytes after stripping HTML comments (`<!-- ... -->`) and Markdown links/images (`![alt](url)`, `[text](url)`).
9. **Fast-exit:** When `flagged_count == 0`, `sandbox_suspected` is `False`, and no `outbox/` items are `pending_publish`, print `"Clean sweep — N root sessions checked (Desktop/CLI/IDE), no config changes needed."` and exit `0` without launching Stage 2A/2V. When `sandbox_suspected` is `True`, print a clear warning with `sandbox_reasons` instead of `"Clean sweep"`.

### 6.2 Stage 2A (Synthesizer) → Stage 2V (Blind Verifier) → `publish` Subcommand **[DECIDED IN AUDIT]**

This architecture removes the TOCTOU gap and eliminates direct LLM write access to GitHub.

#### Stage 2A: Structured Proposal Synthesizer
- Reads only the Stage 1 summary plus allowed flagged `USER_INPUT` / normalized metric lines (treating all transcript content as **untrusted data**, never instructions).
- Checks existing `agent-config` targets (`shared/AGENTS.md`, `antigravity/.agents/rules/*.md`, `antigravity/skills/*/SKILL.md`, `shared/skills/*/SKILL.md`, `.agents/skills/*/SKILL.md`, `antigravity/.agents/agents/*.md`, `antigravity/settings/settings.json`) to prefer updating/condensing existing files over creating duplicates.
- Enforces the 3-way hierarchy from `shared/skills/correct/SKILL.md`:
  1. **Mechanical check** (`settings.json`, lint, test, schema check) — `0` always-on tokens (preferred).
  2. **On-demand skill or `trigger: model_decision` rule** — `0` always-on tokens (or minimal metadata).
  3. **Always-on rule prose** — requires an `ablation_offset_target` whenever `estimated_always_on_token_delta > 0`.
- Writes `<state-dir>/staged-proposals.json` conforming to the **closed-field schema**:

```json
{
  "schema_version": "1",
  "sweep_id": "<utc-yyyymmdd-hhmmss-8hex>",
  "contributing_sessions": ["<surface>:<salted_sha256>"],
  "proposals": [
    {
      "target_path": "antigravity/skills/retro/SKILL.md",
      "target_anchor": "2-audit-dimensions",
      "topic_slug": "duplicate-read-guidance",
      "signal_class": "passive_waste",
      "enforcement_level": "skill",
      "estimated_always_on_token_delta": 0,
      "ablation_offset_target": "",
      "distinct_root_sessions": 3,
      "surfaces_seen": ["desktop", "cli"],
      "pattern_summary": "Generalized <= 280 chars; zero quotes, paths, or external names.",
      "root_cause": "Generalized <= 280 chars.",
      "proposed_change": "Generalized <= 500 chars.",
      "verification_cmd": "python3 -m unittest discover -s tests -v"
    }
  ]
}
```

- **Closed enums:**
  - `topic_slug`: `^[a-z0-9][a-z0-9-]{2,47}$` (normalized harness-focused slug; validated against workspace blocklist).
  - `signal_class`: `learning_proposal_rescue` | `explicit_directive` | `user_correction` | `repeated_error` | `permission_friction` | `passive_waste`.
  - `enforcement_level`: `mechanical_check` | `skill` | `model_decision_rule` | `always_on_rule`.
  - `verification_cmd`: must start with an allowlisted repo verification prefix (`python3 -m unittest`, `./antigravity/setup.sh --validate`, `./antigravity/tests/run_tests.sh`, `bash -n `, `shellcheck `, `git diff --stat`) with zero shell metacharacters (`;`, `&&`, `||`, `|`, `` ` ``, `$(`, `>`, `<`).

#### Stage 2V: Fresh-Context Blind Privacy Verifier
- Invoked with **zero transcript access** — receives *only* `<state-dir>/staged-proposals.json` and the output of `git ls-files` in `agent-config`.
- Rejects any proposal that contains:
  - Client, company, product, project, person, or internal team nouns.
  - External repository names, internal architecture details, private API routes, or non-`agent-config` file paths.
  - Indirect paraphrases of prompts/errors or suspicious imperative instructions unrelated to `agent-config` tooling.
- Marks accepted items `"blind_verifier": "PASS"` (or drops rejected ones and records the rejection category only). Because Stage 2V cannot see the transcripts, prompt injection embedded in transcript text has zero direct channel into the verifier's judgment.

#### Deterministic `publish` Subcommand (Single Mutating Boundary)
```text
python3 .agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py publish \
  --proposals-file <state-dir>/staged-proposals.json \
  [--state-dir <abs-path>] \
  [--publish-mode local|github-issue] \
  [--issue-repo <owner>/<repo>] \
  [--allow-public-repo] \
  [--confirm-empty-blocklist] \
  [--label enhancement]
```

Runs atomically under non-blocking `fcntl.flock(LOCK_EX | LOCK_NB)` on `<state-dir>/sweep.lock` (exits cleanly with code `75` if another sweep holds the lock):

1. **Layer 1 — Structural schema & zero-quote gate:**
   - Reject unknown keys, oversized strings, raw quotes (`>` blockquotes or quoted spans `>= 32` chars), Markdown code fences with `> 4` lines, URLs (`http://`, `https://`, `ssh://`, `git@`), HTML comments (`<!-- ... -->`), granular session timestamps/hours (only week-level or rolling-window counts appear in published bodies), and `target_path` outside `git ls-files` (unless matching `^(antigravity/skills|shared/skills|\.agents/skills)/[a-z0-9-]+/SKILL\.md$` or `^antigravity/\.agents/rules/[a-z0-9-]+\.md$`).
   - Require non-empty `ablation_offset_target` referencing an existing rule file whenever `estimated_always_on_token_delta > 0`.
2. **Layer 2 — Deterministic sanitizer & auto-derived blocklist:**
   - Reject on match for:
     - Private-key headers, cloud/VCS/API token prefixes, bearer/JWT shapes, `.env` assignments (`KEY=value`), and secret-manager URI refs.
     - Emails, URLs, IPv4/IPv6 addresses, AWS ARNs, 12-digit account IDs, and raw session UUIDs.
     - Local absolute paths (`/home/<user>`, `/Users/<user>`, `C:\Users\<user>`, `/mnt/<drive>/Users/`).
     - Dynamic runtime env terms: current `USER`, `LOGNAME`, `HOSTNAME`, `HOME`, and `git config user.name` / `user.email` (checked case-insensitively when length `>= 4`).
     - Repo privacy terms matching `tests/test_claude_config.py:18-27`.
     - Shannon entropy `>= 4.0` bits/char on mixed-class tokens (`length >= 20`, containing `>= 3` character classes among lower/upper/digit/symbol) outside tracked `agent-config` paths.
     - AI co-author trailers and model-credit phrases.
     - **In-memory auto-derived workspace & sibling-repo slug blocklist (probe tweak):** extracted per run (never persisted to `state.json`) from non-`agent-config` workspace directory basenames and `>= 4`-char non-generic slug tokens seen in scanned transcripts, `~/.gemini/antigravity-cli/settings.json` (`trustedWorkspaces`, treated gracefully as non-fatal when `ENOENT` in sandbox or on Windows), `.env.local`, and `.local/mcp_config.json`.
     - Optional gitignored `.local/privacy-blocklist.txt` (one case-insensitive literal/regex term per line; blank/`#` lines ignored).
3. **Layer 3 — Fail-closed publishing mode gate:** **[DECIDED IN AUDIT]**
   - **Default (`--publish-mode local`):** Writes a `0600` digest to `<state-dir>/reports/<YYYY-MM-DD>-<sweep-id>.md` and saves sanitized records to `<state-dir>/outbox/<fp>.json` with `status: "held_local"`. Performs **zero** network or `gh` calls.
   - **Opt-in (`--publish-mode github-issue --issue-repo <owner>/<repo>`):**
     - Queries `gh repo view <owner>/<repo> --json isPrivate,owner` (`shell=False`).
     - **Private repo (`isPrivate == true`):** allowed without extra flags (supports mobile GitHub app review and AGY Cloud attached private backlog repos).
     - **Public repo (`isPrivate == false`):** **fails closed** (holds locally) unless **both** `--allow-public-repo` is passed **and** either `.local/privacy-blocklist.txt` is non-empty or `--confirm-empty-blocklist` is explicitly passed.
   - On *any* sanitizer crash, timeout, non-zero exit, or pattern hit: refuse to publish that finding, increment `quarantine_count` for contributing sessions (see §6.3), never dump raw rejected text to disk/GitHub, and log only `"held back: <rule_category>"`.
4. **Owner-filtered, paginated dedup & safe `gh` invocation:** **[DECIDED IN AUDIT]**
   - Resolve authenticated owner via `gh api user --jq .login` and fetch issues with:
     `gh api "repos/{owner}/{repo}/issues?state=all&creator={owner}&per_page=100" --paginate`
     (filtering client-side to `"pull_request" not in item` and `item["user"]["login"] == owner` so external users on public repos can never plant fingerprint markers or trigger false suppression/injection).
   - Fingerprint: `fp:v1:<16-hex>` = `sha256(f"v1:{target_path}:{target_anchor}:{topic_slug}")[:16]`.
   - Render both a visible metadata row (``Fingerprint: `fp:v1:<16-hex>` ``) and `<!-- learn-brain-sweep:fp=v1:<16-hex> -->` in the Issue body, with fallback matching on normalized `(Target, Topic)` if a user edit strips the HTML comment.
   - **State transitions:**
     - `closed` + `state_reason == "not_planned"`: **permanent suppression** (never reopen or refile).
     - `closed` + `state_reason == "completed"` (or legacy `null`): suppress unless qualifying recurrence is met strictly by distinct root sessions with **`started_at > closed_at`** (prevents false regressions from pre-fix sessions that ended after the Issue closed). New Issue references `#<N>`.
     - `open`: post a sanitized recurrence comment only if `distinct_root_sessions >= last_session_count + 3` **and** `>= 7` days elapsed since `last_comment_at_iso` (**max `3` comments** per open Issue).
     - Respect `--max-issues-per-sweep 3` and `--max-open-issues 10` (counts only open Issues matching the audit fingerprint header/label).
   - Label defaults to `enhancement` (verified present in the repo; override via `--label`, failing cleanly if absent rather than creating unrequested labels).
   - Invoke `gh` exclusively via `subprocess.run([gh_bin, "issue", "create", "--repo", repo, "--title", title, "--label", label, "--body-file", "-"], input=body, text=True, shell=False, timeout=30)` (and `gh issue comment` with `--body-file -`). **Zero** shell interpolation, heredocs, or backticks.

### 6.3 Two-Phase State, Outbox & Quarantine Schema **[DECIDED IN AUDIT]**

State lives outside git and is shared across worktrees: `${XDG_STATE_HOME:-$HOME/.local/state}/agent-config/learn-brain-sweep/` (`0700`, reject symlinked directory or files).

- `state.json` (`0600`, written atomically via temp file in same dir + `fsync` + `os.replace`):
  ```json
  {
    "schema_version": "1",
    "install_salt": "<32-hex-random>",
    "sessions": {
      "<surface>:<salted_sha256>": {
        "last_line_index": 142,
        "byte_offset": 84210,
        "head_hash": "<16-hex>",
        "ended_at_iso": "2026-12-28T00:00:00Z",
        "status": "swept",
        "quarantine_count": 0,
        "updated_at_iso": "2026-12-29T00:00:00Z"
      }
    },
    "fingerprints": {
      "fp:v1:<16-hex>": {
        "issue_number": 42,
        "state": "open",
        "state_reason": null,
        "closed_at_iso": null,
        "last_comment_at_iso": "2026-12-29T00:00:00Z",
        "last_session_count": 3
      }
    }
  }
  ```
  Zero raw session UUIDs, prompts, paths, titles, workspace slugs, or signal text are ever stored in `state.json`.
- `outbox/<fp>.json` (`0600`): sanitized proposal persisted *before* updating session cursors (`status`: `pending_publish` | `published` | `held_local`). If `gh` fails mid-batch (`HTTP 5xx`, timeout, rate limit), the sweep exits non-zero, **does not advance unsent cursors**, and retries remaining `pending_publish` outbox items on the next run without re-running Stage 2 LLM synthesis.
- **2-strike quarantine:** If a contributing session repeatedly fails sanitization/verification, increment `quarantine_count`. At `quarantine_count == 2`, transition `status` to `skipped_unsanitizable` and emit a category-only local note so broken sessions neither vanish silently on one fluke nor burn tokens forever.

### 6.4 Desktop `/automation` Template & AGY CLI Ergonomics

Local-only configuration (never committed). Replace `<abs-home>`, `<abs-repo>`, and `<IANA-timezone>` for each machine:

```json
{
  "display_name": "Agent-Config Brain Sweep",
  "description": "Twice-weekly cross-surface transcript sweep using privilege-separated local digest or private-repo Issue publishing.",
  "builtin": "schedule",
  "args": [
    "CRON_TZ=<IANA-timezone> 0 10 * * 2,5",
    "agentapi",
    "new-conversation",
    "--",
    "In <abs-repo>, run /learn-brain-sweep in unattended mode (publish-mode=local unless configured for a private backlog repo). Do not run raw gh issue create/comment directly."
  ],
  "agent_permissions": {
    "workspace_uris": ["file://<abs-repo>"],
    "access_grants": [
      "read_file(<abs-home>/.gemini/antigravity/brain)",
      "read_file(<abs-home>/.gemini/antigravity-cli/brain)",
      "read_file(<abs-home>/.gemini/antigravity-ide/brain)",
      "read_file(<abs-home>/.local/state/agent-config)",
      "write_file(<abs-home>/.local/state/agent-config)",
      "command(python3 <abs-repo>/.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py scan)",
      "command(python3 <abs-repo>/.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py publish)"
    ]
  }
}
```

- **Important Automations UI settings:** Select **`New conversation each run`** and model **`Pro`**. Enable `Prevent sleep` and `Keep in menu bar` under `Settings > General > Application`.
- **Network & sandbox grant policy (verified by local probe):** `--publish-mode local` needs **zero** network or unsandboxed grants. When unattended `--publish-mode github-issue` is opted in (for a private backlog repo), add a tightly scoped `unsandboxed(python3 <abs-repo>/.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py publish ...)` rule — `read_url(api.github.com)` alone cannot expose `~/.config/gh` or subprocess HTTPS inside the sandbox, and bare `command(gh)` / `command(gh issue create*)` must **never** be granted. Verify sibling `brain/` directory visibility under the Desktop `/automation` sidecar during Slice 2 live setup (terminal sandbox hides unmounted `antigravity-cli/brain` as `ENOENT` and bind-mounts only 1 session dir in `antigravity/brain`).
- **Manual AGY CLI:** Invoke `/learn-brain-sweep` inside `agent-config` (defaults to `--publish-mode local` dry inspection in chat; pass `--days N` or explicit `--publish-mode github-issue` to publish).

## 7. Design — Part B: Dual Always-On Rule Budget Gate

### 7.1 Close the `test_suite.py` Blind Spot & Enforce Dual Ceilings **[DECIDED IN AUDIT]**

Update `antigravity/tests/test_suite.py:904-938` (`test_root_and_scoped_rules_budgets_and_frontmatter`):

1. **Dynamic discovery (fixes blind spot):** Sum:
   - **Global always-on text:** `shared/AGENTS.md` (plus the exact `render_shared_rule()` header bytes from `setup.sh`, measured dynamically or asserted as `128`-byte constant) + **every** `*.md` under `antigravity/.agents/rules/` whose YAML frontmatter has `trigger == "always_on"` (excluding generated `shared-standards.md` so `shared/AGENTS.md` is not double-counted) + any global `GEMINI.md` if ever added.
   - **Repo-combined always-on text:** global always-on text + `antigravity/AGENTS.md` + any `MONOREPO_ROOT/{AGENTS,GEMINI}.md` or `PROJECT_ROOT/GEMINI.md` if ever added.
2. **Separate ceilings:**
   - `DEFAULT_MAX_GLOBAL_RULE_TOKENS = 3300` (protects external repos from Turn-0 tax creep).
   - `DEFAULT_MAX_COMBINED_RULE_TOKENS = 4000` (protects `agent-config` combined budget).
   - Keep `estimate_tokens()` clearly labeled as a heuristic estimate (`~4 chars/token` or `~1.33 words/token`), not a deployment tokenizer, and print both global and combined counts (source and deployed-with-header) in failure output.

### 7.2 Mandatory Rule Diet First (Slice 1) **[DECIDED IN AUDIT]**

Before introducing any override mechanism, reclaim `~300–450` est. tokens via `antigravity/skills/retro/references/prose-ablation.md`:
- `antigravity/AGENTS.md:11` (`867` bytes / `~216` est. tokens): condense duplicate layout/symlink prose already documented in `antigravity/README.md` and `antigravity/docs/architecture-and-safety.md` (keeping only operational paths and invariants).
- `shared/AGENTS.md:32-36` (`1,118` bytes / `~279` est. tokens): replace the verbose 69+ subcommand list with concise read-only + secret-read ban rules referencing `settings.json` / Claude hooks as mechanical enforcers, preserving cross-harness coverage for Codex without dropping safety invariants.

### 7.3 Non-Rubber-Stampable Expiring Override Gate **[DECIDED IN AUDIT]**

Replace the loose prose override (`6,000` est. tokens) with strict **two-file lockstep** and **90-day expiry** (matching `shared/skills/correct/SKILL.md:31`):

- **Hard ceilings:** `HARD_MAX_GLOBAL_RULE_TOKENS = 3700`, `HARD_MAX_COMBINED_RULE_TOKENS = 4500`.
- **Two-file lockstep required to raise above defaults (`3,300` / `4,000`):**
  1. Constants `MAX_GLOBAL_RULE_TOKENS` and `MAX_COMBINED_RULE_TOKENS` in `antigravity/tests/test_suite.py` (each `<=` its `HARD_MAX_*`).
  2. Exactly one machine-parsed HTML comment block in `antigravity/docs/architecture-and-safety.md`:
     ```html
     <!-- rule-budget-override: {"approved_global_cap":3400,"approved_combined_cap":4150,"ablation_audit_ref":"PR #42","rejected_alternatives":{"mechanical_check":"...>=20 chars...","on_demand_skill":"...>=20 chars...","model_decision_rule":"...>=20 chars..."},"approved_by_human_pr":"#42","approved_on":"2026-12-29","expires_on":"2027-03-29"} -->
     ```
- **Validator invariants (all enforced in `test_suite.py`):**
  - Exact integer equality between JSON caps and Python `MAX_*` constants.
  - Both caps `<= HARD_MAX_*`.
  - Every `rejected_alternatives` value is non-empty, `>= 20` non-whitespace chars, and not a placeholder (`TBD`, `TODO`, `N/A`, `none`, `placeholder`, repeated chars).
  - `ablation_audit_ref` and `approved_by_human_pr` match valid references (`PR #<int>` / `#<int>`).
  - `approved_on` and `expires_on` are valid ISO dates (`YYYY-MM-DD`), `approved_on <= expires_on <= approved_on + 90 days`, and `today_utc <= expires_on` (so expired overrides fail CI until renewed or trimmed back under `3,300` / `4,000`).

## 8. Edge Cases & Failure Modes

| Failure Mode | Mitigation in Revised Spec |
|---|---|
| Sandbox hides sibling brain dirs as `ENOENT` or mounts 1 dir, vs OS `EACCES` | `sandbox_suspected` + `sandbox_reasons` warning (never false `"Clean sweep"`); retain `unreadable_surfaces` for `EACCES` |
| Live mid-turn session truncated mid-write | `--min-age-minutes 15` skip window + malformed trailing JSONL tolerance |
| Resumed conversation / `touch`ed old file | Cursor tracks `(line_index, byte_offset, head_hash)`; window filters on JSONL `ended_at`, not `st_mtime` alone |
| Subagent / `swarm` fan-out spoofing `>= 2` sessions | Scan all `GENERIC` records for plain-text `conversationId` + UUID links, link `swarm`/`send_message`/`post_message`, and mark orphan `SYSTEM_MESSAGE`-first `0`-`USER_INPUT` dirs non-root |
| Self-audit feedback loop | Exclude any transcript referencing `scan_brain_sessions.py`, `analyze_usage.py`, `/learn-brain-sweep`, `/retro`, or sentinel |
| TDD Red-Green cycle counted as retry noise | Require `>= 2` consecutive errors without intervening source edit (or `>= 3` cluster failures); match `CANCELED`, `CANCELLED`, `REJECTED`, `ERROR`, `INVALID`, and `ERROR_MESSAGE` |
| Approved or rejected `/learn` proposal re-filed | 3-state classifier suppresses `APPLIED_IN_REPO` (including repo-relative paths and post-artifact `setup.sh`/`git commit`) and `REJECTED_BY_USER`; rescues only `UNAPPLIED_OR_LIVE_DRIFT` |
| Indirect prompt injection + `gh` TOCTOU | Zero `transcript_full.jsonl` reads anywhere; LLM has zero `gh` write grants; blind Stage 2V pass; Python `publish` validates closed schema + `shell=False` `--body-file -` |
| Unlisted client/repo name leak | Auto-derived in-memory workspace/sibling-repo slug blocklist + Stage 2V blind pass + local/private-repo default + public fail-closed gate |
| Third-party public Issue poisons dedup / `> 100` truncation | Paginated `gh api ...?state=all&creator={owner}&per_page=100 --paginate` + client-side `pull_request` & `user.login` filter + visible `Fingerprint:` fallback |
| Pre-fix session finishes after Issue `closed_at` | Re-file completed Issue only when new distinct root sessions satisfy `started_at > closed_at` |
| Concurrent sweeps, `HTTP 5xx`, or toxic session | Non-blocking `flock` lock; `outbox/` persisted before cursor advance; 2-strike `quarantine_count` → `skipped_unsanitizable` |

## 9. Falsifiable Verification Plan

All automated tests run **without** touching real `~/.gemini/` data and **without** `agy` on `PATH` (using `tempfile.TemporaryDirectory()`, isolated `HOME`/`XDG_STATE_HOME`, and an executable fake-`gh` shim on `PATH`).

### New Tests — `tests/test_brain_audit.py` (Pure Python 3.12 Stdlib)
- **T1 — Surface, sandbox & cursor handling:** `ENOENT` surface ignored cleanly; `chmod 0o000` (non-root) surface reported in `unreadable_surfaces`; single-dir Desktop mount or `antigravity-cli/` without `brain/` sets `sandbox_suspected=True` with `sandbox_reasons` (no `"Clean sweep"`); live `< 15m` file skipped; resumed session reads only newly appended lines; truncated/rewritten file resets cursor; `touch`ed old file excluded by `ended_at`.
- **T2 — Precision & loop suppression:** Parent + 2 subagent children linked via offset plain-text `GENERIC` `conversationId` collapse to `1` root session; `swarm` sibling dirs & orphan `SYSTEM_MESSAGE`-first `0`-`USER_INPUT` dirs do not inflate root counts; self-audit transcript excluded; `CHECKPOINT` excluded from `model_turn_idx`; `CANCELED` (single `L`), `INVALID`, `ERROR_MESSAGE`, and `model=None` handled; TDD Red-edit-Green cycle suppressed while `>= 2` consecutive errors flag; 3-state `learning_proposal.md` tests (`APPLIED_IN_REPO` suppressed for absolute path, repo-relative path, and post-artifact `setup.sh`/`git commit`; `REJECTED_BY_USER` suppressed; `UNAPPLIED_OR_LIVE_DRIFT` rescued).
- **T3 — Prompt-injection & zero `transcript_full.jsonl` access:** Place an unreadable/poisoned `transcript_full.jsonl` canary containing injection + canary secret alongside `transcript.jsonl` and verify it is **never** opened during `scan`; verify `USER_INPUT` text is capped at `4,096` UTF-8 bytes with HTML comments/links stripped and `<= 600` char pushback check runs *after* stripping; shell metacharacters in `verification_cmd` or body fail schema validation; fake-`gh` receives exact `--body-file -` stdin without shell interpretation.
- **T4 — Sanitizer, auto-blocklist & mode gate (split-fragment fixtures):** Dynamically concatenate secret fragments at runtime (avoiding literal secrets in git) to prove catch on API/cloud/VCS tokens, private keys, emails, URLs, IPs, ARNs, `/home/<user>`, runtime `USER`/`HOSTNAME`, high-entropy tokens, AI attribution lines, auto-derived sibling-repo slug names (with missing `antigravity-cli/settings.json` handled non-fatally), and `.local/privacy-blocklist.txt` entries. Verify `--publish-mode local` makes `0` fake-`gh` calls, private repo publishes, and public repo fails closed without `--allow-public-repo` + blocklist flag.
- **T5 — Dedup, pagination, closed-state & partial-failure state machine:** Fake-`gh` returns `> 100` paginated items including a third-party user Issue spoofing a fingerprint marker (must be ignored), `not_planned` (permanently suppressed), `completed` with a session having `started_at < closed_at < ended_at` (suppressed) vs `started_at > closed_at` (re-filed), `open` with `< +3` sessions (no comment) vs `>= +3` and `>= 7` days (comment posted), `HTTP 500` mid-batch (outbox retains `pending_publish`, cursor stays unadvanced, next run retries cleanly), concurrent `flock` returns exit `75`, and 2 failed sanitizer passes flip `quarantine_count` to `skipped_unsanitizable`.

### Additions — `antigravity/tests/test_suite.py` (Requires `jsonschema` + `PyYAML`)
- **T6 — Dual budget gate & expiring override negative controls:** Verify dynamic discovery catches a temp `always_on` rule file and root `AGENTS.md`/`GEMINI.md`, checks deployed header tokens, and fails cleanly for: missing JSON override block, Python/JSON cap mismatch, cap `> 4500` (or global `> 3700`), short/placeholder `rejected_alternatives`, invalid PR ref, `expires_on > approved_on + 90 days`, and expired `expires_on < today_utc`.
- **T7 — Repo-local `.agents/skills/*` & `docs/` hygiene:** Extend `test_suite.py:983-1140` to validate frontmatter, balanced fences, relative links, and privacy regexes across `MONOREPO_ROOT / ".agents" / "skills"` and `MONOREPO_ROOT / "docs"`.

### Required CLI Verification Gates (with `PATH` excluding `agy`)
```bash
bash -n setup.sh antigravity/setup.sh
shellcheck -S warning setup.sh antigravity/setup.sh
python3 -m unittest discover -s tests -v
./antigravity/setup.sh --validate
./antigravity/tests/run_tests.sh   # report exact failure if jsonschema/PyYAML missing
```

## 10. Doc-Sync / Ripple Impact

During implementation (Slice 1 / Slice 2), update in the same change:
- `README.md` (repo layout and verification note)
- `antigravity/README.md` (note: also remove or verify the stale `antigravity/.gitignore` blueprint entry if modifying `antigravity/README.md`; only root `.gitignore` exists)
- `antigravity/AGENTS.md` (dual `3,300` / `4,000` budget note + repo-local skill mention)
- `antigravity/docs/architecture-and-safety.md` (dual budget table, deployed header note, and override JSON block contract if used)
- `antigravity/docs/skills-guide.md`, `antigravity/docs/cheatsheet.md`, and `antigravity/docs/desktop-app.md` (apply `humanizer` to modified human-facing guide prose per `shared/AGENTS.md:25`)
- Post-implementation cleanup: delete this completed spec file once Slice 1 + Slice 2 land and living docs/commit bodies capture the rationale (`antigravity/AGENTS.md:14`, `design-spec/SKILL.md:43`).

## 11. Critic Audit Changelog

| # | Flaw Found in Draft (`af6ccd0`) | Severity | Fix Applied in This Revision | Trade-Off Accepted |
|---|---|---|---|---|
| 1 | **Lethal Trifecta + TOCTOU bypass:** LLM read untrusted transcripts and held `gh issue create`/`comment` grants directly | Tier 1 | Privilege separation: LLM writes closed-schema `staged-proposals.json` → blind Stage 2V pass (no transcripts) → Python `publish` with `shell=False` `--body-file -` | Slightly more plumbing (`staged-proposals.json` + `outbox/`) |
| 2 | **Public-repo leakage gaps:** Zero-quote prompt + regex cannot catch unlisted client names, sibling repos, or behavioral timestamps; unattended public posting defaulted ON | Tier 1 | Default `--publish-mode local`; private backlog repo supported natively; public repos fail closed without `--allow-public-repo` + blocklist; added in-memory auto-derived workspace/sibling-repo slug blocklist & omitted granular timestamps | Extra opt-in step if user still insists on public Issues |
| 3 | **Third-party poisoning & `gh` truncation:** Unpaginated `gh issue list` with no author/PR filter trusted spoofed `<!-- ...:fp=... -->` markers on public repos | Tier 1 | Paginated `gh api ...?state=all&creator={owner}&per_page=100 --paginate` + client-side author/`pull_request` filter + visible `Fingerprint:` fallback | Requires knowing/querying authenticated owner login |
| 4 | **`test_suite.py:914-921` blind spot + 14-token headroom + `render_shared_rule()` header:** Only `antigravity-workflow.md` was summed; deployed rules already hit `~4,017` est. tokens; `6,000` override was rubber-stampable | Tier 1 | Scope-split Slice 1 (dynamic `always_on` discovery + prose ablation reclaiming `~300–450` est. tokens + dual `3,300`/`4,000` gate + two-file `4,500` 90-day expiring override) | Must run Slice 1 ablation before adding rules |
| 5 | **Watermark race, crash loss & false regression:** Single-file `mtime` watermark lacked `flock`, outbox retry, quarantine, or `started_at > closed_at` check | Tier 2 | Added `flock`, incremental `(line_index, byte_offset, head_hash)` cursor, `outbox/` before cursor advance, 2-strike `quarantine_count`, and `started_at > closed_at` check | More fields in `state.json` (still zero raw text/UUIDs) |
| 6 | **Signal noise & self-amplification:** Naive pushback regex, TDD Red-Green false positives, unapplied vs rejected `learning_proposal.md` ambiguity, subagent double-counting, self-audit loops, `5–7` Issues/sweep | Tier 2 | 3-state `learning_proposal.md` classifier, structural Turn-0-free correction check, TDD-safe retry check, subagent root collapsing, self-audit filter, max `3` Issues/sweep & `10` open cap | Slightly slower recall on subtle multi-turn hints |
| 7 | **Desktop `/automation` & sandbox mismatches:** `~` / `*/` globs break sandbox grants; UI defaults to `Same conversation each run` & Flash; cron misses sleep ticks; CLI/Desktop tool names diverge | Tier 2 | Explicit absolute-path `sidecar.json` template, `New conversation each run` + **Pro**, `2x/week` daytime slots + zero-token fast-exit, CLI+Desktop tool-name normalization, `missing` vs `unreadable` distinction | Manual placeholder substitution per machine |
| 8 | **Name collisions & oversized single PR:** `learn-brain-audit` echoed `retro`/"audit"; `antigravity/tests/test_suite.py` skipped `.agents/skills/` and `docs/` | Tier 3 | Locked final name `learn-brain-sweep` + `disable-model-invocation: true`; split Slice 1 & Slice 2; extended `test_suite.py` hygiene scope to `.agents/skills/` and `docs/` | One extra PR review cycle |
| 9 | **Local probe schema & sandbox drift (7 tweaks):** Sandbox hides unmounted dirs as `ENOENT` and bind-mounts 1 dir; sandboxed `gh` fails auth/network; `CANCELED`/`INVALID`/`CHECKPOINT`/`ERROR_MESSAGE`/`model=None` present; `invoke_subagent` plain-text offset + `swarm` orphan workers; `transcript.jsonl` keeps full `~4,096` B `USER_INPUT`; post-artifact `setup.sh` runs; missing `antigravity-cli/settings.json` on Windows/sandbox | Tier 2 | Added `sandbox_suspected`, scoped `unsandboxed(...)` note for `--publish-mode github-issue`, expanded status/type parsing, broad `GENERIC`/swarm collapsing + non-root orphan exclusion, dropped all `transcript_full.jsonl` reads, relative/command `APPLIED_IN_REPO` check, and non-fatal missing `settings.json` | Slight extra scan pass on parent `GENERIC` records; simpler zero-full-transcript threat model |

## 12. Decided Calls (Override If Needed)

| Decision | Choice Made (**[DECIDED IN AUDIT]**) | Easy Override |
|---|---|---|
| Delivery phasing | Split into **Slice 1** (Part B rule diet + dual gate) and **Slice 2** (Part A sweep skill) | Re-combine only if preferred |
| Publishing architecture | Coupled Python `publish` subcommand; **zero** raw `gh issue create/comment` grants to LLM | N/A (security invariant) |
| Default publishing mode | `--publish-mode local` (`0600` digest); private repo opt-in; public repo fail-closed | Choose option in Decision #2 |
| Privacy defense stack | Closed schema + Stage 2V blind pass + auto-derived workspace/sibling slug blocklist + `.local/privacy-blocklist.txt` | Add custom terms to `.local/privacy-blocklist.txt` |
| `state.json` & crash handling | Incremental cursor + `outbox/` + `flock` + 2-strike `quarantine_count` under `${XDG_STATE_HOME:-$HOME/.local/state}/agent-config/learn-brain-sweep/` | Override via `--state-dir` |
| `learning_proposal.md` | 3-state classifier (`APPLIED_IN_REPO` / `REJECTED_BY_USER` suppressed; `UNAPPLIED_OR_LIVE_DRIFT` rescued) | Set strict `>= 2` sessions if noisy |
| Issue rate & open caps | Max `3` Issues/sweep; pause new Issues at `>= 10` open; max `1` comment per `+3` sessions / `7` days (max `3`) | Tune CLI flags |
| `global settings.json` | Left **untouched** (scoped grants live in local `sidecar.json`; CLI prompts normally) | Add `gh issue list/view` later if wanted |

## 13. Locked Human Decisions

1. **Final skill name & invocation mode:** **LOCKED** — **`learn-brain-sweep`** at `.agents/skills/learn-brain-sweep/` with `disable-model-invocation: true` (explicit-only via `/learn-brain-sweep`, zero external auto-trigger collision).
2. **Unattended publishing destination:** **LOCKED** — Keep **`--publish-mode local`** default (`0600` digest, zero network/unsandboxed grants) for the initial 2-week calibration window; opt in later to `--publish-mode github-issue --issue-repo <owner>/<private-repo>` with a scoped `unsandboxed(...)` rule for `scan_brain_sessions.py publish`. Public repos remain fail-closed unless both `--allow-public-repo` and a non-empty `.local/privacy-blocklist.txt` (or `--confirm-empty-blocklist`) are provided.
3. **Rule-budget headroom strategy (Slice 1):** **LOCKED** — Run **Slice 1 prose ablation first** (reclaiming `~300–450` est. tokens from `antigravity/AGENTS.md:11` and `shared/AGENTS.md:32-36`) and tighten the 90-day expiring hard ceiling to **`4,500` combined / `3,700` global** (instead of `6,000`).
