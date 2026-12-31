"""Shared constants, regexes, repository discovery, and retro helper loading."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

SKILL_NAME = "learn-brain-sweep"
DEFAULT_STATE_REL = Path("agent-config") / SKILL_NAME
LOCK_EXIT_CODE = 75
STATE_SCHEMA_VERSION = "1"
HEAD_HASH_BYTES = 4096
HEAD_HASH_HEX_LEN = 16
MAX_SINGLE_SESSION_PROPOSALS = 2
ABNORMAL_STATUSES = frozenset({"CANCELED", "CANCELLED", "REJECTED", "ERROR", "INVALID"})
SENTINEL_MARKER = "<!-- learn-brain-sweep:sentinel -->"
SELF_AUDIT_MARKERS = (
    "scan_brain_sessions.py",
    "analyze_usage.py",
    "/learn-brain-sweep",
    "/retro",
    SENTINEL_MARKER,
)
SELF_AUDIT_CMD_RE = re.compile(r"(?:^|[\s/\"'])(?:scan_brain_sessions\.py|analyze_usage\.py)\b")
INTERNAL_PATH_PREFIXES = ("/tmp/", "/usr/", "/etc/", "/proc/", "/dev/")
HOME_INTERNAL_DIR_RE = re.compile(
    r"(?:/(?:home|Users)/[^/]+|[A-Za-z]:/Users/[^/]+|/mnt/[A-Za-z]/Users/[^/]+)/\.(?:gemini|local|cache|config)(?:/|$)",
    re.IGNORECASE,
)
REPO_RELATIVE_PREFIXES = ("shared/", "antigravity/", ".agents/", "claude/", "codex/", "tests/")
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
DIRECTIVE_RE = re.compile(r"\b(?:always|never|from now on|in all repos)\b", re.IGNORECASE)
CORRECTION_RE = re.compile(
    r"\b(?:no\b|stop\b|wrong\b|don't\b|do not\b|undo\b|revert\b|instead\b|not what|always\b|never\b)",
    re.IGNORECASE,
)
TASK_PROMPT_START_RE = re.compile(
    r"^(?:read|implement|create|audit|review|fix|update|run|check|investigate|write|add|refactor|merge|deploy)\b",
    re.IGNORECASE,
)
STRONG_PUSHBACK_RE = re.compile(r"\b(?:no\b|stop\b|wrong\b|undo\b|revert\b|instead\b|not what)", re.IGNORECASE)
REJECTION_RE = re.compile(
    r"\b(?:no\b|reject|skip|don't apply|do not apply|cancel|never mind|drop this|ignore this)\b",
    re.IGNORECASE,
)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
SYSTEM_MESSAGE_BLOCK_RE = re.compile(r"<SYSTEM_MESSAGE>.*?</SYSTEM_MESSAGE>", re.DOTALL | re.IGNORECASE)
ADDITIONAL_METADATA_BLOCK_RE = re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.DOTALL | re.IGNORECASE)
USER_REQUEST_TAG_RE = re.compile(r"</?USER_REQUEST>", re.IGNORECASE)
HOME_PREFIX_RE = re.compile(
    r"(?:/mnt/[A-Za-z]/Users/[^/\\\s\"':]+|/(?:home|Users)/[^/\\\s\"':]+|[A-Za-z]:\\Users\\[^/\\\s\"':]+)",
    re.IGNORECASE,
)
FAILED_EXIT_CODE_RE = re.compile(r"^command exited with code (?!0\b)\d+", re.MULTILINE | re.IGNORECASE)
FENCED_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
WRITE_TOOL_NAMES = frozenset({"edit_file", "write_file"})
CONFIG_CMD_RE = re.compile(r"(?:^|\s)(?:\./)?(?:antigravity/)?setup\.sh\b|\bgit\s+commit\b")


class LockBusyError(RuntimeError):
    """Raised when another sweep already holds the non-blocking state lock."""


def resolve_repo_root() -> Path:
    """Resolve agent-config repository root by walking parent directories, falling back to CWD."""
    current_path = Path(__file__).resolve()
    for parent_dir in current_path.parents:
        if (parent_dir / "setup.sh").is_file() and (parent_dir / "shared" / "AGENTS.md").is_file():
            return parent_dir
    return Path.cwd().resolve()


_default_repo_root = resolve_repo_root


def load_retro_helpers() -> Any:
    """Import read-only parsing/metric helpers from retro without modifying retro."""
    repo_root = resolve_repo_root()
    retro_script = repo_root / "antigravity" / "skills" / "retro" / "scripts" / "analyze_usage.py"
    module_spec = importlib.util.spec_from_file_location("retro_analyze_usage", retro_script)
    if module_spec is None or module_spec.loader is None:
        raise ImportError(f"Unable to load retro helper script: {retro_script}")
    retro_module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(retro_module)
    return retro_module


_load_retro_helpers = load_retro_helpers
_RETRO = load_retro_helpers()
