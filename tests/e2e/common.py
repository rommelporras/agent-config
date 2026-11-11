"""
Shared test utilities, path resolvers, schemas, and validators for the
Antigravity Standalone Configuration E2E Test Suite.
"""

import os
import re
import json
import yaml
import jsonschema
from pathlib import Path
from typing import Dict, Any, Tuple, Optional, List

PROJECT_ROOT = Path(os.environ.get("ANTIGRAVITY_CONFIG_ROOT", str(Path(__file__).resolve().parents[2]))).resolve()
KIRO_ROOT = Path(os.environ.get("KIRO_CONFIG_ROOT", str(Path.home() / ".config" / "kiro"))).resolve()

# 24KB limit = 24,000 bytes per AGY specification (agy-customizations/docs/rules.md)
MAX_RULE_FILE_BYTES = 24000
MAX_SHARED_RULES_BUDGET_TOKENS = 20000

# JSON Schemas
SETTINGS_SCHEMA = {
    "type": "object",
    "properties": {
        "model": {"type": "string"},
        "permissions": {
            "type": "object",
            "properties": {
                "allow": {"type": "array", "items": {"type": "string"}},
                "deny": {"type": "array", "items": {"type": "string"}},
                "ask": {"type": "array", "items": {"type": "string"}}
            }
        },
        "statusLine": {
            "type": "object",
            "properties": {
                "type": {"type": "string"},
                "command": {"type": "string"},
                "enabled": {"type": "boolean"}
            }
        },
        "trustedWorkspaces": {
            "type": "array",
            "items": {"type": "string"}
        }
    },
    "additionalProperties": True
}

MCP_CONFIG_SCHEMA = {
    "type": "object",
    "properties": {
        "mcpServers": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "oneOf": [
                    {
                        "type": "object",
                        "required": ["command"],
                        "properties": {
                            "command": {"type": "string"},
                            "args": {"type": "array", "items": {"type": "string"}},
                            "env": {"type": "object", "additionalProperties": {"type": "string"}}
                        }
                    },
                    {
                        "type": "object",
                        "required": ["url"],
                        "properties": {
                            "url": {"type": "string"}
                        }
                    }
                ]
            }
        }
    },
    "required": ["mcpServers"],
    "additionalProperties": True
}

HOOK_HANDLER_SCHEMA = {
    "type": "object",
    "required": ["command"],
    "properties": {
        "type": {"type": "string", "enum": ["command"]},
        "command": {"type": "string"},
        "timeout": {"type": "integer", "minimum": 1}
    },
    "additionalProperties": False
}

HOOK_GROUP_SCHEMA = {
    "type": "object",
    "required": ["matcher", "hooks"],
    "properties": {
        "matcher": {"type": "string"},
        "hooks": {
            "type": "array",
            "items": HOOK_HANDLER_SCHEMA,
            "minItems": 1
        }
    },
    "additionalProperties": False
}

HOOK_SPEC_SCHEMA = {
    "type": "object",
    "properties": {
        "enabled": {"type": "boolean"},
        "SessionStart": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
        "PreToolUse": {"type": "array", "items": HOOK_GROUP_SCHEMA},
        "PostToolUse": {"type": "array", "items": HOOK_GROUP_SCHEMA},
        "PreInvocation": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
        "PostInvocation": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
        "Stop": {"type": "array", "items": HOOK_HANDLER_SCHEMA}
    },
    "additionalProperties": False
}

HOOKS_CONFIG_SCHEMA = {
    "type": "object",
    "additionalProperties": HOOK_SPEC_SCHEMA
}

SUBAGENT_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["name", "description", "subagent", "tools"],
    "properties": {
        "name": {"type": "string", "pattern": "^[a-z0-9-]+$"},
        "description": {"type": "string", "minLength": 10},
        "subagent": {"type": "boolean"},
        "mainAgent": {"type": "boolean"},
        "tools": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        "model": {"type": "string"},
        "commandExecutionPolicy": {"type": "string"}
    },
    "additionalProperties": True
}

SKILL_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["name", "description"],
    "properties": {
        "name": {"type": "string", "pattern": "^[a-z0-9-]+$"},
        "description": {"type": "string", "minLength": 10},
        "metadata": {"type": "object"},
        "disable-slash-command": {"type": "boolean"}
    },
    "additionalProperties": True
}

RULE_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["trigger"],
    "properties": {
        "trigger": {
            "type": "string",
            "enum": ["always_on", "glob", "model_decision", "manual"]
        },
        "pattern": {
            "oneOf": [
                {"type": "string"},
                {"type": "array", "items": {"type": "string"}}
            ]
        }
    },
    "additionalProperties": True
}

WORK_ORDER_SCHEMA = json.loads((PROJECT_ROOT / "schemas" / "work-order.schema.json").read_text(encoding="utf-8"))


def parse_frontmatter(content: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    Parses YAML frontmatter delimited by `---` at the beginning of the file.
    Returns (frontmatter_dict_or_none, body_string).
    """
    pattern = r"^---\s*\n(.*?)\n---\s*\n(.*)$"
    match = re.match(pattern, content, re.DOTALL)
    if not match:
        return None, content
    fm_str, body = match.groups()
    try:
        data = yaml.safe_load(fm_str)
        if isinstance(data, dict):
            return data, body
        return None, content
    except Exception:
        return None, content


def estimate_token_count(text: str) -> int:
    """
    Conservatively estimates the token count of a given string.
    Rule of thumb: ~4 characters per token or ~1.33 tokens per whitespace-separated word.
    We take the maximum of both to avoid underestimating context pressure.
    """
    if not text:
        return 0
    char_estimate = len(text) // 4
    word_estimate = int(len(text.split()) * 1.33)
    return max(char_estimate, word_estimate)


def extract_markdown_links(markdown_text: str) -> List[Tuple[str, str]]:
    """
    Extracts all markdown links of the form [label](url_or_path).
    Returns list of (label, target_path).
    Excludes fenced code blocks and inline code spans to avoid misinterpreting code syntax as hyperlinks.
    """
    cleaned = re.sub(r"```[a-zA-Z0-9_-]*\n.*?```", "", markdown_text, flags=re.DOTALL)
    cleaned = re.sub(r"`[^`\n]+`", "", cleaned)
    pattern = r"\[([^\]]+)\]\(([^)]+)\)"
    return re.findall(pattern, cleaned)


def extract_code_blocks(markdown_text: str) -> List[Tuple[str, str]]:
    """
    Extracts all fenced code blocks ```lang ... ```
    Returns list of (lang, code_content).
    """
    pattern = r"```([a-zA-Z0-9_-]*)\n(.*?)```"
    return re.findall(pattern, markdown_text, re.DOTALL)


def check_5_component_handoff(text: str) -> Dict[str, bool]:
    """
    Verifies presence of the 5 required handoff components:
    1. Observation
    2. Logic Chain
    3. Caveats
    4. Conclusion
    5. Verification Method
    """
    components = {
        "Observation": bool(re.search(r"#+\s*(?:1[.\s]*)?Observation", text, re.IGNORECASE)),
        "Logic Chain": bool(re.search(r"#+\s*(?:2[.\s]*)?Logic\s*Chain", text, re.IGNORECASE)),
        "Caveats": bool(re.search(r"#+\s*(?:3[.\s]*)?Caveats", text, re.IGNORECASE)),
        "Conclusion": bool(re.search(r"#+\s*(?:4[.\s]*)?Conclusion", text, re.IGNORECASE)),
        "Verification Method": bool(re.search(r"#+\s*(?:5[.\s]*)?Verification\s*Method", text, re.IGNORECASE)),
    }
    return components


def read_file_safe(path: Path) -> str:
    """
    Safely reads file content if it exists, otherwise raises AssertionError with clear message.
    """
    if not path.exists():
        raise AssertionError(f"Required file does not exist: {path}")
    return path.read_text(encoding="utf-8")


def read_json_safe(path: Path) -> Dict[str, Any]:
    """
    Safely parses JSON file if it exists, otherwise raises AssertionError.
    """
    content = read_file_safe(path)
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise AssertionError(f"Invalid JSON in {path}: {e}")



