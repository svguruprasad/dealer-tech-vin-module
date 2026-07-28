# Operational Runbook

## Dashboard

CloudWatch dashboard: **VinDecoder-Operations**

URL after deploy: `https://console.aws.amazon.com/cloudwatch/home#dashboards:name=VinDecoder-Operations`

## Alarm Thresholds (Recommended)

Configure these after deployment:

| Alarm | Metric | Threshold | Action |
|-------|--------|-----------|--------|
| High API Latency | API Gateway p99 latency | > 1000ms for 3 consecutive minutes | Investigate backend health |
| Orchestrator Errors | Lambda error count | > 5 in 1 minute | Check logs, likely backend timeout cascade |
| NHTSA Circuit Breaker | Backend-nhtsa error rate | > 20% over 5 minutes | NHTSA likely down — verify degradation flags working |
| DynamoDB Throttle | ReadThrottleEvents | > 0 | Consider switching to provisioned capacity |
| Step Functions Failures | ExecutionsFailed | > 10 in 5 minutes | Check state machine execution history |

## What to Do When Things Break

### API returns 5XX errors

1. Open CloudWatch dashboard — check "Orchestrator Errors & Throttles" widget
2. If Lambda errors spike: check Lambda logs (`/aws/lambda/vin-decoder-orchestrator`)
3. Common cause: all 4 backends timing out simultaneously
4. Resolution: check NHTSA mock failure rate env var, verify Lambda has network access

### NHTSA backend is "down" (simulated or real)

1. Expected behavior: decode still returns 200 with `degradation_flags: ["nhtsa_unavailable"]`
2. Vehicle specs come from VIN structure decode (less detail, but functional)
3. Other 3 backends continue independently
4. No action needed unless degradation rate exceeds 20% for extended period

### Cache table growing unexpectedly

1. Check DynamoDB ItemCount in dashboard
2. TTL is 30 days — items auto-expire
3. If TTL isn't working: verify `ttl` attribute is enabled on the table
4. Manual cleanup: delete items with `ttl < current_epoch`

### Step Functions execution stuck

1. Express workflows timeout at 15 seconds — they can't truly "stick"
2. If executions show as failed: check individual branch errors in execution history
3. Common cause: Lambda cold start + backend latency exceeding per-branch timeout

### Costs spiking unexpectedly

1. Check API Gateway request count — is traffic legitimate?
2. Check cache hit ratio — if low, VINs are all unique (expected during testing, not production)
3. If DDoS suspected: lower usage plan quota, enable WAF (not provisioned in sandbox)

## Health Check

Quick validation that the stack is working:

```bash
# Get the API URL and key
API_URL=$(aws cloudformation describe-stacks --stack-name VinDecoderStack \
  --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text)
API_KEY_ID=$(aws cloudformation describe-stacks --stack-name VinDecoderStack \
  --query "Stacks[0].Outputs[?OutputKey=='ApiKeyId'].OutputValue" --output text)
API_KEY=$(aws apigateway get-api-key --api-key $API_KEY_ID --include-value \
  --query "value" --output text)

# Test a decode
curl -s -X POST "${API_URL}decode" \
  -H "x-api-key: ${API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{"vin": "1FAHP3F29CL123456"}' | python3 -m json.tool
```

Expected: 200 response with vehicle data, trim, recalls, valuation, and `fully_resolved: true`.

## Escalation Path

This is a sandbox prototype. If something breaks during the engagement:
1. Re-deploy: `cd infra && cdk deploy`
2. Nuclear option: `cdk destroy && cdk deploy` (loses cache, fresh start)
3. If CDK itself fails: check CloudFormation events in the console for the specific error
