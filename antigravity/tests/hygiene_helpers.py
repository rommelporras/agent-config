"""Pure helper functions for rule-budget, skill-frontmatter, Markdown, and privacy checks."""

import datetime
import getpass
import json
import os
import re
import socket
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from schemas import (
    ALLOWED_OVERRIDE_KEYS,
    DEFAULT_MAX_COMBINED_RULE_TOKENS,
    DEFAULT_MAX_GLOBAL_RULE_TOKENS,
    HARD_MAX_COMBINED_RULE_TOKENS,
    HARD_MAX_GLOBAL_RULE_TOKENS,
    ISO_DATE_RE,
    MAX_OVERRIDE_DAYS,
    OVERRIDE_COMMENT_RE,
    PLACEHOLDER_VALUES,
    PR_REF_RE,
    REQUIRED_REJECTED_ALTERNATIVES,
    SKILL_FRONTMATTER_SCHEMA,
)

_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:[A-Z0-9_-]+ )?PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b"),
    re.compile(r"\bglpat-[0-9a-zA-Z\-_]{20,}\b"),
)


def parse_frontmatter(content: str) -> tuple[dict[str, Any] | None, str]:
    """Parse YAML frontmatter delimited by `---` at the start of a Markdown file."""
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", content, re.DOTALL)
    if not match:
        return None, content
    data = yaml.safe_load(match.group(1))
    return (data, match.group(2)) if isinstance(data, dict) else (None, content)


def estimate_tokens(text: str) -> int:
    """Estimate token count via a conservative heuristic (~4 chars/token or ~1.33 words/token; not a deployment tokenizer)."""
    return max(len(text) // 4, int(len(text.split()) * 1.33))


def extract_rendered_shared_header(setup_sh_path: Path) -> str:
    """Extract the exact generated header emitted by `render_shared_rule()` in root `setup.sh`."""
    script_text = setup_sh_path.read_text(encoding="utf-8")
    match = re.search(
        r"render_shared_rule\(\)\s*\{\s*cat\s+<<\s+'EOF'\n(.*?)\nEOF\n",
        script_text,
        re.DOTALL,
    )
    if not match:
        raise AssertionError(f"Could not locate render_shared_rule() heredoc in {setup_sh_path}")
    return match.group(1) + "\n"


def collect_always_on_rule_texts(monorepo_root: Path, project_root: Path) -> tuple[str, str]:
    """Collect deployed global and repo-combined always-on rule text, counting shared standards once."""
    shared_header = extract_rendered_shared_header(monorepo_root / "setup.sh")
    shared_agents_text = (monorepo_root / "shared" / "AGENTS.md").read_text(encoding="utf-8")
    global_parts: list[str] = [shared_header + shared_agents_text]

    rules_dir = project_root / ".agents" / "rules"
    if rules_dir.is_dir():
        for rule_file in sorted(rules_dir.glob("*.md")):
            # Skip generated copy so shared/AGENTS.md is never double-counted.
            if rule_file.name == "shared-standards.md":
                continue
            rule_text = rule_file.read_text(encoding="utf-8")
            frontmatter, _ = parse_frontmatter(rule_text)
            if isinstance(frontmatter, dict) and frontmatter.get("trigger") == "always_on":
                global_parts.append(rule_text)

    combined_parts: list[str] = list(global_parts)
    for local_rule in (
        project_root / "AGENTS.md",
        project_root / "GEMINI.md",
        monorepo_root / "AGENTS.md",
        monorepo_root / "GEMINI.md",
    ):
        if local_rule.is_file():
            combined_parts.append(local_rule.read_text(encoding="utf-8"))

    global_text = "\n".join(part + "\n" if not part.endswith("\n") else part for part in global_parts)
    combined_text = "\n".join(part + "\n" if not part.endswith("\n") else part for part in combined_parts)
    return global_text, combined_text


def _parse_override_payload(architecture_text: str) -> dict[str, Any]:
    """Extract, JSON-decode, and check allowed keys for the single rule-budget-override comment."""
    matches = OVERRIDE_COMMENT_RE.findall(architecture_text)
    if len(matches) != 1:
        raise AssertionError(
            f"Expected exactly 1 rule-budget-override comment when exceeding default caps, found {len(matches)}"
        )
    try:
        payload = json.loads(matches[0])
    except json.JSONDecodeError as exc:
        raise AssertionError(f"Invalid JSON in rule-budget-override comment: {exc}") from exc
    if not isinstance(payload, dict):
        raise AssertionError("rule-budget-override payload must be a JSON object")
    unknown_keys = sorted(set(payload.keys()) - ALLOWED_OVERRIDE_KEYS)
    if unknown_keys:
        raise AssertionError(f"Unknown keys in rule-budget-override payload: {unknown_keys}")
    return payload


def _validate_override_caps_and_refs(payload: dict[str, Any], global_cap: int, combined_cap: int) -> None:
    """Ensure override caps match lockstep constants and PR reference fields are well-formed."""
    approved_global = payload.get("approved_global_cap")
    approved_combined = payload.get("approved_combined_cap")
    if isinstance(approved_global, bool) or not isinstance(approved_global, int) or approved_global != global_cap:
        raise AssertionError(f"approved_global_cap ({approved_global!r}) does not match {global_cap}")
    if isinstance(approved_combined, bool) or not isinstance(approved_combined, int) or approved_combined != combined_cap:
        raise AssertionError(f"approved_combined_cap ({approved_combined!r}) does not match {combined_cap}")
    for ref_key in ("ablation_audit_ref", "approved_by_human_pr"):
        ref_val = payload.get(ref_key)
        if not isinstance(ref_val, str) or not PR_REF_RE.match(ref_val.strip()):
            raise AssertionError(f"Invalid {ref_key}: {ref_val!r} (expected 'PR #<int>' or '#<int>')")


def _validate_rejected_alternatives(rejected: Any) -> None:
    """Ensure every required rejected alternative is substantive and non-placeholder."""
    if not isinstance(rejected, dict):
        raise AssertionError("rejected_alternatives must be an object")
    for alt_key in REQUIRED_REJECTED_ALTERNATIVES:
        alt_val = rejected.get(alt_key)
        if not isinstance(alt_val, str):
            raise AssertionError(f"Missing rejected_alternatives.{alt_key}")
        stripped = alt_val.strip()
        compact = "".join(stripped.split())
        words = set(re.findall(r"[a-z0-9/]+", stripped.lower()))
        if (
            stripped.lower() in PLACEHOLDER_VALUES
            or not words
            or words.issubset(PLACEHOLDER_VALUES)
            or len(compact) < 20
            or len(set(compact.lower())) < 3
        ):
            raise AssertionError(
                f"rejected_alternatives.{alt_key} must be a substantive non-placeholder explanation (>= 20 chars)"
            )


def _validate_override_dates(payload: dict[str, Any], today_utc: datetime.date) -> None:
    """Enforce ISO-8601 format, non-future approval, chronological order, and 90-day expiry."""
    parsed_dates: dict[str, datetime.date] = {}
    for date_key in ("approved_on", "expires_on"):
        raw_date = payload.get(date_key)
        if not isinstance(raw_date, str) or not ISO_DATE_RE.match(raw_date):
            raise AssertionError(f"Invalid ISO date {date_key}: {raw_date!r} (expected YYYY-MM-DD)")
        try:
            parsed_dates[date_key] = datetime.date.fromisoformat(raw_date)
        except ValueError as exc:
            raise AssertionError(f"Invalid ISO date in rule-budget-override: {exc}") from exc
    approved_on = parsed_dates["approved_on"]
    expires_on = parsed_dates["expires_on"]
    if expires_on < approved_on:
        raise AssertionError(f"expires_on ({expires_on}) precedes approved_on ({approved_on})")
    if expires_on > approved_on + datetime.timedelta(days=MAX_OVERRIDE_DAYS):
        raise AssertionError(
            f"expires_on ({expires_on}) exceeds {MAX_OVERRIDE_DAYS}-day limit from {approved_on}"
        )
    if approved_on > today_utc:
        raise AssertionError(f"approved_on ({approved_on}) is in the future (today UTC: {today_utc})")
    if today_utc > expires_on:
        raise AssertionError(f"rule-budget-override expired on {expires_on} (today UTC: {today_utc})")


def validate_rule_budget_override(
    architecture_text: str,
    global_cap: int,
    combined_cap: int,
    today_utc: datetime.date,
) -> None:
    """Enforce hard ceilings and two-file 90-day lockstep override approval for rule budgets."""
    if global_cap > HARD_MAX_GLOBAL_RULE_TOKENS:
        raise AssertionError(
            f"Global rule cap {global_cap} exceeds hard ceiling {HARD_MAX_GLOBAL_RULE_TOKENS}"
        )
    if combined_cap > HARD_MAX_COMBINED_RULE_TOKENS:
        raise AssertionError(
            f"Combined rule cap {combined_cap} exceeds hard ceiling {HARD_MAX_COMBINED_RULE_TOKENS}"
        )
    if global_cap <= DEFAULT_MAX_GLOBAL_RULE_TOKENS and combined_cap <= DEFAULT_MAX_COMBINED_RULE_TOKENS:
        return

    payload = _parse_override_payload(architecture_text)
    _validate_override_caps_and_refs(payload, global_cap, combined_cap)
    _validate_rejected_alternatives(payload.get("rejected_alternatives"))
    _validate_override_dates(payload, today_utc)


def validate_skill_file(skill_name: str, skill_path: Path, monorepo_root: Path) -> None:
    """Validate skill file confinement, size, YAML frontmatter schema, name match, and minimum body length."""
    resolved_root = monorepo_root.resolve()
    try:
        skill_path.resolve().relative_to(resolved_root)
    except ValueError as exc:
        raise AssertionError(f"Skill file escapes repository root: {skill_path}") from exc
    size = skill_path.stat().st_size
    if size > 15000:
        raise AssertionError(f"Skill file exceeds 15,000 bytes ({size}): {skill_path}")
    frontmatter, body = parse_frontmatter(skill_path.read_text(encoding="utf-8"))
    if frontmatter is None:
        raise AssertionError(f"Missing frontmatter in {skill_path}")
    jsonschema.validate(instance=frontmatter, schema=SKILL_FRONTMATTER_SCHEMA)
    if frontmatter["name"] != skill_name:
        raise AssertionError(f"Skill frontmatter name {frontmatter['name']!r} != dir {skill_name!r} in {skill_path}")
    min_body = 50 if skill_name == "in-your-own-words" else 100
    if len(body.strip()) <= min_body:
        raise AssertionError(f"Skill body too short (<= {min_body} chars) in {skill_path}")


def _validate_markdown_files(resolved_root: Path, md_files: list[Path]) -> None:
    """Verify confinement, balanced code fences, and valid in-repo relative links for Markdown files."""
    for md_path in md_files:
        try:
            md_path.resolve().relative_to(resolved_root)
        except ValueError as exc:
            raise AssertionError(f"Markdown file escapes repository root: {md_path}") from exc
        text = md_path.read_text(encoding="utf-8")
        ticks = re.findall(r"^\s*```", text, re.MULTILINE)
        if len(ticks) % 2 != 0:
            raise AssertionError(f"Unbalanced code blocks in {md_path}")
        for _, target in extract_markdown_links(text):
            if target.startswith(("http://", "https://", "#")):
                continue
            clean = target.split("#")[0]
            if not clean:
                continue
            resolved = (md_path.parent / clean).resolve()
            try:
                resolved.relative_to(resolved_root)
            except ValueError as exc:
                raise AssertionError(f"Link escapes repository root in {md_path}: {target} -> {resolved}") from exc
            if not resolved.exists():
                raise AssertionError(f"Broken link in {md_path}: {target} -> {resolved}")


def _validate_privacy_scan_targets(scan_targets: list[tuple[Path, str]]) -> None:
    """Scan target files and symlink targets for leaked secrets, local user home paths, or hostnames."""
    user = getpass.getuser()
    host = socket.gethostname()
    for base_dir, rel in scan_targets:
        path = base_dir / rel
        if path.is_symlink():
            content = os.readlink(path)
        elif path.is_file():
            content = path.read_text(encoding="utf-8")
        else:
            continue
        for pat in _SECRET_PATTERNS:
            if pat.search(content) is not None:
                raise AssertionError(f"Secret pattern leaked in {rel}")
        if user and user not in ("root", "nobody") and f"/home/{user}" in content:
            raise AssertionError(f"Hardcoded user home path in {rel}")
        if host and host not in ("localhost", "localhost.localdomain", "sandbox") and host in content:
            raise AssertionError(f"Hardcoded local hostname in {rel}")


def validate_markdown_and_privacy_hygiene(
    monorepo_root: Path,
    md_files: list[Path],
    scan_targets: list[tuple[Path, str]],
) -> None:
    """Validate balanced fences, relative links inside monorepo_root, and public-repo privacy patterns."""
    _validate_markdown_files(monorepo_root.resolve(), md_files)
    _validate_privacy_scan_targets(scan_targets)


def extract_markdown_links(markdown_text: str) -> list[tuple[str, str]]:
    """Extract `[label](target)` links outside fenced and inline code spans."""
    cleaned = re.sub(r"```[a-zA-Z0-9_-]*\n.*?```", "", markdown_text, flags=re.DOTALL)
    cleaned = re.sub(r"`[^`\n]+`", "", cleaned)
    return re.findall(r"\[([^\]]+)\]\(([^)]+)\)", cleaned)
