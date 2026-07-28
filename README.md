# AnyCompany Dealer Tech — VIN Decoder Module

A reliable VIN decoder module that parses, validates, and enriches Vehicle Identification Numbers by orchestrating 4 backend services in parallel. Built for RapidForge to integrate into their production VIN decode solution.

## Architecture

```
                          ┌─────────────────┐
                          │  API Gateway    │
                          │  (REST + API Key)│
                          └────────┬────────┘
                                   │
                          ┌────────▼────────┐
                          │  Step Functions  │
                          │  (Express)       │
                          └────────┬────────┘
                                   │
              ┌────────────────────┼────────────────────┐
              │                    │                     │
    ┌─────────▼──────┐  ┌────────▼────────┐  ┌────────▼───────┐
    │  Orchestrator   │  │   DynamoDB      │  │  EventBridge   │
    │  Lambda         │  │   (Cache + TTL) │  │  (Decode Events)│
    └────────┬────────┘  └─────────────────┘  └────────────────┘
             │
    ┌────────┴────────────────────────────────┐
    │         Parallel Backend Calls           │
    ├──────────┬──────────┬──────────┬────────┤
    │          │          │          │        │
┌───▼───┐ ┌───▼───┐ ┌───▼────┐ ┌───▼─────┐
│ NHTSA │ │ Trim/ │ │Recall/ │ │ Market  │
│ vPIC  │ │Package│ │Safety  │ │Valuation│
│ Mock  │ │ Mock  │ │ Mock   │ │  Mock   │
└───────┘ └───────┘ └────────┘ └─────────┘
```

**Components:**
- **VIN Decoder Core** — Parses and validates VINs with full edge case coverage (check digit, WMI, model year, EV detection, fleet detection)
- **Orchestrator Lambda** — Calls 4 backends in parallel, aggregates results, handles failures gracefully
- **4 Mock Backends** — Lambda functions returning synthetic data with configurable latency and failure injection
- **DynamoDB** — Decode result cache with TTL
- **EventBridge** — Publishes decode events for downstream consumers
- **Step Functions** — Express workflow orchestrating parallel backend calls
- **CloudWatch Dashboard** — Latency, error rate, cache hits, per-backend health

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (Python package manager — handles Python version + dependencies)
- AWS CDK CLI v2 (`npm install -g aws-cdk`)
- AWS credentials configured for the sandbox account
- Node.js 18+ (for CDK)

## Quick Start

```bash
# Clone and set up
cd dealer-tech-vin-module

# Install dependencies (uv handles Python 3.12 automatically)
uv sync --all-extras

# Run tests (53 tests, <1 second)
uv run pytest tests/ -v

# Deploy to sandbox
cd infra
uv run pip install -r requirements.txt
cdk bootstrap   # first time only
cdk deploy

# Test the deployed API
curl -X POST https://<api-url>/decode \
  -H "x-api-key: <your-key>" \
  -H "Content-Type: application/json" \
  -d '{"vin": "1FAHP3F29CL123456", "mileage": 45000, "condition": "good"}'
```

## Project Structure

```
dealer-tech-vin-module/
├── src/
│   ├── vin_decoder/           # Core VIN parsing and validation
│   │   ├── __init__.py
│   │   ├── constants.py       # WMI registry, year codes, transliteration
│   │   ├── validator.py       # Check digit, character set, length validation
│   │   ├── parser.py          # WMI/VDS/VIS section extraction
│   │   └── decoder.py         # Structure decode, EV/fleet detection, confidence
│   ├── mock_backends/         # 4 simulated backend services
│   │   ├── nhtsa_vpic.py      # Vehicle specs (200ms, 5% failure rate)
│   │   ├── trim_package.py    # Trim/features (50ms, always available)
│   │   ├── recall_safety.py   # Recalls/ratings (150ms, 3% failure rate)
│   │   └── market_valuation.py # Pricing (100ms, always available)
│   └── orchestrator/          # Request orchestration
│       └── handler.py         # Parallel calls, aggregation, degradation
├── infra/                     # AWS CDK stack (Python)
│   ├── app.py
│   ├── stacks/
│   ├── cdk.json
│   └── requirements.txt
├── tests/
│   ├── unit/                  # 31 unit tests
│   └── integration/           # End-to-end tests against deployed stack
├── data/synthetic/            # 50 synthetic VIN test cases
├── docs/                      # Architecture docs, ADRs
└── pyproject.toml
```

## Configuration

Mock backend behavior is controlled via environment variables:

| Variable | Default | Purpose |
|----------|---------|---------|
| `NHTSA_LATENCY_MS` | 200 | Simulated NHTSA response time |
| `NHTSA_FAILURE_RATE` | 0.05 | Probability of NHTSA returning 503 |
| `TRIM_LATENCY_MS` | 50 | Simulated trim DB response time |
| `RECALL_LATENCY_MS` | 150 | Simulated recall service response time |
| `RECALL_FAILURE_RATE` | 0.03 | Probability of recall service returning 503 |
| `VALUATION_LATENCY_MS` | 100 | Simulated valuation response time |

## Integration Guide (for RapidForge)

Each mock backend has the same interface contract as the real service it replaces. To integrate:

1. **Replace NHTSA mock** — Point to real vPIC API. Same input (VIN), same output shape.
2. **Replace Trim mock** — Query the RDS trim database. Same input (year/make/model), same output shape.
3. **Replace Recall mock** — Connect to recall data source. Same contract.
4. **Replace Valuation mock** — Wire to pricing service. Same contract.

Each swap is independent — replace one at a time while others remain mocked. The test harness validates each swap produces the expected output shape.

## Testing

```bash
# Unit tests (fast, no AWS needed)
uv run pytest tests/unit/ -v

# With coverage
uv run pytest tests/ --cov=src --cov-report=term-missing

# Lint
uv run ruff check src/ tests/

# Type check
uv run mypy src/
```

## Teardown

```bash
cd infra
cdk destroy
```

All resources have DESTROY removal policy — nothing orphaned after teardown.

## Design Decisions

| Decision | Rationale |
|----------|-----------|
| Step Functions (Express) over direct Lambda invoke | Built-in parallel execution, per-branch timeout, visible execution history |
| DynamoDB over ElastiCache for cache | Serverless, no cluster management, native TTL, cost-efficient at this scale |
| EventBridge over SNS | Schema registry, filtering rules, easy to add consumers without touching decode |
| Separate Lambda per mock backend | Independent failure injection, mirrors real deployment topology, clear swap path |
| Python over Java | Faster cold starts for Lambda, CDK consistency, Diane's team is Python-first |

## Boundaries

- Sandbox environment only — no production access
- All data is synthetic — no real customer or dealer information
- Mock backends only — no live NHTSA API calls
- RapidForge owns production rollout using the integration guide
