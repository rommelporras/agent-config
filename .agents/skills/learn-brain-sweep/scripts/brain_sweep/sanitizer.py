"""Privacy sanitizer, workspace blocklist, and re-exports for proposal schema validators."""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .constants import HOME_INTERNAL_DIR_RE, INTERNAL_PATH_PREFIXES, UUID_RE
from .proposal_schema import (
    ALLOWED_ENFORCEMENT_LEVELS as ALLOWED_ENFORCEMENT_LEVELS,
)
from .proposal_schema import (
    ALLOWED_NEW_TARGET_RES as ALLOWED_NEW_TARGET_RES,
)
from .proposal_schema import (
    ALLOWED_SIGNAL_CLASSES as ALLOWED_SIGNAL_CLASSES,
)
from .proposal_schema import (
    ALLOWED_SURFACES as ALLOWED_SURFACES,
)
from .proposal_schema import (
    ALLOWED_VERIFICATION_PREFIXES as ALLOWED_VERIFICATION_PREFIXES,
)
from .proposal_schema import (
    CODE_FENCE_BLOCK_RE as CODE_FENCE_BLOCK_RE,
)
from .proposal_schema import (
    GRANULAR_TS_RE as GRANULAR_TS_RE,
)
from .proposal_schema import (
    ISSUE_REPO_RE as ISSUE_REPO_RE,
)
from .proposal_schema import (
    ISSUE_URL_NUM_RE as ISSUE_URL_NUM_RE,
)
from .proposal_schema import (
    LONG_QUOTE_RE as LONG_QUOTE_RE,
)
from .proposal_schema import (
    PROPOSAL_KEYS as PROPOSAL_KEYS,
)
from .proposal_schema import (
    SHELL_META_RE as SHELL_META_RE,
)
from .proposal_schema import (
    TOP_LEVEL_PROPOSAL_KEYS as TOP_LEVEL_PROPOSAL_KEYS,
)
from .proposal_schema import (
    TOPIC_SLUG_RE as TOPIC_SLUG_RE,
)
from .proposal_schema import (
    URL_RE as URL_RE,
)
from .proposal_schema import (
    _validate_text_field as _validate_text_field,
)
from .proposal_schema import (
    validate_proposals_schema as validate_proposals_schema,
)
from .state import _load_json_nofollow

GENERIC_WORKSPACE_DIRS = frozenset(
    {
        "home", "users", "work", "src", "repos", "repo", "code", "projects", "project",
        "personal", "tethys", "antigravity", "shared", "claude", "codex", "tests",
        "docs", "scripts", "skills", "config", "local", "main", "agents", "assets", "brain",
        "commit", "hooks", "references", "reports", "settings", "specs", "tasks", "tools",
        "sentinel", "logs", "cache", "state", "tmp", "temp", "build", "dist", "node_modules",
        "plugins", "rules", "templates", "workflows", "artifacts", "fixtures", "output",
        "public", "static", "private", "internal", "common", "utils", "helpers", "plans",
        "notes", "lib", "bin", "cmd", "pkg", "app", "apps", "web", "api", "ui", "cli", "ide",
        "env", "venv", "gemini", "kiro", "github", "gitlab", "workspace", "workspaces",
        "master", "worktrees",
    }
)

# Split fragments avoid triggering literal secret or FORBIDDEN_LOCAL_PATTERNS scans in this repo.
_SANITIZER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(r"-----BEGIN (?:[A-Z0-9_-]+ )?PRIVATE KEY-----")),
    ("cloud_token", re.compile(r"\b(?:AK" + r"IA|AS" + r"IA)[0-9A-Z]{16}\b")),
    ("vcs_token", re.compile(r"\b(?:gh" + r"[pousr]_[A-Za-z0-9_]{20,}|gl" + r"pat-[0-9a-zA-Z\-_]{20,})")),
    ("api_token", re.compile(r"\b(?:sk" + r"-[A-Za-z0-9_\-]{20,}|xox" + r"[baprs]-[0-9a-zA-Z\-]{10,})")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_\-]{5,}\.eyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}\b")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{16,}", re.IGNORECASE)),
    ("env_assignment", re.compile(r"(?:^|\s)[A-Z][A-Z0-9_]{2,}=\S+")),
    ("secret_uri", re.compile(r"(?:" + r"op://|arn:aws:secretsmanager:|sm://)", re.IGNORECASE)),
    ("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("url", URL_RE),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    (
        "ipv6",
        re.compile(
            r"(?:(?<![A-Za-z0-9_:])::[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4}){0,6}\b"
            r"|\b(?:[0-9a-fA-F]{1,4}:){1,7}:(?:[0-9a-fA-F]{1,4}\b)?(?![A-Za-z0-9_])"
            r"|\b(?:[0-9a-fA-F]{1,4}:){3,}[0-9a-fA-F]{1,4}\b)"
        ),
    ),
    ("aws_arn", re.compile(r"\barn:aws:[a-z0-9\-]+:[a-z0-9\-]*:\d{12}:", re.IGNORECASE)),
    ("aws_account_id", re.compile(r"\b\d{12}\b")),
    ("raw_uuid", UUID_RE),
    (
        "local_home_path",
        re.compile(r"(?:/ho" + r"me/|/Us" + r"ers/|[a-zA-Z]:\\Us" + r"ers\\|/mnt/[a-zA-Z]/Us" + r"ers/)", re.IGNORECASE),
    ),
    (
        "forbidden_local_term",
        re.compile(r"\b(?:Aurora\s+DX|W" + r"SL2|Distrobox|1Password|self-hosted\s+GitLab|glab)\b", re.IGNORECASE),
    ),
    (
        "ai_attribution",
        re.compile(
            r"(?:Co-" + r"Authored-By:|Gen" + r"erated by\b|Writ" + r"ten by\s+(?:an?\s+)?(?:AI|LLM|Claude|Codex|Gemini|ChatGPT|Antigravity|Copilot|automated\s+model|model|assistant|agent|bot)\b)",
            re.IGNORECASE,
        ),
    ),
)
_ENTROPY_TOKEN_RE = re.compile(r"[A-Za-z0-9!@#$%^&*_\-+=:/?.~]{20,}")


def _extract_workspace_slugs(raw_path: str, repo_root_name: str) -> set[str]:
    """Extract non-generic >= 4-char workspace directory slugs from a path string."""
    slugs: set[str] = set()
    normalized = raw_path.replace("\\", "/")
    if normalized.startswith(INTERNAL_PATH_PREFIXES) or HOME_INTERNAL_DIR_RE.search(normalized):
        return slugs
    raw_segments = [segment.strip().lower() for segment in normalized.split("/") if segment.strip()]
    if repo_root_name and repo_root_name.lower() in raw_segments:
        return slugs
    for idx, segment in enumerate(raw_segments):
        if idx > 0 and raw_segments[idx - 1] in ("home", "users"):
            continue
        if (
            len(segment) >= 4
            and segment not in GENERIC_WORKSPACE_DIRS
            and re.match(r"^[a-z0-9][a-z0-9._-]+$", segment)
            and not re.match(r"^[a-z0-9_-]+\.(?:py|md|json|sh|ts|tsx|go|yml|yaml|txt|toml|cfg|ini|lock|log)$", segment)
        ):
            slugs.add(segment)
    return slugs


def _load_privacy_blocklist_entries(repo_root: Path) -> set[str]:
    """Read optional gitignored `.local/privacy-blocklist.txt` terms (blank/# lines skipped)."""
    blocklist_path = repo_root / ".local" / "privacy-blocklist.txt"
    if not blocklist_path.is_file() or blocklist_path.is_symlink():
        return set()
    entries: set[str] = set()
    try:
        for line in blocklist_path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if len(stripped) >= 4:
                entries.add(stripped.lower())
    except OSError:
        return set()
    return entries


def _collect_cli_settings_workspaces(home: Path, repo_name: str) -> set[str]:
    """Extract workspace slugs from `~/.gemini/antigravity-cli/settings.json` when readable."""
    terms: set[str] = set()
    # Non-fatal when antigravity-cli/settings.json is ENOENT (Windows or terminal sandbox).
    cli_settings = home / ".gemini" / "antigravity-cli" / "settings.json"
    if not cli_settings.is_file() or cli_settings.is_symlink():
        return terms
    try:
        settings_data = json.loads(cli_settings.read_text(encoding="utf-8"))
        for workspace in settings_data.get("trustedWorkspaces", []):
            if isinstance(workspace, str):
                terms.update(_extract_workspace_slugs(workspace, repo_name))
    except (OSError, json.JSONDecodeError, AttributeError, TypeError):
        pass
    return terms


def _collect_env_local_workspaces(repo_root: Path, repo_name: str) -> set[str]:
    """Extract workspace slugs from `*WORKSPACE*` entries in non-symlink `.env.local` files."""
    terms: set[str] = set()
    for env_local_path in (repo_root / ".env.local", repo_root / "antigravity" / ".env.local"):
        if not env_local_path.is_file() or env_local_path.is_symlink():
            continue
        try:
            for line in env_local_path.read_text(encoding="utf-8", errors="replace").splitlines():
                stripped = line.strip()
                if stripped.startswith("#") or "=" not in stripped:
                    continue
                key, value = stripped.split("=", 1)
                if "WORKSPACE" in key.upper():
                    for item in value.strip().strip('"').strip("'").split(os.pathsep):
                        terms.update(_extract_workspace_slugs(item, repo_name))
        except OSError:
            pass
    return terms


def _collect_mcp_workspaces(repo_root: Path, repo_name: str) -> set[str]:
    """Extract path-like server arg slugs from non-symlink `.local/mcp_config.json` files."""
    terms: set[str] = set()
    for mcp_local_path in (
        repo_root / ".local" / "mcp_config.json",
        repo_root / "antigravity" / ".local" / "mcp_config.json",
    ):
        if not mcp_local_path.is_file() or mcp_local_path.is_symlink():
            continue
        try:
            mcp_data = json.loads(mcp_local_path.read_text(encoding="utf-8"))
            if not isinstance(mcp_data, dict):
                continue
            servers = mcp_data.get("mcpServers", {})
            if not isinstance(servers, dict):
                continue
            for server_config in servers.values():
                if not isinstance(server_config, dict):
                    continue
                for arg in server_config.get("args", []):
                    if isinstance(arg, str) and ("/" in arg or "\\" in arg):
                        terms.update(_extract_workspace_slugs(arg, repo_name))
        except (OSError, json.JSONDecodeError, AttributeError, TypeError):
            pass
    return terms


def build_auto_blocklist(scanned_workspaces: set[str], home: Path, repo_root: Path) -> set[str]:
    """Build an in-memory-only blocklist of sibling workspace slugs and optional local blocklist terms."""
    repo_name = repo_root.name.lower()
    terms: set[str] = set()

    for raw_workspace in scanned_workspaces:
        terms.update(_extract_workspace_slugs(raw_workspace, repo_name))
    terms.update(_collect_cli_settings_workspaces(home, repo_name))
    terms.update(_collect_env_local_workspaces(repo_root, repo_name))
    terms.update(_collect_mcp_workspaces(repo_root, repo_name))

    # Never let auto-extracted slugs shadow public tethys path segments (explicit user blocklist still wins).
    repo_segments = {
        part.lower().split(".")[0]
        for tracked_rel in (_load_tracked_files(repo_root) if repo_root.is_dir() else ())
        for part in Path(tracked_rel).parts
        if len(part.split(".")[0]) >= 4
    }
    terms -= repo_segments
    terms.update(_load_privacy_blocklist_entries(repo_root))
    return terms


def load_runtime_terms(env: Mapping[str, str], repo_root: Path) -> set[str]:
    """Load dynamic runtime identity terms (len >= 4) from env and git config."""
    terms: set[str] = set()
    for env_key in ("USER", "LOGNAME", "HOSTNAME"):
        value = env.get(env_key, "").strip().lower()
        if len(value) >= 4:
            terms.add(value)
    home_value = env.get("HOME", "").strip()
    if home_value:
        home_basename = Path(home_value).name.lower()
        if len(home_basename) >= 4:
            terms.add(home_basename)
    for git_key in ("user.name", "user.email"):
        try:
            result = subprocess.run(
                ["git", "config", git_key],
                cwd=repo_root,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if result.returncode == 0:
                value = result.stdout.strip().lower()
                if len(value) >= 4:
                    terms.add(value)
        except (OSError, subprocess.SubprocessError):
            pass
    return terms


def _shannon_entropy(token: str) -> float:
    """Compute Shannon entropy in bits per character."""
    if not token:
        return 0.0
    char_counts: dict[str, int] = {}
    for ch in token:
        char_counts[ch] = char_counts.get(ch, 0) + 1
    length = len(token)
    return -sum((count / length) * math.log2(count / length) for count in char_counts.values())


def _is_high_entropy_secret(token: str) -> bool:
    """Return True for >= 20-char mixed-class (>= 3 classes) tokens with entropy >= 4.0 bits/char."""
    if len(token) < 20:
        return False
    class_count = 0
    if any(ch.islower() for ch in token):
        class_count += 1
    if any(ch.isupper() for ch in token):
        class_count += 1
    if any(ch.isdigit() for ch in token):
        class_count += 1
    if any(not ch.isalnum() for ch in token):
        class_count += 1
    return class_count >= 3 and _shannon_entropy(token) >= 4.0


def sanitize_proposal(
    proposal: dict[str, Any],
    blocklist: set[str],
    tracked_files: set[str],
    runtime_terms: set[str],
) -> tuple[bool, str | None]:
    """Deterministically screen a proposal for secrets, PII, entropy, attribution, and blocklisted terms."""
    try:
        fields = [
            str(proposal.get("topic_slug", "")),
            str(proposal.get("target_anchor", "")),
            str(proposal.get("pattern_summary", "")),
            str(proposal.get("root_cause", "")),
            str(proposal.get("proposed_change", "")),
            str(proposal.get("verification_cmd", "")),
        ]
        combined_text = "\n".join(fields)
        for category, pattern in _SANITIZER_PATTERNS:
            if pattern.search(combined_text):
                return False, category

        lowered_text = combined_text.lower()
        for runtime_term in runtime_terms:
            if len(runtime_term) >= 4 and runtime_term.lower() in lowered_text:
                return False, "runtime_identity"

        for blocked_term in blocklist:
            term_lower = blocked_term.lower()
            if len(term_lower) >= 4 and re.search(rf"(?<![a-z0-9]){re.escape(term_lower)}(?![a-z0-9])", lowered_text):
                return False, "blocklist_term"

        for match in _ENTROPY_TOKEN_RE.findall(combined_text):
            if match in tracked_files:
                continue
            if _is_high_entropy_secret(match):
                return False, "high_entropy_token"
        return True, None
    except Exception:
        return False, "sanitizer_error"


def _load_tracked_files(repo_root: Path) -> set[str]:
    """Return tracked repository file paths via `git ls-files`."""
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        shell=False,
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        return set()
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def _load_ephemeral_blocklist_terms(state_dir: Path) -> set[str]:
    """Load ephemeral workspace slugs produced by the most recent scan; fail closed if corrupt/symlinked."""
    exists, data = _load_json_nofollow(state_dir / "last-scan-blocklist.json")
    if not exists:
        return set()
    if not isinstance(data, dict) or not isinstance(data.get("terms"), list):
        raise ValueError("Invalid last-scan-blocklist.json schema")
    terms = data["terms"]
    if not all(isinstance(term, str) for term in terms):
        raise ValueError("Invalid term type in last-scan-blocklist.json")
    return {term.lower() for term in terms if len(term) >= 4}
