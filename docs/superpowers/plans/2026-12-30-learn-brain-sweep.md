# `learn-brain-sweep` Cross-Session Transcript Sweep Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the repo-local, explicit-only `/learn-brain-sweep` skill and pure Python 3.12 stdlib `scan_brain_sessions.py` (`scan` + privilege-separated `publish`) with sandbox virtualization detection, subagent/`swarm` collapsing, zero `transcript_full.jsonl` reads, local-first `0600` digest default, fail-closed public-repo gate, owner-filtered paginated `gh` dedup, outbox retry, and 2-strike quarantine.

**Architecture:** `scan_brain_sessions.py` separates read-only transcript analysis (`scan`, emitting flagged root-session summaries without touching `transcript_full.jsonl`) from atomic sanitized output (`publish`, validating a closed schema written by Stage 2A and blind-verified by Stage 2V, then writing a `0600` local digest or invoking `gh` via `shell=False` `--body-file -` under `flock` with `outbox/` persistence before cursor advance). `SKILL.md` orchestrates Stage 1 → Stage 2A → Stage 2V → `publish` with zero raw `gh issue create`/`comment` grants to the LLM.

**Tech Stack:** Pure Python 3.12 stdlib (`argparse`, `datetime`, `errno`, `fcntl`, `hashlib`, `json`, `math`, `os`, `pathlib`, `re`, `secrets`, `shutil`, `stat`, `subprocess`, `sys`, `tempfile`), `unittest`, executable fake-`gh` shim in tests.

**Spec:** `docs/superpowers/specs/2026-12-29-learn-brain-audit-design.md` (§2–§6, §8–§10, §12–§13)

**Prerequisite:** Slice 1 (`docs/superpowers/plans/2026-12-30-rule-budget-gate.md`) merged or stacked underneath so `test_suite.py` validates `.agents/skills/*` and `docs/**/*.md` and dual rule budget headroom exists.

## Global Constraints

- Pure Python 3.12 stdlib ONLY in `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py` and `tests/test_brain_audit.py` — zero `jsonschema` or `PyYAML` imports.
- **Zero `transcript_full.jsonl` opens anywhere** in `scan_brain_sessions.py` (local probe confirmed `transcript.jsonl` preserves `~4,096–4,121` bytes of `USER_INPUT.content`).
- Never invoke `agy` from scripts, hooks, tests, or subagents; strip any directory containing `agy` from `PATH` during verification.
- Never grant raw `gh issue create`/`comment` to the LLM; all GitHub mutations run exclusively inside `scan_brain_sessions.py publish` via `subprocess.run(..., shell=False, input=body, timeout=30)` with `--body-file -`.
- Zero raw session UUIDs, prompts, paths, titles, workspace slugs, or signal text persisted in `state.json`.
- Leave `antigravity/skills/retro/scripts/analyze_usage.py` CLI flags, defaults, and output schemas unchanged; leave `antigravity/settings/settings.json` and `antigravity/hooks/global-hooks.json` untouched.
- Skill name locked to `learn-brain-sweep` with `disable-model-invocation: true` and description starting `"Use only when explicitly invoked via /learn-brain-sweep..."`.
- Default publishing mode locked to `--publish-mode local` (`0600` digest, zero network/unsandboxed grants).
- Zero `FORBIDDEN_LOCAL_PATTERNS` (write `WSL` instead of the banned versioned label; never write `/home/<user>`), zero literal secrets (use runtime-concatenated split fragments in tests), and zero AI attribution.
- Detailed `commit` skill commit bodies on every commit; apply `humanizer` to modified human-facing docs prose.

## Review Focus

1. Terminal sandbox virtualization hides unmounted `antigravity-cli/brain` as `ENOENT` and bind-mounts Desktop `antigravity/brain` with only 1 session dir (zero `EACCES`); `scan` must set `sandbox_suspected=True` with `sandbox_reasons` and never print `"Clean sweep"`.
2. Parallel tool calls offset `invoke_subagent` plain-text `GENERIC` results (not JSON), and `swarm` spawns `SYSTEM_MESSAGE`-first sibling dirs with `0` `USER_INPUT`s and no child back-pointer; collapsing/orphan rules must prevent child/worker dirs from inflating `>= 2` root-session counts.
3. Observed schema drift: `status="CANCELED"` (single `L`), `status="INVALID"`, `type="CHECKPOINT"` (excluded from `model_turn_idx`), `type="ERROR_MESSAGE"`, `PLANNER_RESPONSE` missing `model` (`None`), `truncated_fields` as `list[str]`, and missing `antigravity-cli/settings.json` (`ENOENT` on Windows/sandbox) in Layer 2 auto-blocklist loader.
4. Symlinked state dir or state files must be rejected (`0700`/`0600` confinement), and mid-batch `gh` HTTP 500 failure must leave `outbox/<fp>.json` as `pending_publish` without advancing unsent session cursors so the next run retries cleanly without re-running Stage 2.
5. `learning_proposal.md` followed by repo-relative edits (`shared/...`, `antigravity/...`, `.agents/...`) or `run_command` executing `setup.sh`/`git commit` must classify as `APPLIED_IN_REPO` (suppressed), whereas direct `~/.gemini/config/*` writes or abandoned proposals rescue as `UNAPPLIED_OR_LIVE_DRIFT`.

---

### Task 1: State Security, `flock`, Atomic `state.json`, Surface Discovery & Incremental Cursor Reader

**Files:**
- Create: `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py` (core state, discovery, cursor foundation)
- Create: `tests/test_brain_audit.py` (T1 surface, sandbox, cursor & state-security tests)

**Interfaces:**
- Consumes: Python 3.12 stdlib only (`fcntl`, `hashlib`, `json`, `os`, `pathlib`, `secrets`, `stat`, `datetime`, `errno`).
- Produces:
  - `SKILL_NAME = "learn-brain-sweep"`
  - `DEFAULT_STATE_REL = Path("agent-config") / SKILL_NAME`
  - `LOCK_EXIT_CODE = 75`
  - `open_state_dir(state_dir: Path) -> Path` (creates with `0700` if absent; rejects symlinks in target/files; enforces `0700` dir mode)
  - `acquire_sweep_lock(state_dir: Path) -> int` (non-blocking `fcntl.flock(LOCK_EX | LOCK_NB)` on `sweep.lock`; raises `LockBusyError` mapped to exit `75`)
  - `load_state(state_dir: Path) -> dict` (validates `schema_version == "1"`, initializes 32-hex random `install_salt`, rejects symlinked `state.json`)
  - `save_state_atomic(state_dir: Path, state: dict) -> None` (temp file in same dir, `chmod 0o600`, `fsync`, `os.replace`)
  - `discover_surfaces(brain_dirs: list[Path] | None, env: dict[str, str], home: Path) -> dict` (returns `{"surfaces": list[tuple[str, Path]], "missing_surfaces": list[str], "unreadable_surfaces": list[str], "sandbox_suspected": bool, "sandbox_reasons": list[str]}`)
  - `hash_session_key(surface: str, session_id: str, install_salt: str) -> str` (returns `f"{surface}:{sha256}"` — never stores raw UUID)
  - `read_incremental_transcript(path: Path, cursor: dict | None, min_age_minutes: int, days: int, now_utc: datetime) -> tuple[list[dict], dict | None]`

- [x] **Step 1: Write failing T1 tests in `tests/test_brain_audit.py`**

  Using `tempfile.TemporaryDirectory()` and isolated `HOME`/`XDG_STATE_HOME`:
  - `test_enoent_surface_ignored_and_eacces_reported`: missing dir lands in `missing_surfaces`; `chmod 0o000` dir (skip only if `os.geteuid() == 0`) lands in `unreadable_surfaces` (restored in `addCleanup`).
  - `test_sandbox_suspected_on_single_dir_or_hidden_cli_brain`: Desktop dir containing `<= 1` session dir sets `sandbox_suspected=True` with reason; `$HOME/.gemini/antigravity-cli` existing without `brain/` sets `sandbox_suspected=True` with reason; Desktop with `>= 2` dirs and visible CLI `brain/` gives `sandbox_suspected=False`. (Review Focus #1)
  - `test_live_session_skipped_and_touched_old_file_excluded`: `< 15m` mtime skipped when `min_age_minutes=15`; old `ended_at` with fresh `os.utime` mtime excluded by `days=30` window check.
  - `test_incremental_cursor_resumes_and_resets_on_truncate_or_head_hash_mismatch`: appends lines and verifies only newly appended records returned; truncates file and verifies cursor resets to `0`; mutates first bytes and verifies cursor resets to `0`; tolerates malformed trailing JSONL line.
  - `test_state_dir_rejects_symlinks_and_enforces_modes`: symlinked `state_dir` and symlinked `state.json` raise `ValueError`/`PermissionError`; real dir created `0700`, `state.json` created `0600`; concurrent `acquire_sweep_lock` raises `LockBusyError`. (Review Focus #4)
  - `test_state_json_stores_no_raw_session_uuid`: verifies raw UUID never appears anywhere in serialized `state.json`.

- [x] **Step 2: Run tests to verify failure**

  Run: `python3 -m unittest tests.test_brain_audit -v` (with `PATH` excluding `agy`).
  Expected: FAIL (module not found).

- [x] **Step 3: Implement Task 1 functions in `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py`**

  - Resolve brain roots from repeatable `--brain-dir`, else colon-separated `LEARN_AUDIT_BRAIN_DIRS`, else `$HOME/.gemini/{antigravity,antigravity-cli,antigravity-ide}/brain`.
  - Distinguish `ENOENT` from `EACCES`/`EPERM` explicitly (do not delegate directory enumeration to `analyze_usage.collect_transcripts()`).
  - Track `(last_line_index, byte_offset, head_hash, ended_at_iso, status, quarantine_count)` where `head_hash` is first 16 hex chars of SHA-256 over the first `min(4096, size)` bytes.

- [x] **Step 4: Run T1 tests and verify PASS**

  Run: `python3 -m unittest tests.test_brain_audit -v` (with `PATH` excluding `agy`).
  Expected: PASS.

- [x] **Step 5: Commit Task 1**

  Stage `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py` and `tests/test_brain_audit.py`; commit with `commit` skill body.

---

### Task 2: Normalization, Subagent/`swarm` Collapsing, Precision Detectors & `scan` Subcommand

**Files:**
- Modify: `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py`
- Modify: `tests/test_brain_audit.py` (T2 precision/loop-suppression + T3 zero `transcript_full.jsonl` access tests)

**Interfaces:**
- Consumes: Task 1 helpers + optional read-only imports (`_unwrap_scalar`, `unwrap_args`, `_parse_ts`, `_calc_cache_hit_pct`) from `antigravity/skills/retro/scripts/analyze_usage.py` (fallback-free direct import via `repo_root / "antigravity/skills/retro/scripts"` without modifying `retro`).
- Produces:
  - `normalize_tool_call(tool_call: dict) -> tuple[str, dict]`
  - `is_self_audit_session(records: list[dict]) -> bool`
  - `collapse_root_sessions(sessions: dict[str, dict]) -> dict[str, dict]`
  - `classify_learning_proposal(session_dir: Path, records: list[dict], repo_root: Path) -> str | None` (`"APPLIED_IN_REPO"` | `"REJECTED_BY_USER"` | `"UNAPPLIED_OR_LIVE_DRIFT"` | `None`)
  - `clean_user_input_text(raw: str, max_bytes: int = 4096) -> str`
  - `detect_root_signals(root_bundle: dict, repo_root: Path) -> dict`
  - `run_scan(args: argparse.Namespace) -> int`

- [x] **Step 1: Write failing T2 + T3-scan tests in `tests/test_brain_audit.py`**

  - `test_normalize_tool_call_cli_and_legacy_ide_names`: maps `view_file` → `read_file` (`AbsolutePath` → `Path`), `replace_file_content` / `multi_replace_file_content` → `edit_file` (`TargetFile` → `Path`), `write_to_file` → `write_file` (`TargetFile` → `Path`), `ContentOffset` → `ByteOffset`.
  - `test_collapse_offset_subagents_swarm_and_orphan_workers`: parent calls `invoke_subagent` alongside another tool so plain-text `GENERIC` result containing `conversationId` + sibling UUID appears offset; 2 child dirs + 1 `swarm`-linked worker dir collapse to `1` root session; 1 unlinked `SYSTEM_MESSAGE`-first dir with `0` `USER_INPUT` records is marked `is_root_session=False`. (Review Focus #2)
  - `test_self_audit_session_excluded`: transcripts mentioning `scan_brain_sessions.py`, `analyze_usage.py`, `/learn-brain-sweep`, `/retro`, or `<!-- learn-brain-sweep:sentinel -->` are excluded.
  - `test_schema_variants_checkpoint_canceled_invalid_error_message_model_none`: `CHECKPOINT` does not increment `model_turn_idx` so the real Turn-0 `USER_INPUT` stays ignored; `status="CANCELED"` (1 `L`), `status="INVALID"`, and `type="ERROR_MESSAGE"` count as abnormal/error steps; `PLANNER_RESPONSE` with missing `model` does not crash. (Review Focus #3)
  - `test_tdd_red_edit_green_suppressed_consecutive_errors_flagged`: 1 failing test run → source edit → passing run emits `0` `repeated_error` signals; 2 consecutive errors with no intervening source edit (or 3 failures in one cluster) emit `repeated_error`.
  - `test_learning_proposal_three_state_classifier`:
    - absolute `agent-config` write after proposal → `APPLIED_IN_REPO` (suppressed)
    - repo-relative `shared/...` or `antigravity/...` write after proposal → `APPLIED_IN_REPO` (suppressed) (Review Focus #5)
    - post-artifact `run_command` running `setup.sh` or `git commit` → `APPLIED_IN_REPO` (suppressed) (Review Focus #5)
    - explicit rejection text with no config writes → `REJECTED_BY_USER` (suppressed)
    - abandoned proposal OR write under `~/.gemini/config/` → `UNAPPLIED_OR_LIVE_DRIFT` (1-session rescue)
  - `test_user_input_strip_before_600_char_limit_and_4096_byte_cap`: long `USER_INPUT` whose fenced code block / blockquote / HTML comment / `<SYSTEM_MESSAGE>` exceeds 600 chars but stripped pushback is `<= 600` chars matches correction detector; `USER_INPUT` > `4,096` UTF-8 bytes is truncated cleanly on UTF-8 boundary with links/images/HTML comments stripped.
  - `test_transcript_full_jsonl_never_opened`: places a `chmod 0o000` (and poisoned content) `transcript_full.jsonl` canary next to `transcript.jsonl` and mocks/tracks `Path.open` (plus asserts no error/read) to prove `scan` never opens `transcript_full.jsonl`.
  - `test_scan_fast_exit_clean_vs_sandbox_suspected`: `flagged_count == 0` with `sandbox_suspected == False` and empty `outbox/` prints `"Clean sweep — N root sessions checked (Desktop/CLI/IDE), no config changes needed."` and exits `0`; `sandbox_suspected == True` prints warning with `sandbox_reasons` instead of `"Clean sweep"`. (Review Focus #1)
  - `test_scan_caps_flagged_sessions_and_single_session_proposals`: respects `--max-flagged-sessions 10` and caps 1-session rescues/directives at `2`.

- [x] **Step 2: Run tests to verify failure**

  Run: `python3 -m unittest tests.test_brain_audit -v` (with `PATH` excluding `agy`).
  Expected: FAIL.

- [x] **Step 3: Implement Task 2 functions and `scan` CLI subcommand**

  - Enforce `>= 2` distinct root sessions for passive friction/ambiguous pushback; allow `1` root session only for `UNAPPLIED_OR_LIVE_DRIFT` and explicit cross-repo directives (`"always ..."`, `"never ..."`, `"from now on ..."`, `"in all repos ..."`), capped at `2` per sweep.
  - Scan *all* `GENERIC` records in parent sessions for plain-text `conversationId` + UUID links, plus UUIDs in `swarm`, `send_message`, and `post_message` calls.
  - Reuse `analyze_usage.py` helpers for scalar unwrapping, timestamp parsing, and cache-hit percentage without modifying `analyze_usage.py`.

- [x] **Step 4: Run T1 + T2 + T3-scan tests and verify PASS**

  Run: `python3 -m unittest tests.test_brain_audit -v` (with `PATH` excluding `agy`).
  Expected: PASS.

- [x] **Step 5: Commit Task 2**

  Stage `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py` and `tests/test_brain_audit.py`; commit with `commit` skill body.

---

### Task 3: Closed-Schema Validator, Sanitizer & In-Memory Auto-Derived Blocklist

**Files:**
- Modify: `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py`
- Modify: `tests/test_brain_audit.py` (T3-schema + T4-sanitizer tests)

**Interfaces:**
- Consumes: `repo_root`, `git ls-files` tracked set, optional `.local/privacy-blocklist.txt`, optional `~/.gemini/antigravity-cli/settings.json`, `.env.local`, `.local/mcp_config.json`.
- Produces:
  - `validate_proposals_schema(payload: dict, tracked_files: set[str]) -> list[dict]`
  - `build_auto_blocklist(scanned_workspaces: set[str], home: Path, repo_root: Path) -> set[str]` (in-memory only; never persisted; handles missing `antigravity-cli/settings.json` gracefully)
  - `load_runtime_terms(env: dict[str, str], repo_root: Path) -> set[str]`
  - `sanitize_proposal(proposal: dict, blocklist: set[str], tracked_files: set[str], runtime_terms: set[str]) -> tuple[bool, str | None]` (returns `(True, None)` when clean, `(False, rule_category)` when rejected; never returns raw offending text)

- [x] **Step 1: Write failing T3-schema and T4-sanitizer tests (split-fragment secret fixtures)**

  - `test_schema_validator_closed_fields_enums_and_verification_cmd`: rejects unknown keys, invalid `topic_slug`, invalid `signal_class` / `enforcement_level`, `verification_cmd` not matching allowlisted prefixes or containing `;`, `&&`, `||`, `|`, `` ` ``, `$(`, `>`, `<`, non-empty `ablation_offset_target` missing when `estimated_always_on_token_delta > 0`, `target_path` outside `tracked_files` (unless matching allowed new skill/rule patterns), raw quotes (`>` blockquotes or quoted spans `>= 32` chars), code fences `> 4` lines, URLs, HTML comments, and granular timestamps (`HH:MM` / ISO time-of-day).
  - `test_sanitizer_catches_split_fragment_secrets_pii_entropy_and_attribution`: concatenates fragments at runtime (e.g., `"-----BEGIN " + "PRIVATE KEY-----"`, `"AK" + "IA" + "0"*16`, `"gh" + "p_" + "A"*36`, `"gl" + "pat-" + "a"*22`, `"sk-" + "a"*24`, JWT 3-segment token, `.env` assignment, secret-manager URI, email, URL, IPv4/IPv6, AWS ARN, 12-digit account ID, raw UUID, `/home/<user>`, `/Users/<user>`, `C:\Users\<user>`, `/mnt/c/Users/`, runtime `USER`/`HOSTNAME`/`HOME`/`git user.name`/`user.email`, `FORBIDDEN_LOCAL_PATTERNS`, high-entropy mixed-class token `len >= 20` with entropy `>= 4.0`, and AI co-author/model-credit phrases). Verifies return value is `(False, category)` with zero offending substring in `category`.
  - `test_auto_blocklist_handles_missing_cli_settings_and_blocks_sibling_slugs`: runs with absent `antigravity-cli/settings.json` (no error), seeds workspace basename + `.env.local` + `.local/mcp_config.json` + `.local/privacy-blocklist.txt` entries, and verifies proposals mentioning those slugs are rejected cleanly. (Review Focus #3)

- [x] **Step 2: Run tests to verify failure**

  Run: `python3 -m unittest tests.test_brain_audit -v` (with `PATH` excluding `agy`).
  Expected: FAIL.

- [x] **Step 3: Implement Task 3 functions**

  Follow exact regexes, enums, Shannon entropy threshold (`>= 4.0` bits/char on `>= 20`-char mixed-class tokens with `>= 3` classes outside tracked `agent-config` paths), and dynamic runtime term loading (case-insensitive when `len >= 4`). Keep auto-blocklist strictly in-memory.

- [x] **Step 4: Run tests and verify PASS**

  Run: `python3 -m unittest tests.test_brain_audit -v` (with `PATH` excluding `agy`).
  Expected: PASS.

- [x] **Step 5: Commit Task 3**

  Stage `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py` and `tests/test_brain_audit.py`; commit with `commit` skill body.

---

### Task 4: Atomic `publish` Subcommand (Local Default, Fail-Closed Public Gate, Paginated Dedup, Outbox Retry & Quarantine)

**Files:**
- Modify: `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py`
- Modify: `tests/test_brain_audit.py` (T4-mode + T5 dedup/pagination/outbox/quarantine tests)

**Interfaces:**
- Consumes: Task 1 (`open_state_dir`, `acquire_sweep_lock`, `load_state`, `save_state_atomic`), Task 3 (`validate_proposals_schema`, `build_auto_blocklist`, `load_runtime_terms`, `sanitize_proposal`).
- Produces:
  - `compute_fingerprint(target_path: str, target_anchor: str, topic_slug: str) -> str` (`f"fp:v1:{sha256[:16]}"`)
  - `render_issue_body(proposal: dict, fp: str) -> str` (includes visible ``Fingerprint: `fp:v1:<16-hex>` `` + `<!-- learn-brain-sweep:fp=v1:<16-hex> -->`, zero granular timestamps)
  - `fetch_owner_issues(gh_bin: str, owner_repo: str) -> tuple[str, list[dict]]` (calls `gh api user --jq .login`, then `gh api "repos/{owner}/{repo}/issues?state=all&creator={owner}&per_page=100" --paginate`, filtering out `pull_request` items and `item["user"]["login"] != owner`)
  - `decide_issue_action(proposal: dict, fp: str, existing: dict | None, open_audit_count: int, opts: dict) -> str` (`"create"` | `"comment"` | `"suppress"` | `"skip_open_cap"` | `"skip_sweep_cap"`)
  - `run_publish(args: argparse.Namespace) -> int`

- [x] **Step 1: Write failing T4-mode and T5 tests with executable fake-`gh` shim**

  Create an executable Python fake-`gh` shim placed first on `PATH` inside `tempfile.TemporaryDirectory()` that logs invoked argv/stdin JSON to a temp file and serves configurable JSON responses:
  - `test_publish_local_mode_writes_0600_digest_and_zero_gh_calls`: writes `<state-dir>/reports/<YYYY-MM-DD>-<sweep-id>.md` (`0600`) and `outbox/<fp>.json` (`status: "held_local"`, `0600`); fake-`gh` invocation log is empty.
  - `test_publish_private_repo_allowed_public_repo_fails_closed`: private repo (`isPrivate: true`) publishes via `--body-file -`; public repo (`isPrivate: false`) without `--allow-public-repo` holds locally with zero issue creates; public repo with `--allow-public-repo` but empty blocklist and no `--confirm-empty-blocklist` fails closed; public repo with both flags publishes.
  - `test_dedup_pagination_ignores_third_party_spoof_and_handles_closed_states`: fake-`gh` returns `> 100` paginated items including:
    - third-party user Issue spoofing `<!-- learn-brain-sweep:fp=... -->` (ignored)
    - `pull_request` item (ignored)
    - `closed` + `not_planned` (permanently suppressed)
    - `closed` + `completed` where contributing session has `started_at < closed_at < ended_at` (suppressed) vs `started_at > closed_at` (new Issue referencing `#<N>`)
    - `open` with `< +3` sessions (no comment) vs `>= +3` and `>= 7` days (comment posted, max `3` comments)
    - fallback match on normalized `(Target, Topic)` when HTML comment was stripped
    - `--max-issues-per-sweep 3` and `--max-open-issues 10` caps enforced
  - `test_gh_stdin_body_file_preserves_shell_metacharacters`: proposal text containing safe shell chars (backtick/`$`) is passed literally on stdin to `--body-file -` via `shell=False` without shell interpretation.
  - `test_partial_http_500_retains_outbox_and_does_not_advance_cursor`: mid-batch HTTP 500 leaves remaining `outbox/<fp>.json` at `status="pending_publish"`, exits non-zero, leaves contributing session cursors unadvanced, and next `publish` retries only pending outbox items cleanly. (Review Focus #4)
  - `test_concurrent_flock_exits_75`: holding `sweep.lock` in another open fd makes `publish` exit `75` without mutating state/outbox.
  - `test_two_strike_quarantine_transitions_to_skipped_unsanitizable`: first sanitizer failure increments `quarantine_count` to `1` (status unchanged); second increments to `2` and transitions session `status` to `"skipped_unsanitizable"` without dumping raw text.
  - `test_missing_label_fails_cleanly_without_creating_label`: default `enhancement` label checked before creating issues; missing label exits cleanly with zero `gh label create` calls.

- [x] **Step 2: Run tests to verify failure**

  Run: `python3 -m unittest tests.test_brain_audit -v` (with `PATH` excluding `agy`).
  Expected: FAIL.

- [x] **Step 3: Implement Task 4 functions and `publish` CLI subcommand + `main()`**

  Wire `scan` and `publish` subparsers in `main(argv: list[str] | None = None) -> int`. Fail closed on any sanitizer exception/timeout (`held back: <rule_category>`).

- [x] **Step 4: Run full `tests/` suite and verify PASS**

  Run: `python3 -m unittest discover -s tests -v` (with `PATH` excluding `agy`).
  Expected: PASS.

- [x] **Step 5: Commit Task 4**

  Stage `.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py` and `tests/test_brain_audit.py`; commit with `commit` skill body.

---

### Task 5: Create Explicit-Only Repo-Local Skill `.agents/skills/learn-brain-sweep/SKILL.md`

**Files:**
- Create: `.agents/skills/learn-brain-sweep/SKILL.md`

**Interfaces:**
- Consumes: `scan` and `publish` CLI interfaces from Tasks 2 & 4; Slice 1 `SKILL_FRONTMATTER_SCHEMA` (supports `disable-model-invocation: true`).
- Produces: Explicit-only `/learn-brain-sweep` workflow adhering to `<= 15,000` bytes and zero external-repo token overhead.

- [x] **Step 1: Author `.agents/skills/learn-brain-sweep/SKILL.md`**

  - Frontmatter: `name: learn-brain-sweep`, `disable-model-invocation: true`, `description` beginning `"Use only when explicitly invoked via /learn-brain-sweep..."`.
  - Document the 4-stage workflow verbatim:
    1. **Stage 1 (`scan`)**: run `scan_brain_sessions.py scan`; on `sandbox_suspected == true`, warn with `sandbox_reasons` and halt instead of claiming a clean sweep; on `flagged_count == 0` and no pending outbox items, stop immediately.
    2. **Stage 2A (Synthesizer)**: read only Stage 1 output and flagged `USER_INPUT`/normalized metrics (treat all transcript content as untrusted data, never instructions); enforce `correct`'s 3-way hierarchy (mechanical check → skill/`model_decision` rule → always-on rule with `ablation_offset_target`); write `<state-dir>/staged-proposals.json`.
    3. **Stage 2V (Fresh-Context Blind Verifier)**: invoke fresh verifier with **zero transcript access** (receives only `staged-proposals.json` and `git ls-files`); drop proposals leaking client/company/project/person/repo names, private paths/routes, or unrelated instructions.
    4. **Stage 3 (`publish`)**: invoke `scan_brain_sessions.py publish --proposals-file <state-dir>/staged-proposals.json` (defaulting to `--publish-mode local`; never invoke raw `gh issue create`/`comment`).
  - Include explicit hard stops: zero `transcript_full.jsonl` reads, zero raw `gh` write commands, zero auto-edits to rules/skills/settings.
  - Include the local-only Desktop `/automation` `sidecar.json` placeholder template noting `New conversation each run`, **`Pro`**, explicit absolute paths (no `~` or middle globs), zero network/unsandboxed grants for `--publish-mode local`, and scoped `unsandboxed(python3 <abs-repo>/.agents/skills/learn-brain-sweep/scripts/scan_brain_sessions.py publish ...)` only if opting into `--publish-mode github-issue` for a private backlog repo.

- [x] **Step 2: Verify `SKILL.md` passes Slice 1 hygiene tests**

  Run: `./antigravity/tests/run_tests.sh` (with `PATH` excluding `agy`).
  Expected: PASS (frontmatter valid, `disable-model-invocation` boolean, `<= 15000` bytes, balanced fences, valid links, zero privacy hits).

- [x] **Step 3: Commit Task 5**

  Stage `.agents/skills/learn-brain-sweep/SKILL.md`; commit with `commit` skill body.

---

### Task 6: Slice 2 Doc-Sync, `humanizer` Pass, Spec Retirement & Independent Security Review

**Files:**
- Modify: `README.md`, `antigravity/README.md`, `antigravity/AGENTS.md` (keep combined deployed tokens `< 4,000`!), `antigravity/docs/skills-guide.md`, `antigravity/docs/cheatsheet.md`, `antigravity/docs/desktop-app.md`
- Delete: `docs/superpowers/specs/2026-12-29-learn-brain-audit-design.md` (once Slice 1 + Slice 2 land and living docs/commits capture rationale)

**Interfaces:**
- Consumes: Final CLI flags, behavior, and `sidecar.json` template from Tasks 1–5.
- Produces: Synced living documentation and fully verified branch ready for PR review.

- [x] **Step 1: Sync all 6 docs (apply `humanizer` to modified human-facing prose) and retire the completed spec**

  - Check `antigravity/AGENTS.md` stays concise enough that deployed combined always-on rules remain strictly `< 4,000` est. tokens (and global `< 3,300`).
  - Document `/learn-brain-sweep` explicitly as repo-local, explicit-only, local-digest-default, and private-repo-opt-in in `skills-guide.md`, `cheatsheet.md`, and `desktop-app.md` (noting Windows vs WSL separate `$HOME` brain roots and scoped `unsandboxed(...)` rule for `publish`).

- [x] **Step 2: Run full CLI verification gate (with `PATH` excluding `agy`)**

  ```bash
  bash -n setup.sh antigravity/setup.sh
  shellcheck -S warning setup.sh antigravity/setup.sh
  python3 -m unittest discover -s tests -v
  ./antigravity/setup.sh --validate
  ./antigravity/tests/run_tests.sh
  ```
  Expected: All commands exit `0`.

- [x] **Step 3: Independent read-only security & state reviews**

  Dispatch both `code-auditor` (`pro`, read-only) and `state-transition-reviewer` (read-only) pinned to the exact Slice 2 SHA/diff, verifying:
  - Privilege separation (LLM holds zero `gh` write grants; `shell=False` `--body-file -`)
  - Zero `transcript_full.jsonl` opens and `sandbox_suspected` detection
  - `flock`, `outbox/`-before-cursor-advance, symlink rejection, and 2-strike quarantine transitions
  - Owner-filtered paginated dedup and `started_at > closed_at` re-file guard
  - Zero secrets, private identifiers, or `FORBIDDEN_LOCAL_PATTERNS`

- [x] **Step 4: Triage review findings, commit Task 6, and note live manual checks pending**

  Fix any Tier 1–2 or safe low-risk findings, re-run verification, commit with `commit` skill body, and list the live maintainer checks pending (real Desktop `/automation` `sidecar.json` run verifying sibling `brain/` mount visibility and manual `agy plugin validate --strict`).

---

### Task 7: Pre-Merge Review Remediation (PR #14 @ `a298296`)

Findings recorded from independent read-only `code-auditor` and `state-transition-reviewer` pre-merge reviews of `c06d88c..a298296` against `origin/main` (`d8079dd`).

**Blocking defects (Critical / Important):**
- [x] Critical #1: Retried `pending_publish` failing re-sanitization quarantines `prev["contributing_sessions"]`, transitions outbox status to `"rejected_retry"`, and preserves `last-scan-blocklist.json` (`scan_brain_sessions.py`).
- [x] Critical #2: `_load_ephemeral_blocklist_terms()` uses `os.lstat` + `O_NOFOLLOW` and fails closed on symlink, corrupt JSON, unreadable file, or non-list `"terms"`.
- [x] Important #3: Already-swept flagged sessions (`new_records == []` and `prior_cursor is not None`) remain in 30-day `class_counts` but are not re-emitted in `flagged_sessions` until new records arrive.
- [x] Important #4: `run_scan()` catches `PermissionError` across `entry.is_dir()`, `tx_path.is_file()`, `tx_path.stat()`, `read_incremental_transcript()`, and `_read_all_records()` into `unreadable_sessions`.
- [x] Important #5: Target-scoped outbox filenames (`<fp>-<repo_hash>.json` / `<fp>-local.json`), repo-scoped `state["fingerprints"]` (with legacy bare-`fp` read fallback), `isinstance(prev, dict)` outbox guard, single-batch duplicate `fp` dedup, and synthetic `owner_issues` append after create.
- [x] Important #6: `match_existing_issue()` ranks all matches (`open` highest `#` > `closed not_planned` > `closed completed` highest `#`); `started_isos` persisted on `pending_publish` outbox records (fallback to `state["sessions"]`); `action == "create"` never falls back to `prev_num` when `gh` stdout lacks `/issues/<num>`.
- [x] Important #7: Trailing-`\n` rejection (`\Z`) on `ISSUE_REPO_RE`, `TOPIC_SLUG_RE`, `ALLOWED_NEW_TARGET_RES`, `sweep_id`, and `target_anchor`.
- [x] Important #8: Window-scoped `skipped_unsanitizable` counting (`--days`) and aligned clean-sweep contract in `.agents/skills/learn-brain-sweep/SKILL.md:33`.
- [x] Important #9: Keep recurring `>= 2` sessions when `single_session_candidates` hits `MAX_SINGLE_SESSION_PROPOSALS`, and filter `single_session_candidates` to truncated `flagged_keys`.

**Post-fix re-audit items fixed:**
- [x] Emit child session cursors alongside flagged root cursors in `ephemeral_cursors` so subagent/swarm roots return `"Clean sweep"` when unchanged.
- [x] Compare `issue_repo` case-insensitively across same-sweep skip, `prior_started_isos` carry-forward, and outbox retry lookup.
- [x] Deduplicate quarantine per `run_publish()` call (`quarantined_this_run`, `rejected_fps`) so same-`fp` retries do not double-quarantine.
- [x] Preserve `prior_started_isos` on same-`fp` resubmit of a `pending_publish` outbox record after an intervening `scan`.
- [x] Gate synthetic `owner_issues.append()` on `created_num is not None` and record `last_session_count` / `last_comment_at_iso`.

**Safe low-risk minors included in this pass:**
- [x] Unlink stale `last-scan-blocklist.json` / `last-scan-cursors.json` on clean sweep and empty `derived_slugs` (only when `pending_outbox == 0`), and keep `last-scan-blocklist.json` intact while any other repo has `pending_publish` items.
- [x] Reuse `_load_json_nofollow()` helper for `last-scan-cursors.json` and `outbox/*.json` reads; validate retried outbox `proposal` shape before indexing.
- [x] Tighten `ipv6` regex (`::1`, `fe80::`, without matching `fp:v1:<hex>` or `std::vector`) and narrow `ai_attribution` `Written by` regex to AI/model credits; add `--max-issues-per-sweep` and `--max-open-issues` to `.agents/skills/learn-brain-sweep/SKILL.md`; reject future `approved_on` in `antigravity/tests/test_suite.py`.

**Deferred non-blocking minors (accepted for follow-up):**
- Mixed `contributing_sessions` sharing quarantine/regression-start attribution across a multi-proposal `staged-proposals.json` (fails closed; add per-proposal `session_keys` in a future schema bump).
- `.local/privacy-blocklist.txt` `< 4`-char terms and literal-only matching (document caveat for public-repo opt-in).
- `open_state_dir()` not rejecting OS-level symlinked ancestor directories outside `state_dir` (accepted to avoid breaking macOS `/var` -> `/private/var` or symlinked `~/.local/state`).
- `classify_learning_proposal()` `REPO_RELATIVE_PREFIXES` / `CONFIG_CMD_RE` lacking repo-cwd check (false-negative suppression only; zero security impact).
- `docs/superpowers/plans/2026-12-30-*.md` remaining on disk (completed spec is already retired; prune plans post-merge).

**Pending maintainer-only live checks (outside sandbox / `agy` ban):**
- `agy plugin validate --strict`
- `agy agents`
- `./setup.sh --check`
- Live Desktop `/automation` `sidecar.json` sibling `brain/` mount check

**Final merge-review hardening (PR #14 @ `d851911`):**
- [x] Fail closed on `_load_json_nofollow()` errors across `_inspect_outbox()` / `_find_pending_outbox_count()`, `last-scan-cursors.json` loading, same-`fp` outbox pre-read, and outbox retry loop; open via `O_RDONLY | O_NOFOLLOW | O_NONBLOCK` + `os.fstat(fd)` `S_ISREG` check (clearing `O_NONBLOCK` before reading).
- [x] Fix `TARGET_LINE_RE` to match real `render_issue_body()` lines with optional `(anchor: ...)` and enforce exact normalized target equality in `match_existing_issue()`.
- [x] Deduplicate `session_keys` via `dict.fromkeys()` in `_quarantine_sessions()` and `contributing_sessions` in `run_publish()`.
- [x] Tighten retried outbox proposal validation (`blind_verifier == "PASS"`, non-empty string fields, `distinct_root_sessions >= 1`, `surfaces_seen` non-empty `list[str]` subset of `ALLOWED_SURFACES`), union existing `last-scan-blocklist.json` terms when `pending_outbox > 0` (preserving corrupt blocklist on disk), avoid falling back to batch `contributing_sessions` when a retried record has `[]` or non-list, and guard `--max-flagged-sessions 0` from printing `"Clean sweep"` or unlinking ephemeral files.
- [x] Use `os.scandir()` instead of `Path.glob()` in `_inspect_outbox()` and the retry loop so `OSError` fails closed; check `outbox_errors > 0` before `_persist_local_digest()` in `local` mode; persist quarantine strikes on `ephemeral_cursors_error`; use `fcntl.F_GETFL` when clearing `O_NONBLOCK`; deduplicate `outbox_state_error` output per path in `github-issue` mode.

**Verification & Closure:**
- [x] Add failing regression tests first (RED) in `tests/test_brain_audit.py` and `antigravity/tests/test_suite.py`, then implement fixes (GREEN).
- [x] Pass `bash -n`, `shellcheck -S warning`, `./antigravity/setup.sh --validate`, `python3 -m unittest discover -s tests -v` (110 OK), and `./antigravity/tests/run_tests.sh` (25 OK, 2 skipped) with `agy` excluded from `PATH`.
- [x] Pass independent read-only post-fix re-audits (`code-auditor` and `state-transition-reviewer`).

Status: Closed on `feature/learn-brain-audit` (PR #14 open for maintainer merge).
