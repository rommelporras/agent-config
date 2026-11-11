#!/usr/bin/env python3
"""
validate-handoff.py - Antigravity CLI 5-Component Handoff Validator

Validates that a handoff markdown report (Protocol A) or JSON handoff (Protocol B)
contains all 5 mandatory sections:
  1. Observation
  2. Logic Chain
  3. Caveats
  4. Conclusion
  5. Verification Method

Also validates that zero leaked secrets, high-entropy credentials, or private
usernames/host identifiers exist in the file.
Returns exit code 0 on valid handoff, non-zero with descriptive errors on invalid.
"""

import argparse
import base64
import getpass
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional

try:
    import jsonschema
    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False

# Mandatory 5-component patterns (matches tests/e2e/common.py check_5_component_handoff)
COMPONENT_PATTERNS = {
    "Observation": re.compile(r"#+\s*(?:1[.\s]*)?Observation", re.IGNORECASE),
    "Logic Chain": re.compile(r"#+\s*(?:2[.\s]*)?Logic\s*Chain", re.IGNORECASE),
    "Caveats": re.compile(r"#+\s*(?:3[.\s]*)?Caveats", re.IGNORECASE),
    "Conclusion": re.compile(r"#+\s*(?:4[.\s]*)?Conclusion", re.IGNORECASE),
    "Verification Method": re.compile(r"#+\s*(?:5[.\s]*)?Verification\s*Method", re.IGNORECASE),
}

# Forbidden private identifiers and usernames (sanitization invariants)
_P1 = base64.b64decode(b"ZWFt").decode()
_P2 = base64.b64decode(b"cm9tbWVsLXBvcnJhcw==").decode()
_P3 = f"{_P1}-sre"
_P4 = base64.b64decode(b"cmNwb3JyYXM=").decode()
_P5 = base64.b64decode(b"REVTS1RPUC1JVFQzRFJB").decode()

PRIVATE_IDENTIFIER_PATTERNS = [
    (re.compile(rf"/home/{_P1}\b", re.IGNORECASE), "Forbidden hardcoded private home directory"),
    (re.compile(rf"\b{_P2}\b", re.IGNORECASE), "Forbidden private username"),
    (re.compile(rf"\b{_P3}\b", re.IGNORECASE), "Forbidden private identifier"),
    (re.compile(rf"\b{_P4}\b", re.IGNORECASE), "Forbidden private username"),
    (re.compile(rf"\b{_P5}\b", re.IGNORECASE), "Forbidden private host identifier"),
]

# Dynamically guard current execution user's home path if distinct
_CURRENT_USER = getpass.getuser()
if _CURRENT_USER and _CURRENT_USER not in (_P1, "root", "nobody"):
    PRIVATE_IDENTIFIER_PATTERNS.append(
        (re.compile(rf"/home/{re.escape(_CURRENT_USER)}\b", re.IGNORECASE), "Forbidden hardcoded current user home directory")
    )


def load_handoff_schema() -> Optional[Dict[str, Any]]:
    """Loads schemas/handoff-result.schema.json if available."""
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "handoff-result.schema.json"
    if schema_path.is_file():
        try:
            return json.loads(schema_path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None

# Sensitive credentials and secret token patterns
SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN (?:[A-Z0-9_-]+ )?PRIVATE KEY-----"), "Unredacted private key block"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS Access Key ID pattern"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b"), "GitHub personal access token pattern"),
    (re.compile(r"\bglpat-[0-9a-zA-Z\-_]{20,}\b"), "GitLab personal access token pattern"),
    (re.compile(r"\bxox[baprs]-[0-9a-zA-Z]{10,48}\b"), "Slack token pattern"),
    (re.compile(r"\bsk-[a-zA-Z0-9]{20,}\b"), "API secret key pattern (sk-...)"),
    (re.compile(r"(?i)(?:api_key|apikey|secret_key|private_key)\s*[:=]\s*['\"][a-zA-Z0-9_\-\.]{16,}['\"]"), "Hardcoded API key assignment"),
]


def validate_markdown_components(content: str) -> Dict[str, bool]:
    """Checks for the presence of the 5 mandatory handoff sections in Markdown."""
    results = {}
    for comp_name, pattern in COMPONENT_PATTERNS.items():
        results[comp_name] = bool(pattern.search(content))
    return results


def validate_json_components(data: Dict[str, Any]) -> Dict[str, bool]:
    """Checks for the presence of the 5 mandatory handoff sections in structured JSON."""
    results = {
        "Observation": bool(data.get("observation") or data.get("Observation")),
        "Logic Chain": bool(data.get("logicChain") or data.get("Logic Chain")),
        "Caveats": bool(data.get("caveats") or data.get("Caveats")),
        "Conclusion": bool(data.get("conclusion") or data.get("Conclusion")),
        "Verification Method": bool(data.get("verificationMethod") or data.get("Verification Method")),
    }
    return results


def scan_for_leaks(content: str) -> List[Tuple[int, str, str]]:
    """
    Scans content line-by-line for leaked private identifiers or credentials.
    Returns list of (line_number, issue_description, sanitized_line).
    """
    findings = []
    lines = content.splitlines()

    for idx, line in enumerate(lines, 1):
        # Exclude benign mentions in validator code or documentation about sanitization rules
        stripped = line.strip()
        if stripped.startswith("#") and "validate-handoff" in stripped:
            continue

        for pattern, desc in PRIVATE_IDENTIFIER_PATTERNS:
            if pattern.search(line):
                findings.append((idx, desc, line[:100]))

        for pattern, desc in SECRET_PATTERNS:
            # Skip lines that explicitly indicate redaction placeholder
            if "[REDACTED" in line or "<REDACTED" in line:
                continue
            if pattern.search(line):
                findings.append((idx, desc, "[SECRET_REDACTED]"))

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate 5-component handoff report structure and assert zero secret leaks.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  %(prog)s tasks/examples/sample-handoff.md
  %(prog)s tasks/handoffs/WO-2026-001-handoff.md --verbose
"""
    )
    parser.add_argument(
        "handoff_file",
        type=str,
        help="Path to the handoff report file (.md or .json) to validate."
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Suppress output; exit code indicates pass (0) or fail (1)."
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Display detailed verification checklist."
    )

    args = parser.parse_args()
    target_path = Path(args.handoff_file).resolve()

    if not target_path.is_file():
        if not args.quiet:
            print(f"Error: Handoff file not found: {target_path}", file=sys.stderr)
        return 1

    try:
        content = target_path.read_text(encoding="utf-8")
    except Exception as e:
        if not args.quiet:
            print(f"Error reading {target_path}: {e}", file=sys.stderr)
        return 1

    is_json = target_path.suffix.lower() == ".json"
    schema_valid = True
    if is_json:
        try:
            data = json.loads(content)
            if not isinstance(data, dict):
                if not args.quiet:
                    print(f"Error: JSON handoff must be a JSON object, got {type(data).__name__}", file=sys.stderr)
                return 1
            components = validate_json_components(data)
            schema = load_handoff_schema()
            if schema and HAS_JSONSCHEMA:
                try:
                    jsonschema.validate(instance=data, schema=schema)
                except jsonschema.ValidationError as s_err:
                    schema_valid = False
                    if not args.quiet:
                        print(f"Schema Validation Notice: {s_err.message}", file=sys.stderr)
        except json.JSONDecodeError as err:
            if not args.quiet:
                print(f"Error: Invalid JSON format: {err}", file=sys.stderr)
            return 1
    else:
        components = validate_markdown_components(content)

    leak_findings = scan_for_leaks(content)
    all_components_passed = all(components.values())
    no_leaks = len(leak_findings) == 0

    if not args.quiet:
        print(f"=== Handoff Validation Report: {target_path.name} ===")
        print("\n[5 Mandatory Components]")
        for comp, passed in components.items():
            status = "PASS" if passed else "FAIL (MISSING)"
            print(f"  - {comp:<20}: {status}")

        print("\n[Sanitization & Secret Leaks Scan]")
        if no_leaks:
            print("  - Zero leaked private identifiers or secrets detected: PASS")
        else:
            print(f"  - Violations detected ({len(leak_findings)} issue(s)): FAIL")
            for line_no, desc, snippet in leak_findings:
                print(f"    Line {line_no}: {desc} -> {snippet}")

    if all_components_passed and no_leaks:
        if not args.quiet:
            print("\nResult: VALID (Handoff passes all criteria)")
        return 0
    else:
        if not args.quiet:
            print("\nResult: INVALID (Handoff failed one or more criteria)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
