# Documentation Conventions & Standards Reference

This reference outlines standards for generating technical documentation, docstrings, API specifications, and markdown guides.

## Docstring Formats

### Google Style (Recommended for Python)
```python
def process_work_order(task_id: str, payload: dict) -> bool:
    """Processes an incoming work order and triggers automated validation.

    Args:
        task_id: Unique string identifier for the work order.
        payload: Dictionary containing task execution parameters.

    Returns:
        bool: True if execution succeeded, False otherwise.

    Raises:
        ValueError: If task_id is malformed or payload is missing required keys.
    """
```

### Sphinx / reStructuredText Style
```python
def calculate_metrics(data: list) -> float:
    """Calculate summary metrics for verification telemetry.

    :param data: List of measurement datapoints.
    :returns: Average calculated value.
    """
```

## Markdown Architecture Documentation
- Use semantic header hierarchy (`#`, `##`, `###`).
- Present parameters and options in clear markdown tables.
- Keep fenced code blocks balanced and tagged with appropriate language identifiers (`bash`, `python`, `json`, `yaml`).
- Maintain bidirectional cross-references to guide documentation.
