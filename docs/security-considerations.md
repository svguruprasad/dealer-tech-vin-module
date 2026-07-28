# Security Considerations

## Threat Model (Sandbox Scope)

This is a sandbox prototype with synthetic data. The threat model is scoped accordingly — no real customer data, no production traffic, no public internet exposure without API key auth.

### Attack Surface

| Entry Point | Protection | Notes |
|-------------|-----------|-------|
| API Gateway | API key required, usage plan throttle (100 rps, 10K/day) | No WAF in sandbox — production should add WAF |
| Lambda functions | IAM execution role, VPC optional | Each Lambda has least-privilege grants |
| DynamoDB | IAM-only access (no public endpoint) | Encryption at rest (AWS-managed) |
| S3 bucket | BlockPublicAccess.BLOCK_ALL, SSE-S3 | No public read/write |
| EventBridge | IAM-only PutEvents | Only orchestrator can publish |

### Input Validation

VIN input is validated before any backend call:
1. Normalized (uppercase, strip whitespace/dashes)
2. Character set check (rejects I, O, Q, special characters)
3. Length validation (exactly 17 for full decode)
4. Check digit verification (mathematical, not bypassable)

Invalid VINs are rejected at the orchestrator level — backends never see them.

### Credential Management

- No hardcoded secrets anywhere in source code
- API key provisioned by CDK (not checked into git)
- Lambda execution roles use `grant_*` methods (least privilege)
- No long-lived access keys — IAM roles only
- boto3 uses environment credential chain (role-based in Lambda)

### Data Classification

All data in this engagement is synthetic:
- VIN numbers are fabricated (valid format but no real vehicles)
- Vehicle specs are fictional combinations
- Recall campaigns are invented
- Market values are generated from statistical ranges

No PII, PHI, PCI, or CUI data is present or processable.

### What Production Would Add

| Control | Not in Sandbox | Why Deferred |
|---------|---------------|--------------|
| AWS WAF | No real traffic to protect | Add before production cutover |
| VPC + private subnets | Lambda doesn't need VPC for mock backends | Add when connecting to RDS or internal services |
| KMS CMK encryption | S3/DynamoDB use AWS-managed keys | Sufficient for sandbox; CMK for production |
| CloudTrail logging | Account-level, not stack-specific | Assumed enabled in production account |
| Secrets Manager | No secrets to rotate | Use for NHTSA API key when real integration added |
| Cognito / IAM auth | API key sufficient for prototype | Dealer identity management for production |

### Known Scan Findings (Expected)

| Finding | Explanation | Disposition |
|---------|-------------|-------------|
| `random` module used (B311) | Mock failure injection only — not for security/crypto | Accepted: simulates unreliable external services |
| No VPC configuration | Lambda accesses only AWS services + mock backends | Accepted: VPC adds cold start latency for no benefit in sandbox |
| CORS allow all origins | Sandbox testing convenience | Production: restrict to dealer portal domains |
| `except Exception` (broad catch) | Cache/EventBridge failures are non-critical — graceful no-op | Accepted: decode must not fail because cache write failed |
