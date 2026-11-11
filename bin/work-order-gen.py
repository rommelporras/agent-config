#!/usr/bin/env python3
"""
work-order-gen.py - Antigravity CLI Work Order Generator

Generates validated JSON or Markdown work orders for delegated tasks originating
from the primary CLI (Kiro CLI Pro+) to Antigravity CLI workhorse agents.
Strictly adheres to schemas/work-order.schema.json and tests/e2e/common.py.
"""

import argparse
import datetime
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Dict, Any, Optional

try:
    import jsonschema
    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False

DOMAINS = ["coding", "research", "documentation", "audit"]
TIERS = ["flash", "argon", "high_reasoning"]


def load_schema() -> Dict[str, Any]:
    """Loads schemas/work-order.schema.json relative to repository root."""
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "work-order.schema.json"
    return json.loads(schema_path.read_text(encoding="utf-8"))


def generate_work_order_dict(
    task_id: Optional[str],
    domain: str,
    tier: str,
    instructions: str,
    verify_cmd: str
) -> Dict[str, Any]:
    """Builds the canonical work order dictionary."""
    if not task_id:
        now_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
        task_id = f"WO-{now_str}-{uuid.uuid4().hex[:4].upper()}"

    work_order = {
        "taskId": task_id,
        "domain": domain,
        "tier": tier,
        "instructions": instructions.strip(),
        "verificationMethod": verify_cmd.strip()
    }
    return work_order


def validate_work_order(work_order: Dict[str, Any], schema: Dict[str, Any]) -> None:
    """Validates the work order dictionary against the JSON schema."""
    if HAS_JSONSCHEMA:
        try:
            jsonschema.validate(instance=work_order, schema=schema)
        except jsonschema.ValidationError as err:
            raise ValueError(f"Work order schema validation failed: {err.message}") from err
    else:
        # Fallback manual validation
        for field in ["taskId", "domain", "tier", "instructions", "verificationMethod"]:
            if field not in work_order:
                raise ValueError(f"Missing required field: {field}")
            if not isinstance(work_order[field], str):
                raise ValueError(f"Field '{field}' must be a string")
        if work_order["domain"] not in DOMAINS:
            raise ValueError(f"Invalid domain: {work_order['domain']}. Must be one of {DOMAINS}")
        if work_order["tier"] not in TIERS:
            raise ValueError(f"Invalid tier: {work_order['tier']}. Must be one of {TIERS}")


def format_markdown_work_order(work_order: Dict[str, Any]) -> str:
    """Formats the work order as a standardized Markdown document."""
    return f"""# Work Order: {work_order['taskId']}

- **Domain**: `{work_order['domain']}`
- **Execution Tier**: `{work_order['tier']}`
- **Task ID**: `{work_order['taskId']}`

## Instructions
{work_order['instructions']}

## Verification Method
```bash
{work_order['verificationMethod']}
```
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate validated JSON or Markdown work orders for Antigravity CLI offloads.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  %(prog)s --task-id WO-2026-001 --domain coding --tier flash \\
      --instructions "Implement slugify in src/slug.py" \\
      --verify-cmd "pytest tests/test_slug.py"

  %(prog)s --domain audit --tier flash \\
      --instructions "Run read-only check on terraform files" \\
      --verify-cmd "terraform validate" \\
      --format markdown --output tasks/work-orders/WO-AUDIT-001.md
"""
    )
    parser.add_argument(
        "--task-id",
        dest="task_id",
        type=str,
        default=None,
        help="Unique task identifier (e.g., WO-2026-001). Auto-generated if omitted."
    )
    parser.add_argument(
        "--domain",
        dest="domain",
        type=str,
        choices=DOMAINS,
        default="coding",
        help="Work domain for specialized routing (default: coding)."
    )
    parser.add_argument(
        "--tier",
        dest="tier",
        type=str,
        choices=TIERS,
        default="flash",
        help="Execution model tier (default: flash)."
    )
    parser.add_argument(
        "--instructions",
        dest="instructions",
        type=str,
        required=True,
        help="Actionable task instructions and requirements."
    )
    parser.add_argument(
        "--verify-cmd",
        dest="verify_cmd",
        type=str,
        required=True,
        help="Exact verification command to confirm task completion."
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        type=str,
        choices=["json", "markdown", "md"],
        default="json",
        help="Output format: json (default) or markdown."
    )
    parser.add_argument(
        "--output",
        "-o",
        dest="output_path",
        type=str,
        default=None,
        help="Output file path (default: stdout)."
    )

    args = parser.parse_args()

    try:
        schema = load_schema()
        work_order = generate_work_order_dict(
            task_id=args.task_id,
            domain=args.domain,
            tier=args.tier,
            instructions=args.instructions,
            verify_cmd=args.verify_cmd
        )
        validate_work_order(work_order, schema)

        if args.output_format in ("markdown", "md"):
            content = format_markdown_work_order(work_order)
        else:
            content = json.dumps(work_order, indent=2) + "\n"

        if args.output_path:
            out_p = Path(args.output_path).resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(content, encoding="utf-8")
            print(f"Work order written successfully to {out_p}", file=sys.stderr)
        else:
            sys.stdout.write(content)
        return 0

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
