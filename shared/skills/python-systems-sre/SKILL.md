---
name: python-systems-sre
description: >-
  Implements, reviews, and hardens Python 3.12+ CLI tools, AWS/cloud automation,
  SRE/systems packages, standalone operational scripts, and localhost FastAPI
  backends.
---

# Python Systems & SRE

## Packaging & Layout (`uv` Only)

- Manage projects with `pyproject.toml` (`requires-python = ">=3.12"`, dev tools under `[dependency-groups] dev`) and committed `uv.lock` (`uv sync --frozen --dev`, `uv run --frozen`, or `--no-sync` when `.venv` must not be modified; `uv tool install -e .` for global CLI ergonomics). Never use raw `pip` or `--break-system-packages`.
- Use PEP 723 inline metadata (`#!/usr/bin/env -S uv run --script` + `# /// script` dependencies block) for standalone single-file operational scripts.
- Use PEP 8 `snake_case` for all importable modules and packages. Ban `kebab-case.py` files inside packages, `importlib.util.spec_from_file_location` test loaders, and `sys.path.insert` hacks.

## Architecture Boundary

- **Headless core, thin adapters**: Keep domain and cloud logic pure and headless, returning typed `dataclass`, `TypedDict`, or Pydantic models with zero `input()`, `sys.exit()`, or Rich/TUI rendering inside core modules so CLI (`argparse`/`rich`), unit tests, and localhost Web UIs share one engine.
- **Anchored paths**: Resolve filesystem paths with `pathlib.Path` relative to `__file__` or explicit config—never `os.path` or CWD-assumed relative strings. Keep contract schemas and configs out of mutable generated output directories.

## Tooling Baseline

- **Ruff**: Configure `[tool.ruff]` (`line-length = 120`, `target-version = "py312"`), `[tool.ruff.lint]` (`select = ["E", "F", "W", "I", "UP", "B", "SIM", "RET", "PTH", "S", "BLE", "RUF"]`), and `[tool.ruff.lint.per-file-ignores]` (`"tests/**/*.py" = ["S101"]`). Do not enable `T20` on intentional CLI display entrypoints; ban `print()` in library modules.
- **Mypy**: Configure `[tool.mypy]` (`python_version = "3.12"`, `disallow_untyped_defs = true`, `check_untyped_defs = true`, `no_implicit_optional = true`, `warn_return_any = true`, `warn_unused_ignores = true`) and add `boto3-stubs[...]` for every instantiated AWS service client.

## References (Load Only When Relevant)

- AWS SDK resilience (incl. ambiguous-retry rollback), SSO, POSIX process-group/SIGINT cleanup, K8s/OpenAPI raw payload validation, and CLI operational safety: [aws-and-io-safety.md](./references/aws-and-io-safety.md)
- Localhost FastAPI portals, DNS-rebinding/CSRF guards, and SSE streaming: [fastapi-loopback-ui.md](./references/fastapi-loopback-ui.md)

## Verification Gates

Run before reporting completion (avoid dumping full coverage tables on targeted test runs):

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run pytest -q --tb=short
# Optional, when configured: uv run bandit -r .
```
