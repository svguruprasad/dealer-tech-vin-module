# Demo Video Script

Talk naturally. This is a guide, not something to read word for word.
Target: 10-15 minutes.

## Before Recording
- Terminal open at: `/Users/svguru/CDE/dealer-tech-vin-module`
- VS Code open with the project folder
- Stack already deployed (done)
- Browser tab open to: https://console.aws.amazon.com/cloudwatch/home#dashboards:name=VinDecoder-Operations

---

## Opening (30 seconds)

"Hey, I'm Guru. This is my CDE Builder Project — a VIN decoder module I built for AnyCompany Dealer Tech. Let me walk you through what I built, why I built it this way, and how the customer's team takes it forward."

---

## 1. The Business Problem (1-2 minutes)

"So here's the situation. AnyCompany Dealer Tech runs SaaS tools for about 2,200 auto dealerships across the US. Every morning when cars arrive on the lot, staff scan VINs to pull vehicle data — year, make, model, recalls, pricing. That's how they populate listings and financing forms.

The problem is their current system takes almost 3 seconds per decode. Staff are scanning 30 to 50 VINs each morning, so that idle time adds up to 15-20 minutes daily per dealership. And when the NHTSA API goes down — which happens 3-4 times a month — the entire pipeline fails. No fallback. Nothing.

Diane, their VP of Platform Engineering, had two options on the table. Option 1 was letting their contractor RapidForge build the whole thing end-to-end and roll it out in phases. Option 2 was having us build the core VIN decode module — handle all the edge cases, make it rock solid — and then RapidForge integrates it into their production solution.

I went with Option 2 because it fits the CDE engagement window, it works entirely in a sandbox with synthetic data, and it gives Diane something she can independently verify. RapidForge still owns the production rollout — their role doesn't shrink. But now the core decode logic is validated and tested independently."

---

## 2. What I Built — Scope Alignment (1-2 minutes)

"Let me show you the scope doc quickly... [show scope doc]

What I committed to: a reliable VIN decoder module, 4 mock backends, synthetic data, CDK stack, test harness, integration guide. And that's exactly what I delivered — nothing more, nothing less.

The module parses any 17-character VIN, validates the check digit, resolves the manufacturer from the WMI code, figures out the model year including the 30-year rollover, detects EVs, detects fleet vehicles. It then calls 4 backends in parallel — NHTSA for vehicle specs, a trim database, recall and safety data, and market valuation.

All backends are mocked with synthetic data for this engagement. The key thing is — the interface contract is identical to what the real backends will look like. When RapidForge swaps in the real NHTSA API, they don't change the wiring, just the implementation behind it."

---

## 3. Repo Navigation (1-2 minutes)

[Switch to VS Code — show the file tree in the sidebar]

"Let me walk through the repo structure.

- `src/vin_decoder/` — this is the core module. Parser, validator, decoder, constants. Pure Python, no AWS dependencies.
- `src/mock_backends/` — four Lambda functions, one per external service. Each has configurable latency and failure injection.
- `src/orchestrator/` — thin handler that delegates to a service layer. The service handles cache, retries, parallel calls, aggregation.
- `infra/` — CDK stack in Python. Modularized into constructs — data layer, compute layer, API layer, observability. All config externalized to CDK context.
- `tests/` — unit tests for the decoder and orchestrator, plus integration tests that validate against 50 synthetic VINs across 10 edge case categories.
- `docs/` — ADRs, integration guide, operational runbook, cost analysis, API reference, security considerations, CI/CD pipeline design.

If you're another SA picking this up, you'd start at the README, run `uv sync`, run `uv run pytest`, see 53 tests pass, and know exactly where everything lives."

[Switch back to terminal]

---

## 4. Key Decisions — Why I Built It This Way (2 minutes)

"A couple of decisions worth calling out.

Why Step Functions Express instead of just calling Lambdas directly? Because I get parallel execution with per-branch timeout, visible execution history for debugging, and the customer can see exactly which backend failed without reading logs. The trade-off is about 50-100 milliseconds of orchestration overhead, but that's negligible when backends take 100-200 milliseconds each.

Why DynamoDB instead of ElastiCache for the cache? Because it's serverless. No cluster to manage. During auction off-season, cost drops to near zero. The 30-day TTL means most VINs only get decoded once. The trade-off is it's a few milliseconds slower than Redis — but when your backends are taking 200 milliseconds, saving 2 milliseconds on cache reads doesn't matter.

Why separate Lambda per mock backend instead of one Lambda with routing? Because it mirrors the real deployment topology. Each backend fails independently. Each can be replaced independently. RapidForge swaps one at a time. If I'd combined them into one function, the integration path would be less clear."

---

## 5. Deployment Demo (2-3 minutes)

"Let me show this actually deployed and running in the sandbox account.

[show terminal — already deployed, or show the tail of cdk deploy output]

The deployment is three commands from the README:
- `uv sync --all-extras` — installs dependencies
- `uv run pytest tests/` — 53 tests pass locally
- `cd infra && cdk deploy` — provisions everything in the sandbox

It's deployed now. Let me hit the live API..."

[run: bash scripts/test-deployed-api.sh]

"So Test 1 — I send a Tesla VIN, I get back the full decode. Year, make, model, EV detected, trim data, recalls, valuation. All from the live API Gateway endpoint in us-east-1.

Test 2 — Ford VIN with mileage and condition. Now I get wholesale, retail, trade-in values based on those parameters.

Test 3 — invalid VIN. I get a 400 back with a clear error message telling me what's wrong. No stack trace, no internal details leaked.

Test 4 — same thing via GET with the VIN in the path. Same result.

Test 5 — I hit it without an API key. 403 Forbidden. API key auth is enforced.

[Switch to browser — show CloudWatch dashboard]

And here's the CloudWatch dashboard — I can see the requests coming in, latency percentiles, error rate, per-backend duration. This is what the ops team monitors day to day.

[Switch back to terminal]

Teardown is `cd infra && uv run --project .. cdk destroy` — everything has DESTROY removal policy, nothing orphaned."

---

## 6. Graceful Degradation (1 minute)

"One thing I want to highlight — when a backend fails, the system doesn't fail. If NHTSA is down, you still get trim data, recall data, and valuation. The response includes a `degradation_flags` array that tells you exactly what's missing. The frontend can show 'valuation unavailable' instead of a blank screen.

I also added retry with exponential backoff for the transient backends — NHTSA and recall both have documented failure rates. Three attempts, 100-200-400 millisecond backoff. If all three fail, graceful degradation kicks in."

---

## 7. Security (1 minute)

"For security — I ran the Holmes scan with the HolmesCDE baseline. Zero findings from Bandit, Semgrep, Checkov, cfn-guard, and ACAT. Zero malware findings.

A few things worth noting: there are no secrets anywhere in the code. API keys are provisioned by CDK, not hardcoded. IAM roles follow least privilege — each Lambda only gets the grants it needs. S3 blocks all public access. All data is synthetic — no real customer information was used at any point.

I documented the known security considerations in a dedicated file — threat model, input validation approach, what production would add like WAF and Cognito."

---

## 8. Quality (1 minute)

"Holmes quality scan with the CDE Evaluation Rubric — I went through multiple iterations to get it clean. The scan covers 11 dimensions: code readability, structure, error handling, IaC quality, architecture, testing, README, deployment guide, ADRs, cost analysis, and runtime efficiency.

The main things I had to fix were: extracting magic numbers to named constants, adding a service layer so the handler stays thin, adding logging instead of silent exception swallowing, and parameterizing the CDK stack so config isn't hardcoded.

The final scan shows exemplary or acceptable across all dimensions."

---

## 9. Continuation Value (1 minute)

"The key question: can Diane's team and RapidForge take this forward without me?

Yes. Here's how:
- RapidForge gets the integration guide — it tells them exactly how to replace each mock. Same interface contract, swap the implementation.
- Diane gets the test suite — she can re-run it anytime against RapidForge's integration to verify they didn't break anything.
- The patterns transfer — if they need a fifth backend tomorrow, they add a Lambda, add a branch to the Step Functions parallel state, done. No architecture change.
- The operational runbook tells whoever's on call what the alarms mean and what to do when something breaks."

---

## 10. Trade-offs and What I'd Do Differently (30 seconds)

"A couple of things I'd change with more time:
- I'd add a proper `.drawio` architecture diagram instead of ASCII art
- The retry logic is simple — production might want a circuit breaker that opens after repeated failures instead of retrying every request
- The cost analysis assumes 80% cache hit rate — that needs validation with real traffic patterns

But for a one-week sandbox prototype that demonstrates the architecture and gives RapidForge a clear integration path, I'm confident this delivers what was scoped."

---

## Close (15 seconds)

"That's the VIN decoder module. Scope doc committed to this, code delivers exactly this, customer can take it forward. Happy to answer any questions."

---

## Commands to Run On Camera (Quick Reference)

All from: `cd /Users/svguru/CDE/dealer-tech-vin-module`

```bash
# Show tests passing
uv run pytest tests/ -v

# Hit the live deployed API (5 tests)
bash scripts/test-deployed-api.sh
```

That's it. Two commands. Rest is narration + showing code in VS Code + CloudWatch in browser.
