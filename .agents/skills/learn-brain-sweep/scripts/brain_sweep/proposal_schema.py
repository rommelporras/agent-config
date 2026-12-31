"""Closed proposal schema constants, regexes, and structural validators."""

from __future__ import annotations

import re
from typing import Any

from .constants import STATE_SCHEMA_VERSION

TOP_LEVEL_PROPOSAL_KEYS = frozenset(
    {"schema_version", "sweep_id", "contributing_sessions", "proposals"}
)
PROPOSAL_KEYS = frozenset(
    {
        "target_path",
        "target_anchor",
        "topic_slug",
        "signal_class",
        "enforcement_level",
        "estimated_always_on_token_delta",
        "ablation_offset_target",
        "distinct_root_sessions",
        "surfaces_seen",
        "pattern_summary",
        "root_cause",
        "proposed_change",
        "verification_cmd",
        "blind_verifier",
    }
)
ALLOWED_SIGNAL_CLASSES = frozenset(
    {
        "learning_proposal_rescue",
        "explicit_directive",
        "user_correction",
        "repeated_error",
        "permission_friction",
        "passive_waste",
    }
)
ALLOWED_ENFORCEMENT_LEVELS = frozenset(
    {"mechanical_check", "skill", "model_decision_rule", "always_on_rule"}
)
ALLOWED_SURFACES = frozenset({"desktop", "cli", "ide"})
ALLOWED_VERIFICATION_PREFIXES = (
    "python3 -m unittest",
    "./antigravity/setup.sh --validate",
    "./antigravity/tests/run_tests.sh",
    "bash -n",
    "shellcheck",
    "git diff --stat",
)
SHELL_META_RE = re.compile(r"(?:;|&|\||`|\$|>|<|\n|\r|\x00)")
ISSUE_REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*\Z")
ISSUE_URL_NUM_RE = re.compile(r"/issues/(\d+)\s*\Z")
TOPIC_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,47}\Z")
TARGET_ANCHOR_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}\Z")
SWEEP_ID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{8}\Z")
ALLOWED_NEW_TARGET_RES = (
    re.compile(r"^(?:antigravity/skills|shared/skills|\.agents/skills)/[a-z0-9-]+/SKILL\.md\Z"),
    re.compile(r"^antigravity/\.agents/rules/[a-z0-9-]+\.md\Z"),
)
URL_RE = re.compile(r"(?:(?:https?|ftp|file|ws|wss)://|ssh://|\bgit@)", re.IGNORECASE)
GRANULAR_TS_RE = re.compile(r"(?:\b\d{1,2}:[0-5]\d\b|T\d{2}:\d{2})")
LONG_QUOTE_RE = re.compile(r'(?:"[^"]{32,}"|\'[^\']{32,}\')')
CODE_FENCE_BLOCK_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)


def _validate_text_field(field_name: str, value: Any, max_len: int) -> str:
    """Validate string proposal field length and forbid raw quotes, long fences, URLs, HTML comments, and clock times."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Proposal field {field_name} must be a non-empty string")
    if len(value) > max_len:
        raise ValueError(f"Proposal field {field_name} exceeds {max_len} chars")
    if any(line.lstrip().startswith(">") for line in value.splitlines()):
        raise ValueError(f"Proposal field {field_name} contains a blockquote")
    if LONG_QUOTE_RE.search(value):
        raise ValueError(f"Proposal field {field_name} contains a quoted span >= 32 chars")
    for match in CODE_FENCE_BLOCK_RE.finditer(value):
        if len(match.group(1).splitlines()) > 4:
            raise ValueError(f"Proposal field {field_name} contains a code fence > 4 lines")
    if URL_RE.search(value):
        raise ValueError(f"Proposal field {field_name} contains a URL")
    if "<!--" in value or "-->" in value:
        raise ValueError(f"Proposal field {field_name} contains an HTML comment")
    if GRANULAR_TS_RE.search(value):
        raise ValueError(f"Proposal field {field_name} contains a granular timestamp")
    return value


def _validate_single_proposal(raw_proposal: Any, tracked_files: set[str]) -> dict[str, Any]:
    """Validate one proposal entry against closed keys, path rules, enums, and allowlisted verification commands."""
    if not isinstance(raw_proposal, dict) or set(raw_proposal.keys()) != PROPOSAL_KEYS:
        raise ValueError("Proposal keys do not match closed schema")
    if raw_proposal.get("blind_verifier") != "PASS":
        raise ValueError("Proposal did not pass blind verifier")
    _validate_proposal_target(raw_proposal, tracked_files)
    _validate_proposal_metadata(raw_proposal, tracked_files)
    _validate_text_field("pattern_summary", raw_proposal.get("pattern_summary"), 280)
    _validate_text_field("root_cause", raw_proposal.get("root_cause"), 280)
    _validate_text_field("proposed_change", raw_proposal.get("proposed_change"), 500)
    _validate_verification_command(raw_proposal.get("verification_cmd"))
    return dict(raw_proposal)


def _validate_proposal_target(raw_proposal: dict[str, Any], tracked_files: set[str]) -> None:
    """Validate target_path, target_anchor, and topic_slug fields."""
    target_path = raw_proposal.get("target_path")
    if not isinstance(target_path, str):
        raise ValueError("target_path must be a string")
    is_allowed_new = any(pattern.match(target_path) for pattern in ALLOWED_NEW_TARGET_RES)
    if target_path not in tracked_files and not is_allowed_new:
        raise ValueError("target_path is outside tracked files and allowed new skill/rule patterns")
    target_anchor = raw_proposal.get("target_anchor")
    if not isinstance(target_anchor, str) or not TARGET_ANCHOR_RE.match(target_anchor):
        raise ValueError("Invalid target_anchor")
    topic_slug = raw_proposal.get("topic_slug")
    if not isinstance(topic_slug, str) or not TOPIC_SLUG_RE.match(topic_slug):
        raise ValueError("Invalid topic_slug")


def _validate_proposal_metadata(raw_proposal: dict[str, Any], tracked_files: set[str]) -> None:
    """Validate enums, token-delta offset tracking, session counts, and surfaces_seen."""
    if raw_proposal.get("signal_class") not in ALLOWED_SIGNAL_CLASSES:
        raise ValueError("Invalid signal_class")
    if raw_proposal.get("enforcement_level") not in ALLOWED_ENFORCEMENT_LEVELS:
        raise ValueError("Invalid enforcement_level")
    token_delta = raw_proposal.get("estimated_always_on_token_delta")
    if isinstance(token_delta, bool) or not isinstance(token_delta, int) or token_delta < 0:
        raise ValueError("estimated_always_on_token_delta must be a non-negative integer")
    offset_target = raw_proposal.get("ablation_offset_target")
    if not isinstance(offset_target, str):
        raise ValueError("ablation_offset_target must be a string")
    if token_delta > 0 and offset_target not in tracked_files:
        raise ValueError("ablation_offset_target must name a tracked file when token delta > 0")
    distinct_roots = raw_proposal.get("distinct_root_sessions")
    if isinstance(distinct_roots, bool) or not isinstance(distinct_roots, int) or distinct_roots < 1:
        raise ValueError("distinct_root_sessions must be an integer >= 1")
    surfaces = raw_proposal.get("surfaces_seen")
    if not isinstance(surfaces, list) or not surfaces or not set(surfaces).issubset(ALLOWED_SURFACES):
        raise ValueError("Invalid surfaces_seen")


def _validate_verification_command(verification_cmd: Any) -> None:
    """Ensure verification_cmd starts with an allowlisted prefix and contains no shell metacharacters."""
    if not isinstance(verification_cmd, str) or not any(
        verification_cmd == prefix or verification_cmd.startswith(prefix + " ")
        for prefix in ALLOWED_VERIFICATION_PREFIXES
    ):
        raise ValueError("verification_cmd does not start with an allowlisted prefix")
    if SHELL_META_RE.search(verification_cmd):
        raise ValueError("verification_cmd contains forbidden shell metacharacters")


def validate_proposals_schema(payload: dict[str, Any], tracked_files: set[str]) -> list[dict[str, Any]]:
    """Validate Stage 2A/2V closed-schema proposals payload and return validated proposals."""
    if not isinstance(payload, dict):
        raise ValueError("Proposals payload must be a JSON object")
    if set(payload.keys()) != TOP_LEVEL_PROPOSAL_KEYS:
        raise ValueError("Proposals payload keys do not match closed schema")
    if payload.get("schema_version") != STATE_SCHEMA_VERSION:
        raise ValueError("Unsupported proposals schema_version")
    sweep_id = payload.get("sweep_id")
    if not isinstance(sweep_id, str) or not SWEEP_ID_RE.match(sweep_id):
        raise ValueError("Invalid sweep_id")
    contributing = payload.get("contributing_sessions")
    if not isinstance(contributing, list) or not all(isinstance(key, str) and ":" in key for key in contributing):
        raise ValueError("contributing_sessions must be a list of salted session keys")
    proposals = payload.get("proposals")
    if not isinstance(proposals, list):
        raise ValueError("proposals must be a list")

    return [_validate_single_proposal(raw_proposal, tracked_files) for raw_proposal in proposals]
