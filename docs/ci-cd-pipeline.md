# CI/CD Pipeline Design

## Context

This sandbox engagement does not include a running CI/CD pipeline. This document describes where scans, tests, and approvals would fit in a production pipeline — providing the blueprint for RapidForge's integration.

## Pipeline Stages

```
┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐
│  Commit  │───▶│   Build  │───▶│   Test   │───▶│  Scan    │───▶│  Deploy  │
│          │    │          │    │          │    │          │    │          │
│ lint     │    │ package  │    │ unit     │    │ security │    │ sandbox  │
│ format   │    │ deps     │    │ integr.  │    │ quality  │    │ staging  │
│ pre-hook │    │ bundle   │    │ e2e      │    │ license  │    │ prod     │
└──────────┘    └──────────┘    └──────────┘    └──────────┘    └──────────┘
```

## Stage 1: Commit (Pre-commit hooks)

Runs locally before code is pushed:

```yaml
# .pre-commit-config.yaml (already present in repo)
- ruff check + format (Python lint/style)
- mypy --strict (type checking)
- gitleaks detect (secret scanning)
- bandit -r src/ (Python security)
```

**Gate:** All must pass. Commit blocked if any fail.

## Stage 2: Build

```yaml
- python -m pip install -e ".[dev]"
- python -m pip install -r infra/requirements.txt
- cd infra && cdk synth  # validate CDK compiles to CloudFormation
```

**Gate:** CDK synth must produce valid template. No dependency conflicts.

## Stage 3: Test

```yaml
- python -m pytest tests/unit/ -v --cov=src --cov-fail-under=80
- python -m pytest tests/integration/ -v
```

**Gate:** All tests pass. Coverage >= 80% on `src/`.

## Stage 4: Scan

```yaml
# Security
- gitleaks detect --source . --config .gitleaks.toml
- bandit -r src/ -c .bandit
- checkov --directory infra/ --config-file .checkov.yaml
- semgrep --config auto src/

# Quality (Holmes with CDE Evaluation Rubric)
- holmes scan --template cde-evaluation-rubric

# IaC
- checkov --directory infra/ --framework cloudformation
- cfn-lint cdk.out/*.template.json

# Dependency audit
- pip-audit
```

**Gate:** No CRITICAL or HIGH findings unresolved. Medium findings must have documented justification.

## Stage 5: Deploy

```yaml
# Sandbox (auto-deploy on merge to main)
- cd infra && cdk deploy --require-approval never

# Staging (manual approval gate)
- cd infra && cdk deploy --context env=staging

# Production (weighted routing)
- API Gateway stage deployment: 5% → 25% → 50% → 100%
- Each step requires explicit approval + 1-hour soak
- Rollback: revert API Gateway stage to previous deployment
```

**Gate:** Sandbox tests pass post-deploy. Staging requires manual approval. Production requires SRE sign-off.

## Approval Matrix

| Stage | Approver | Auto/Manual |
|-------|----------|-------------|
| Pre-commit | Developer | Auto (hooks) |
| Build | CI | Auto |
| Test | CI | Auto (fails block merge) |
| Scan | Security | Auto (CRITICAL blocks), Manual (review MEDIUM) |
| Sandbox deploy | CI | Auto on merge to main |
| Staging deploy | Tech Lead | Manual approval |
| Production deploy | SRE + Tech Lead | Manual approval per step |

## Where This Engagement Fits

For the CDE sandbox prototype:
- **Stages 1-3** are fully operational (run locally with `pre-commit run` and `pytest`)
- **Stage 4** uses Holmes scans (attached to SIM)
- **Stage 5** is `cdk deploy` from local machine to sandbox account

Production CI/CD implementation is RapidForge's responsibility per the integration guide.
