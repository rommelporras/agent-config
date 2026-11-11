# SRE & DevOps Task Offloading Templates

This reference guide provides production-ready, company-agnostic work order templates and workflows for delegating mechanical engineering tasks from the primary strategic CLI (Kiro CLI Pro+) to Antigravity CLI workhorse agents.

---

## Template 1: Python Testing, Linting & Typecheck Fix Loop

### Description
Offload mechanical, iterative linter fixes (`ruff`), static type resolution (`mypy`), and parameterized unit test debugging (`pytest`) to reach exit code 0 without human intervention.

### Work Order Specification (JSON)
```json
{
  "taskId": "WO-PY-FIX-001",
  "domain": "coding",
  "tier": "flash",
  "instructions": "Run ruff check and mypy on the codebase. Fix all syntax, style, and type annotations in src/ and tests/ until both tools exit with 0. Do not modify public function signatures or business logic invariants.",
  "verificationMethod": "ruff check src/ tests/ && mypy src/ tests/ && pytest tests/"
}
```

### Headless CLI Invocation
```bash
bin/agy-offload \
  --domain coding \
  --tier flash \
  --task-id "WO-PY-FIX-001" \
  --prompt "Fix all ruff check and mypy errors in src/ and tests/. Preserve all function signatures." \
  --verify-cmd "ruff check src/ tests/ && mypy src/ tests/ && pytest tests/"
```

### Expected 5-Component Handoff
```markdown
# Handoff Report — Task WO-PY-FIX-001

## 1. Observation
- `ruff check src/ tests/` reported 14 style violations (E501 line length, F401 unused imports, I001 unsorted imports).
- `mypy src/ tests/` reported 3 missing optional return type annotations in `src/handlers.py`.
- `pytest tests/` passed 42/42 tests.

## 2. Logic Chain
1. Formatted imports using standard sorting and removed unused imports in `src/handlers.py` and `tests/test_handlers.py`.
2. Annotated optional return types `Optional[Dict[str, Any]]` in `src/handlers.py:45` and `src/handlers.py:82`.
3. Re-ran ruff and mypy; all violations cleared.

## 3. Caveats
- Long SQL query strings in `src/queries.py` were refactored into multi-line strings to conform to 100-character line limit.

## 4. Conclusion
All linter and type violations resolved with zero regressions in test suite. Status: DONE.

## 5. Verification Method
Run: `ruff check src/ tests/ && mypy src/ tests/ && pytest tests/`
```

---

## Template 2: Read-Only Terraform & Kubernetes Configuration Audit

### Description
Perform static security, syntax, and schema audits of Infrastructure-as-Code (Terraform) and Kubernetes YAML manifests without mutating any cloud resources.

### Work Order Specification (JSON)
```json
{
  "taskId": "WO-IAC-AUDIT-001",
  "domain": "audit",
  "tier": "flash",
  "instructions": "Perform static analysis of terraform/ and k8s/ configurations. Audit for deprecated API versions, missing resource limits, root security contexts, and unencrypted storage volumes. Emit structured findings in markdown. Do NOT run terraform apply or kubectl apply.",
  "verificationMethod": "terraform fmt -check terraform/ && kubeconform -summary k8s/"
}
```

### Headless CLI Invocation
```bash
bin/agy-offload \
  --domain audit \
  --tier flash \
  --task-id "WO-IAC-AUDIT-001" \
  --prompt "Audit terraform/ and k8s/ manifests for security misconfigurations and deprecated APIs. Read-only operation." \
  --verify-cmd "terraform fmt -check terraform/ && kubeconform -summary k8s/"
```

### Expected 5-Component Handoff
```markdown
# Handoff Report — Task WO-IAC-AUDIT-001

## 1. Observation
- Inspected 12 Terraform modules in `terraform/` and 8 Kubernetes Deployment manifests in `k8s/`.
- Found 2 Deployments in `k8s/deployments.yaml` missing CPU/memory resource limits.
- Found 1 S3 bucket in `terraform/storage.tf` missing server-side encryption configuration.

## 2. Logic Chain
1. Audited manifest structures against CIS benchmark standards.
2. Verified that all mutating commands remain disallowed per repository security policy.
3. Cataloged severity rankings and remediation snippets for each finding.

## 3. Caveats
- External remote state data sources could not be queried in offline sandbox mode.

## 4. Conclusion
Static audit complete. Identified 3 security recommendations; zero mutations executed. Status: DONE.

## 5. Verification Method
Run: `terraform fmt -check terraform/ && kubeconform -summary k8s/`
```

---

## Template 3: AST & Grep Codebase Discovery Sweep

### Description
Sweep large multi-module repositories to map symbols, identify deprecated library imports, trace API endpoint routes, or catalog configuration keys.

### Work Order Specification (JSON)
```json
{
  "taskId": "WO-AST-SWEEP-001",
  "domain": "research",
  "tier": "flash",
  "instructions": "Scan the entire repository for usages of legacy auth decorator @require_legacy_auth. Extract file paths, line numbers, caller signatures, and dependency routes into a structured Markdown matrix.",
  "verificationMethod": "test -f docs/reports/legacy-auth-usage.md"
}
```

### Headless CLI Invocation
```bash
bin/agy-offload \
  --domain research \
  --tier flash \
  --task-id "WO-AST-SWEEP-001" \
  --prompt "Sweep repository for @require_legacy_auth decorator and output markdown matrix to docs/reports/legacy-auth-usage.md." \
  --verify-cmd "test -f docs/reports/legacy-auth-usage.md"
```

### Expected 5-Component Handoff
```markdown
# Handoff Report — Task WO-AST-SWEEP-001

## 1. Observation
- Executed AST sweep and recursive regex search across 142 Python source files.
- Located 6 occurrences of `@require_legacy_auth` in `src/api/v1/auth.py` and `src/api/v1/billing.py`.

## 2. Logic Chain
1. Parsed module AST trees to extract decorator metadata and target function signatures.
2. Compiled occurrences into structured table with caller signatures and replacement recommendations.
3. Generated inventory document at `docs/reports/legacy-auth-usage.md`.

## 3. Caveats
- Dynamically imported route plugins registered via runtime `importlib` were excluded from static sweep.

## 4. Conclusion
Discovery sweep completed. Generated comprehensive symbol map. Status: DONE.

## 5. Verification Method
Run: `test -f docs/reports/legacy-auth-usage.md`
```

---

## Template 4: SRE Runbook & Operational Guide Synthesis

### Description
Synthesize detailed incident remediation runbooks, alert response triage guides, or architecture overview documentation from service configurations and logs.

### Work Order Specification (JSON)
```json
{
  "taskId": "WO-DOC-RUNBOOK-001",
  "domain": "documentation",
  "tier": "flash",
  "instructions": "Synthesize an SRE incident response runbook for the Redis caching cluster. Include alert trigger criteria, healthcheck diagnostics, failover steps, and telemetry dashboard links.",
  "verificationMethod": "test -s docs/runbooks/redis-cluster-triage.md"
}
```

### Headless CLI Invocation
```bash
bin/agy-offload \
  --domain documentation \
  --tier flash \
  --task-id "WO-DOC-RUNBOOK-001" \
  --prompt "Synthesize Redis cluster incident runbook at docs/runbooks/redis-cluster-triage.md based on redis.conf and docker-compose.yml." \
  --verify-cmd "test -s docs/runbooks/redis-cluster-triage.md"
```

### Expected 5-Component Handoff
```markdown
# Handoff Report — Task WO-DOC-RUNBOOK-001

## 1. Observation
- Analyzed `config/redis.conf`, cluster sentinel topology, and healthcheck endpoints.
- Identified standard failover sequence and replication lag threshold metrics.

## 2. Logic Chain
1. Drafted runbook conforming to repository documentation standards with balanced markdown code blocks.
2. Added diagnostic CLI commands (`redis-cli info replication`, `redis-cli ping`).
3. Outlined step-by-step master node promotion procedure.
4. Saved complete guide to `docs/runbooks/redis-cluster-triage.md`.

## 3. Caveats
- Specific internal monitoring dashboard URLs are represented with standard configurable placeholder variables.

## 4. Conclusion
Runbook drafted and validated. Status: DONE.

## 5. Verification Method
Run: `test -s docs/runbooks/redis-cluster-triage.md`
```
