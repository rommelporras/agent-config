# Rule Diet & Dual Always-On Budget Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reclaim `~300–450` est. tokens from always-on rule prose, close the `test_suite.py` dynamic `always_on` discovery blind spot, enforce dual deployed-header ceilings (`3,300` global / `4,000` combined) with a lockstep 90-day expiring override (`3,700` / `4,500` hard cap), and extend hygiene checks to root `.agents/skills/*` and `docs/**/*.md`.

**Architecture:** Extract pure budget-discovery, `setup.sh` rendered-header, and expiring override validation helpers inside `antigravity/tests/test_suite.py`, prove the new gate fails on the pre-ablation `~4,017` combined deployed baseline, then perform a zero-regression prose-ablation pass on `antigravity/AGENTS.md:11` and `shared/AGENTS.md:32-36` before extending `.agents/skills/*` and `docs/` hygiene coverage and syncing documentation.

**Tech Stack:** Python 3.12, `unittest`, `jsonschema`, `PyYAML`, Bash (`setup.sh` / `shellcheck`).

**Spec:** `docs/superpowers/specs/2026-12-29-learn-brain-audit-design.md` (§1, §7, §9 T6–T7, §10, §13 #3)

## Global Constraints

- Never invoke `agy` from scripts, hooks, tests, or subagents; strip any directory containing `agy` from `PATH` during verification.
- Preserve `"Quality, Testing & Implementation Invariants"` in `shared/AGENTS.md` and `"**Aggregate Rules Budget"` + `"heuristic estimate"` in `antigravity/docs/architecture-and-safety.md`.
- Preserve read-only IaC/cloud (`terraform`, `helm`, `kubectl`, `aws`) and AWS secret-read bans (`secretsmanager get-secret-value`, `ssm get-parameter*`, `ecr get-login-password`) in `shared/AGENTS.md` for cross-harness coverage (Codex/Claude/AGY).
- Zero `FORBIDDEN_LOCAL_PATTERNS` (`tests/test_claude_config.py:18-27`, including no banned Windows-subsystem version label — write `WSL` — and no `/home/<user>` paths), zero secrets, and zero AI attribution in code, commits, or docs.
- Apply the `humanizer` skill only to new or modified prose in human-facing Markdown docs (`README.md`, `antigravity/README.md`, `antigravity/docs/*`).
- Use detailed `commit` skill commit bodies (`why` / `what` / verification), never `caveman-commit` one-liners; work on a dedicated `feature/rule-budget-gate` branch (or agreed PR slice branch), never directly on `main`.
- Keep `antigravity/settings/settings.json` and `antigravity/hooks/global-hooks.json` untouched.

## Review Focus

1. An extra `antigravity/.agents/rules/<extra>.md` with `trigger: always_on` must be summed dynamically into both global and combined totals; `trigger: model_decision`, `glob`, and `manual` rules must be excluded; generated `shared-standards.md` must not be double-counted.
2. Root `AGENTS.md`, root `GEMINI.md`, or `antigravity/GEMINI.md` added later must be summed dynamically into the combined always-on total.
3. Drift between `setup.sh:render_shared_rule()` header bytes (`128` bytes) and deployed-header token accounting in `test_suite.py` must be caught by extracting the header dynamically from `setup.sh`.
4. Rubber-stamped, duplicate, mismatched, over-hard-cap (`> 3,700` global / `> 4,500` combined), `> 90`-day, or expired `rule-budget-override` JSON comments in `antigravity/docs/architecture-and-safety.md` must fail validation.
5. Invalid frontmatter, `> 15,000`-byte `SKILL.md`, unbalanced code fences, broken relative links, or privacy leaks inside root `.agents/skills/*` or root `docs/**/*.md` must fail `test_suite.py`.

---

### Task 1: Dual Always-On Discovery, Deployed-Header Sync & Expiring Override Validator Helpers

**Files:**
- Modify: `antigravity/tests/test_suite.py:20-26` (constants) and add helper functions + `TestRuleBudgetOverrideContract` near `TestRulesAgentsSkillsAndDocsHygiene` (`:901`).

**Interfaces:**
- Consumes: `estimate_tokens(text: str) -> int`, `parse_frontmatter(content: str) -> Tuple[Optional[Dict[str, Any]], str]`, `MONOREPO_ROOT`, `PROJECT_ROOT`, `setup.sh:render_shared_rule()`.
- Produces:
  - Constants: `DEFAULT_MAX_GLOBAL_RULE_TOKENS = 3300`, `DEFAULT_MAX_COMBINED_RULE_TOKENS = 4000`, `HARD_MAX_GLOBAL_RULE_TOKENS = 3700`, `HARD_MAX_COMBINED_RULE_TOKENS = 4500`, `MAX_GLOBAL_RULE_TOKENS = 3300`, `MAX_COMBINED_RULE_TOKENS = 4000`, `MAX_OVERRIDE_DAYS = 90`.
  - `extract_rendered_shared_header(setup_sh_path: Path) -> str`
  - `collect_always_on_rule_texts(monorepo_root: Path, project_root: Path) -> Tuple[str, str]` (returns `(global_text, combined_text)`, including rendered shared header once)
  - `validate_rule_budget_override(architecture_text: str, global_cap: int, combined_cap: int, today_utc: datetime.date) -> None` (raises `AssertionError` on any violation; returns `None` when caps are at/below defaults or override JSON is valid)

- [ ] **Step 1: Write failing isolated unit tests in `TestRuleBudgetOverrideContract`**

  Add tests using `tempfile.TemporaryDirectory()` covering Review Focus #1–#4:
  - `test_dynamic_discovery_includes_extra_always_on_and_root_files`: seeds `shared/AGENTS.md`, `antigravity/AGENTS.md`, `antigravity/.agents/rules/antigravity-workflow.md`, `shared-standards.md` (must NOT double-count), `extra-always.md` (`trigger: always_on`, MUST be counted in both global and combined), `extra-decision.md` (`trigger: model_decision`, excluded), root `AGENTS.md`, root `GEMINI.md`, and `antigravity/GEMINI.md` (all three in combined only). Asserts exact marker inclusion/exclusion and non-double-counting of `shared/AGENTS.md`.
  - `test_extract_rendered_shared_header_matches_setup_sh`: calls `extract_rendered_shared_header(MONOREPO_ROOT / "setup.sh")` and asserts it starts with `"---\ntrigger: always_on\n---"`, contains `"GENERATED FILE"`, ends with `"\n\n"`, and equals `128` UTF-8 bytes (drift sentinel).
  - `test_override_validator_accepts_default_caps_without_comment`: `(3300, 4000)` passes with no HTML comment.
  - `test_override_validator_accepts_valid_90_day_lockstep_override`: valid JSON with `approved_global_cap: 3400`, `approved_combined_cap: 4150`, `ablation_audit_ref: "PR #42"`, `approved_by_human_pr: "#42"`, 3 non-placeholder `>= 20`-char `rejected_alternatives` (`mechanical_check`, `on_demand_skill`, `model_decision_rule`), `approved_on: "2026-12-29"`, `expires_on: "2027-03-29"`, and `today_utc = datetime.date(2027, 1, 15)` passes.
  - `test_override_validator_rejects_all_invalid_cases`: subtests asserting `AssertionError` for:
    1. missing JSON comment when `combined_cap > 4000` (or `global_cap > 3300`)
    2. duplicate `<!-- rule-budget-override: ... -->` comments
    3. Python/JSON cap mismatch (`global_cap != approved_global_cap` or `combined_cap != approved_combined_cap`)
    4. cap above hard ceiling (`global_cap == 3701` or `combined_cap == 4501`)
    5. short (`< 20` non-whitespace chars) or placeholder (`"TBD"`, `"TODO"`, `"N/A"`, `"none"`, `"placeholder"`, repeated single char `"a" * 25`) value in any `rejected_alternatives` key
    6. invalid `ablation_audit_ref` or `approved_by_human_pr` (fails `^(?:PR\s+)?#\d+$`)
    7. `expires_on > approved_on + timedelta(days=90)` or `expires_on < approved_on`
    8. expired override (`today_utc > expires_on`)

- [ ] **Step 2: Run the new test class and verify it fails**

  Run: `python3 -m unittest antigravity.tests.test_suite.TestRuleBudgetOverrideContract -v` (with `PATH` excluding `agy`).
  Expected: FAIL (`NameError` / missing helpers).

- [ ] **Step 3: Implement constants and the 3 helper functions in `antigravity/tests/test_suite.py`**

  - `extract_rendered_shared_header` parses the heredoc body inside `render_shared_rule()` in `setup.sh` between `cat << 'EOF'` and `EOF` (preserving the trailing blank line emitted before `cat "${SHARED_AGENTS}"`).
  - `collect_always_on_rule_texts` reads `shared/AGENTS.md` + header into `global_parts`, scans `project_root / ".agents" / "rules"` (`*.md`, skipping `shared-standards.md`) adding every file whose parsed frontmatter has `trigger == "always_on"` into `global_parts`, adds `project_root / "GEMINI.md"` if present to `global_parts`, then builds `combined_parts` from `global_parts` plus `project_root / "AGENTS.md"` and any existing `monorepo_root / "AGENTS.md"` or `monorepo_root / "GEMINI.md"`.
  - `validate_rule_budget_override` checks `global_cap <= HARD_MAX_GLOBAL_RULE_TOKENS` and `combined_cap <= HARD_MAX_COMBINED_RULE_TOKENS` unconditionally, returns early when both are `<=` defaults, otherwise parses exactly one `<!-- rule-budget-override: ({...}) -->` block via `json.loads` and enforces all 8 invariants from Review Focus #4 using `datetime.date.fromisoformat`.

- [ ] **Step 4: Run `TestRuleBudgetOverrideContract` and verify all tests pass**

  Run: `python3 -m unittest antigravity.tests.test_suite.TestRuleBudgetOverrideContract -v` (with `PATH` excluding `agy`).
  Expected: PASS.

- [ ] **Step 5: Commit Task 1**

  Stage `antigravity/tests/test_suite.py` and commit using the `commit` skill (`why` / `what` / verification body).

---

### Task 2: Wire Live Dual Deployed-Header Gate & Run Zero-Regression Prose Ablation

**Files:**
- Modify: `antigravity/tests/test_suite.py:904-938` (`test_root_and_scoped_rules_budgets_and_frontmatter`)
- Modify: `antigravity/AGENTS.md:11` (condense duplicate layout/symlink prose)
- Modify: `shared/AGENTS.md:32-36` (condense verbose cloud/IaC subcommand enumeration while keeping read-only + secret-read ban invariants)

**Interfaces:**
- Consumes: `collect_always_on_rule_texts`, `validate_rule_budget_override`, `MAX_GLOBAL_RULE_TOKENS`, `MAX_COMBINED_RULE_TOKENS`, `estimate_tokens`.
- Produces: Live dual deployed-header budget enforcement and `>= 300` est. tokens of reclaimed headroom (source and deployed totals safely below `3,300` global / `4,000` combined).

- [ ] **Step 1: Wire `test_root_and_scoped_rules_budgets_and_frontmatter` to the dual deployed-header gate**

  Keep existing frontmatter and `<= MAX_RULE_FILE_BYTES` checks, preserve `shared/AGENTS.md` checks (`<= 150` lines, no frontmatter, `"Quality, Testing & Implementation Invariants"` present), call `validate_rule_budget_override(architecture_text, MAX_GLOBAL_RULE_TOKENS, MAX_COMBINED_RULE_TOKENS, datetime.datetime.now(datetime.timezone.utc).date())`, call `global_text, combined_text = collect_always_on_rule_texts(MONOREPO_ROOT, PROJECT_ROOT)`, and assert:
  - `estimate_tokens(global_text) < MAX_GLOBAL_RULE_TOKENS`
  - `estimate_tokens(combined_text) < MAX_COMBINED_RULE_TOKENS`
  - Failure messages print both global and combined source + deployed heuristic estimates.

- [ ] **Step 2: Run the updated test and verify it fails on the pre-ablation baseline**

  Run: `./antigravity/tests/run_tests.sh` (with `PATH` excluding `agy`).
  Expected: FAIL on `combined_text` deployed estimate (`~4,017 >= 4,000`).

- [ ] **Step 3: Perform zero-regression prose ablation following `antigravity/skills/retro/references/prose-ablation.md`**

  - In `antigravity/AGENTS.md:11` (`867` bytes → target `~300–350` bytes): remove duplicated per-file symlink/skill-count enumeration already documented in `antigravity/README.md` and `antigravity/docs/architecture-and-safety.md`; retain operational entrypoints (`../setup.sh`, `.local/harnesses.env`, `antigravity/setup.sh --materialize-only|--plugins`, `SessionStart` mode labels, `.agents/rules/` + generated `shared-standards.md`).
  - In `shared/AGENTS.md:32-36` (`1,118` bytes → target `~350–450` bytes): replace the 69+ subcommand list with concise read-only invariants referencing `antigravity/settings/settings.json` and `claude/hooks/*` as mechanical enforcers, explicitly retaining read-only-only verbs and secret-read bans (`secretsmanager get-secret-value`, `ssm get-parameter*`, `ecr get-login-password`) for Terraform, Helm, `kubectl`, and AWS CLI so Codex remains covered.
  - Record exact byte and est.-token deltas (before vs after) for both files.

- [ ] **Step 4: Run full repo test suites to verify zero regressions and reclaimed headroom**

  Run (with `PATH` excluding `agy`):
  `python3 -m unittest discover -s tests -v && ./antigravity/tests/run_tests.sh`
  Expected: PASS with deployed estimates `<= 3,050` global and `<= 3,750` combined (`>= 300` est. tokens reclaimed).

- [ ] **Step 5: Commit Task 2**

  Stage `antigravity/tests/test_suite.py`, `antigravity/AGENTS.md`, `shared/AGENTS.md`; commit with `commit` skill including before/after byte and est.-token counts in the commit body.

---

### Task 3: Extend `test_suite.py` Hygiene Coverage to Root `.agents/skills/*` and `docs/**/*.md`

**Files:**
- Modify: `antigravity/tests/test_suite.py:130-150` (`SKILL_FRONTMATTER_SCHEMA` optional `disable-model-invocation: boolean`) and `:983-1140` (`test_custom_agent_and_skill_frontmatter_and_contracts`, `test_markdown_links_fences_and_public_privacy`)

**Interfaces:**
- Consumes: `MONOREPO_ROOT`, `SKILL_FRONTMATTER_SCHEMA`, `parse_frontmatter`, `extract_markdown_links`.
- Produces: Reusable helper `validate_skill_and_doc_hygiene(monorepo_root: Path, skill_dirs: list[Path], doc_files: list[Path]) -> None` (or minimal inline extension + negative fixture test) enforcing frontmatter, optional boolean `disable-model-invocation`, `<= 15000` bytes, balanced code fences, valid relative links, and privacy regexes across `MONOREPO_ROOT / ".agents" / "skills"` and `MONOREPO_ROOT / "docs"`.

- [ ] **Step 1: Write failing negative fixture tests covering Review Focus #5**

  Add tests asserting that:
  - A temp `.agents/skills/bad-skill/SKILL.md` with invalid `disable-model-invocation: "yes"` (non-boolean) or missing `description` fails validation.
  - A temp `.agents/skills/oversized/SKILL.md` `> 15000` bytes fails validation.
  - A temp `docs/broken.md` with an unbalanced code fence, broken relative link, or secret pattern fails validation.

- [ ] **Step 2: Run the new tests and verify they fail**

  Run: `python3 -m unittest antigravity.tests.test_suite.TestRulesAgentsSkillsAndDocsHygiene -v` (with `PATH` excluding `agy`).
  Expected: FAIL.

- [ ] **Step 3: Extend `SKILL_FRONTMATTER_SCHEMA`, `test_custom_agent_and_skill_frontmatter_and_contracts`, and `test_markdown_links_fences_and_public_privacy`**

  - Add `"disable-model-invocation": {"type": "boolean"}` to `SKILL_FRONTMATTER_SCHEMA` properties.
  - Include `(MONOREPO_ROOT / ".agents" / "skills").glob("*/SKILL.md")` in skill frontmatter/size checks (asserting `name == skill_dir.name`, without hardcoding future skill names so Slice 2's `learn-brain-sweep` passes automatically once added — currently validates existing `ship`).
  - Include `(MONOREPO_ROOT / ".agents" / "skills").glob("*/SKILL.md")`, `(MONOREPO_ROOT / ".agents" / "skills").glob("*/references/*.md")`, and `(MONOREPO_ROOT / "docs").rglob("*.md")` in `md_files`, and include `git ls-files --cached --others --exclude-standard -- .agents/skills docs` in `scan_targets` for the privacy/secret/username/hostname scan.
  - Note: verify existing `docs/superpowers/specs/2026-12-29-learn-brain-audit-design.md` and plans contain zero secret patterns, zero broken links, and balanced fences.

- [ ] **Step 4: Run `antigravity/tests/run_tests.sh` and verify PASS**

  Run: `./antigravity/tests/run_tests.sh` (with `PATH` excluding `agy`).
  Expected: PASS.

- [ ] **Step 5: Commit Task 3**

  Stage `antigravity/tests/test_suite.py`; commit with `commit` skill body.

---

### Task 4: Slice 1 Doc-Sync, `humanizer` Pass & Full Verification Gate

**Files:**
- Modify: `antigravity/docs/architecture-and-safety.md` (document dual `3,300` global / `4,000` combined deployed-header budget, `setup.sh` rendered header, and 90-day expiring `3,700` / `4,500` override contract while preserving `**Aggregate Rules Budget` + `heuristic estimate`)
- Modify: `antigravity/AGENTS.md` (update `< 4,000` rule-limit bullet to note dual `< 3,300` global / `< 4,000` combined deployed-header budgets)
- Modify: `antigravity/README.md` (remove stale `antigravity/.gitignore` blueprint entry at line 102; note dual budget gate and `humanizer` on modified prose)
- Modify: `README.md` (brief verification/budget note synced with `antigravity/README.md`)

**Interfaces:**
- Consumes: Final reclaimed byte/token totals from Task 2 and override JSON contract from Task 1.
- Produces: Synced docs passing `test_documented_budget_and_browser_environment`, `test_markdown_links_fences_and_public_privacy`, and full CLI verification.

- [ ] **Step 1: Update the 4 documentation files**

  Apply `humanizer` skill rules to all new or modified human-facing prose in `README.md`, `antigravity/README.md`, and `antigravity/docs/architecture-and-safety.md`. Do NOT commit an active `<!-- rule-budget-override: ... -->` comment unless actually over default caps (post-ablation totals must sit below defaults).

- [ ] **Step 2: Run full Slice 1 verification gate (with `PATH` excluding `agy`)**

  ```bash
  bash -n setup.sh antigravity/setup.sh
  shellcheck -S warning setup.sh antigravity/setup.sh
  python3 -m unittest discover -s tests -v
  ./antigravity/setup.sh --validate
  ./antigravity/tests/run_tests.sh
  ```
  Expected: All commands exit `0` with zero failures.

- [ ] **Step 3: Run read-only `code-auditor` review on the Slice 1 diff**

  Dispatch `code-auditor` (`pro`, read-only) pinned to the exact Slice 1 diff, checking preserved safety invariants in `shared/AGENTS.md`, drift detection in `extract_rendered_shared_header`, and all 8 negative override cases. Triage and fix any Tier 1–2 or safe low-risk findings before concluding.

- [ ] **Step 4: Commit Task 4 and prepare reviewer/PR handoff**

  Stage modified docs, commit with `commit` skill body, and verify `git diff --stat` and `git status -sb`.
