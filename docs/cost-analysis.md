# Cost Analysis

## Current State (What Diane pays today)

| Resource | Monthly Cost |
|----------|-------------|
| EC2 (3x m5.xlarge) | $1,050 |
| RDS (db.r5.large, Multi-AZ) | $730 |
| ElastiCache (2x r6g.large) | $540 |
| ALB | $45 |
| RapidForge maintenance retainer | $12,000 |
| **Total** | **$14,365/month** |

Note: Diane's team quoted $38K/month total (includes dev/staging environments and data transfer). The breakdown above covers production only.

## Projected State (Serverless architecture at current traffic)

**Assumptions:** 180 req/sec average = ~466M requests/month. 30-day DynamoDB cache means ~80% cache hit rate after warmup.

| Resource | Monthly Cost | Calculation |
|----------|-------------|-------------|
| API Gateway (REST) | $1,631 | 466M requests × $3.50/million |
| Lambda — Orchestrator | $680 | 466M invocations × 256MB × 200ms avg |
| Lambda — 4 Backends | $135 | ~93M invocations (20% cache miss × 4 backends) × 256MB × 100ms avg |
| DynamoDB (on-demand) | $350 | ~93M writes + 466M reads, 1KB avg item |
| Step Functions (Express) | $465 | 93M executions × $0.000005 per transition |
| EventBridge | $47 | 466M events × $1/million |
| S3 (synthetic data) | <$1 | Minimal storage |
| CloudWatch | $30 | Dashboard + custom metrics |
| X-Ray | $25 | 5% sampling at this volume |
| **Total** | **~$3,363/month** |

## At 4x Traffic (Auction Season)

| Resource | Monthly Cost |
|----------|-------------|
| API Gateway | $6,524 |
| Lambda — Orchestrator | $2,720 |
| Lambda — 4 Backends | $540 |
| DynamoDB | $1,050 |
| Step Functions | $1,860 |
| EventBridge | $187 |
| Other | $80 |
| **Total** | **~$12,961/month** |

No manual scaling required — Lambda and DynamoDB on-demand handle the spike automatically. Current system requires RapidForge to manually add EC2 instances.

## Cost Comparison Summary

| Scenario | Current | Modernized | Savings |
|----------|---------|------------|---------|
| Normal traffic | $14,365 | $3,363 | 77% reduction |
| Auction season (4x) | $14,365 + RapidForge emergency scaling | $12,961 | Auto-scales, no retainer |
| Off-season (0.2x) | $14,365 (fixed) | ~$700 | 95% reduction |

## Key Cost Drivers

1. **API Gateway** — largest single cost. If volume grows beyond 1B req/month, consider migrating to HTTP API ($1/million) but lose usage plans and request validation.
2. **DynamoDB cache** — the 30-day TTL means most VINs are only decoded once. Higher cache hit rate = lower backend + Step Functions cost.
3. **No maintenance retainer** — Diane's team owns the code. RapidForge integration is a one-time effort.

## What This Prototype Costs (Sandbox)

During the engagement: approximately **$2-5/day** with synthetic test traffic. `cdk destroy` brings it to $0.
