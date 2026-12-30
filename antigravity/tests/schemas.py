"""Shared paths, budget constants, and JSON schemas for Antigravity test modules."""

import os
import re
from pathlib import Path

PROJECT_ROOT = Path(os.environ.get("ANTIGRAVITY_CONFIG_ROOT", str(Path(__file__).resolve().parents[1]))).resolve()
MONOREPO_ROOT = PROJECT_ROOT.parent

MAX_RULE_FILE_BYTES = 24000
DEFAULT_MAX_GLOBAL_RULE_TOKENS = 3300
DEFAULT_MAX_COMBINED_RULE_TOKENS = 4000
HARD_MAX_GLOBAL_RULE_TOKENS = 3700
HARD_MAX_COMBINED_RULE_TOKENS = 4500
MAX_GLOBAL_RULE_TOKENS = 3300
MAX_COMBINED_RULE_TOKENS = 4000
MAX_OVERRIDE_DAYS = 90

OVERRIDE_COMMENT_RE = re.compile(r"<!--\s*rule-budget-override:\s*(.*?)\s*-->", re.DOTALL)
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PR_REF_RE = re.compile(r"^(?:PR )?#[1-9]\d*$")
ALLOWED_OVERRIDE_KEYS = frozenset(
    {
        "approved_global_cap",
        "approved_combined_cap",
        "ablation_audit_ref",
        "rejected_alternatives",
        "approved_by_human_pr",
        "approved_on",
        "expires_on",
    }
)
REQUIRED_REJECTED_ALTERNATIVES = ("mechanical_check", "on_demand_skill", "model_decision_rule")
PLACEHOLDER_VALUES = {"tbd", "todo", "n/a", "na", "none", "placeholder"}

SETTINGS_SCHEMA = {
    "type": "object",
    "required": ["model", "agentMode", "enableTerminalSandbox", "permissions", "statusLine", "trustedWorkspaces"],
    "properties": {
        "model": {"type": "string"},
        "agentMode": {"type": "string", "enum": ["", "auto", "accept-edits", "plan"]},
        "enableTerminalSandbox": {"type": "boolean"},
        "permissions": {
            "type": "object",
            "required": ["allow", "ask", "deny"],
            "properties": {
                "allow": {"type": "array", "items": {"type": "string", "pattern": r"^command\(.+\)$"}},
                "ask": {"type": "array", "items": {"type": "string", "pattern": r"^command\(.+\)$"}},
                "deny": {"type": "array", "items": {"type": "string", "pattern": r"^command\(.+\)$"}},
            },
        },
        "statusLine": {
            "type": "object",
            "required": ["type", "command", "enabled"],
            "properties": {
                "type": {"type": "string", "enum": ["command"]},
                "command": {"type": "string"},
                "enabled": {"type": "boolean"},
            },
        },
        "trustedWorkspaces": {"type": "array", "items": {"type": "string", "minLength": 1}},
    },
    "additionalProperties": True,
}

MCP_CONFIG_SCHEMA = {
    "type": "object",
    "required": ["mcpServers"],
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
                            "env": {"type": "object", "additionalProperties": {"type": "string"}},
                        },
                    },
                    {
                        "type": "object",
                        "required": ["url"],
                        "properties": {"url": {"type": "string"}},
                    },
                ],
            },
        }
    },
}

HOOK_HANDLER_SCHEMA = {
    "type": "object",
    "required": ["command"],
    "properties": {
        "type": {"type": "string", "enum": ["command"]},
        "command": {"type": "string"},
        "timeout": {"type": "integer", "minimum": 1},
    },
    "additionalProperties": False,
}

HOOK_GROUP_SCHEMA = {
    "type": "object",
    "required": ["matcher", "hooks"],
    "properties": {
        "matcher": {"type": "string"},
        "hooks": {"type": "array", "items": HOOK_HANDLER_SCHEMA, "minItems": 1},
    },
    "additionalProperties": False,
}

HOOKS_CONFIG_SCHEMA = {
    "type": "object",
    "additionalProperties": {
        "type": "object",
        "properties": {
            "enabled": {"type": "boolean"},
            "SessionStart": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
            "PreToolUse": {"type": "array", "items": HOOK_GROUP_SCHEMA},
            "PostToolUse": {"type": "array", "items": HOOK_GROUP_SCHEMA},
            "PreInvocation": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
            "PostInvocation": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
            "Stop": {"type": "array", "items": HOOK_HANDLER_SCHEMA},
        },
        "additionalProperties": False,
    },
}

SUBAGENT_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["name", "description", "subagent", "mainAgent", "tools", "model", "commandExecutionPolicy"],
    "properties": {
        "name": {"type": "string", "pattern": r"^[a-z0-9-]+$"},
        "description": {"type": "string", "minLength": 10},
        "subagent": {"type": "boolean", "const": True},
        "mainAgent": {"type": "boolean"},
        "tools": {"type": "array", "items": {"type": "string", "minLength": 1}, "minItems": 1},
        "model": {"type": "string", "enum": ["inherit", "flash_lite", "flash", "pro"]},
        "commandExecutionPolicy": {"type": "string", "enum": ["off", "auto", "sandbox", "eager"]},
    },
    "additionalProperties": True,
}

SKILL_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["name", "description"],
    "properties": {
        "name": {"type": "string", "pattern": r"^[a-z0-9-]+$"},
        "description": {"type": "string", "minLength": 10},
        "disable-model-invocation": {"type": "boolean"},
    },
    "additionalProperties": True,
}

RULE_FRONTMATTER_SCHEMA = {
    "type": "object",
    "required": ["trigger"],
    "properties": {
        "trigger": {"type": "string", "enum": ["always_on", "glob", "model_decision", "manual"]},
    },
    "additionalProperties": True,
}


def expand_command_path(command: str) -> Path:
    """Resolve hook/statusline commands onto PROJECT_ROOT so tests work at any clone path."""
    prefix = "$HOME/personal/antigravity-config/"
    if command.startswith(prefix):
        return (PROJECT_ROOT / command[len(prefix) :]).resolve()
    if command.startswith("./"):
        return (PROJECT_ROOT / command[2:]).resolve()
    return Path(command.replace("$HOME", str(Path.home()))).resolve()
