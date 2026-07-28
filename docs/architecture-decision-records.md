# Architecture Decision Records

## ADR-001: Step Functions Express Workflow for Backend Orchestration

**Status:** Accepted

**Context:** The orchestrator must call 4 backends in parallel with per-backend timeout and error handling. Options considered:
1. Direct Lambda-to-Lambda invocation with ThreadPoolExecutor
2. Step Functions Standard Workflow
3. Step Functions Express Workflow

**Decision:** Step Functions Express Workflow

**Rationale:**
- Built-in parallel state with per-branch timeout and retry
- Execution history visible in console for debugging
- Express mode: synchronous, sub-second pricing, fits request/response pattern
- Standard mode would work but adds unnecessary state persistence cost

**Trade-offs:**
- ~50-100ms orchestration overhead vs direct invocation
- Accepted because: observability + error isolation > raw latency savings
- Express workflows have 5-minute max duration (sufficient — our timeout is 3s per backend)

---

## ADR-002: DynamoDB for Decode Result Cache

**Status:** Accepted

**Context:** The current system uses ElastiCache Redis (2x r6g.large). Options for the modernized cache:
1. ElastiCache Redis (same as current)
2. DynamoDB with TTL
3. DAX (DynamoDB Accelerator)

**Decision:** DynamoDB with TTL attribute

**Rationale:**
- Serverless — no cluster to manage, no capacity planning
- Native TTL eviction — set expiration per item, DynamoDB handles cleanup
- On-demand pricing — cost scales to zero when idle (auction off-season)
- Consistent single-digit-ms reads for cache hits
- Aligns with modernization goal: reduce operational surface

**Trade-offs:**
- Not as fast as Redis for sub-ms reads (DynamoDB is 1-5ms vs Redis <1ms)
- Accepted because: the 2-4ms difference is negligible against 200ms+ backend calls
- DAX would add sub-ms reads but also adds a cluster to manage — contradicts serverless goal

---

## ADR-003: EventBridge for Decode Event Publishing

**Status:** Accepted

**Context:** Decode events need to reach downstream consumers (analytics, audit trail, future ML pipeline). Options:
1. SNS
2. SQS
3. EventBridge
4. Kinesis

**Decision:** Amazon EventBridge

**Rationale:**
- Schema registry — consumers know the event shape without reading source code
- Content-based filtering — consumers subscribe to specific patterns (e.g., only EVs, only recalls found)
- Diane's team can add consumers (new EventBridge rules) without modifying the decode Lambda
- Archive + replay capability for reprocessing historical decodes

**Trade-offs:**
- Higher per-event cost than SNS ($1/million events vs $0.50)
- Accepted because: decoupling + schema governance > per-event cost at 180 req/sec

---

## ADR-004: Separate Lambda Per Mock Backend

**Status:** Accepted

**Context:** 4 mock backends could be implemented as:
1. One Lambda with route-based dispatch
2. Four separate Lambdas
3. Containers (ECS/Fargate)

**Decision:** Four separate Lambda functions

**Rationale:**
- Mirrors real deployment topology — each real backend is a separate service
- Independent failure injection per backend via environment variables
- Clear integration path: RapidForge replaces one Lambda at a time
- Independent scaling, memory, and timeout per backend
- Makes circuit breaker testing straightforward

**Trade-offs:**
- More Lambda functions to manage (5 total including orchestrator)
- Accepted because: management is trivial via CDK, and the topology clarity is critical for handoff

---

## ADR-005: Python for Lambda Runtime

**Status:** Accepted

**Context:** Current system is Java 11. Options for modernized Lambda runtime:
1. Java 21 (consistency with existing)
2. Python 3.12
3. Node.js 20

**Decision:** Python 3.12

**Rationale:**
- Fastest cold starts for Lambda (100-200ms vs 3-8s for Java)
- CDK is also Python — one language for infra and application
- Diane's team (3 engineers) confirmed Python proficiency
- VIN parsing logic is string manipulation — Python excels at this
- boto3 is the canonical AWS SDK for Python

**Trade-offs:**
- No type safety like Java (mitigated with mypy strict mode and type annotations)
- Different from existing Java codebase (but the existing code is being replaced, not extended)

---

## ADR-006: API Gateway REST API with API Key Auth

**Status:** Accepted

**Context:** Entry point for VIN decode requests. Options:
1. API Gateway REST API
2. API Gateway HTTP API
3. ALB (same as current)

**Decision:** API Gateway REST API with usage plans and API key authentication

**Rationale:**
- Usage plans enable per-dealer throttling (prevent one dealer from consuming all capacity)
- API keys provide backward-compatible auth (existing dealers use API keys)
- Request validation at the gateway layer (reject malformed before hitting Lambda)
- X-Ray integration for end-to-end tracing
- Stage-based deployment enables blue-green cutover from monolith

**Trade-offs:**
- REST API is more expensive than HTTP API ($3.50/million vs $1/million)
- Accepted because: usage plans + request validation + stage deployment are required features not available on HTTP API
