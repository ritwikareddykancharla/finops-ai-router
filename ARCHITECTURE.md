# Architecture — Multi-Provider FinOps Router & Enterprise Agent Intake Sandbox

This document describes the system architecture, circuit-breaker failover sequence, telemetry data flow, and AWS Infrastructure-as-Code layout for the **Multi-Provider FinOps AI Router**.

## 1. Business Context Architecture

Enterprise AI Transformation programs run heterogeneous agent workflows (extraction, triage, RAG synthesis, SQL/code generation, and multi-step compliance reasoning) across AWS Bedrock, Google Vertex AI, OpenAI, and private Open-Weight endpoints. Routing every step to a frontier model inflates token spend by 4x–15x and slows p95 latency, while routing everything to a lightweight model degrades complex multi-step reasoning accuracy.

```mermaid
flowchart LR
    U["Enterprise AI Intake & FinOps Users"] --> CF["Amazon CloudFront + OAC (HTTPS)"]
    CF -->|"/"| S3["Private S3 Bucket (Ocean Create UI Pro SPA)"]
    CF -->|"/api/*"| LMD["AWS Lambda Function URL / FastAPI Service"]

    subgraph CORE["Tiered FinOps Router Engine"]
        CLS["Step Complexity Classifier"]
        BDG["Hard USD & Token Budget Gate"]
        CB["Circuit-Breaker & 429 Failover"]
        CLS --> BDG --> CB
    end

    LMD --> CORE

    CB -->|"Frontier / Lightweight"| BED["AWS Bedrock (Claude 3.5 Sonnet · Nova Lite)"]
    CB -->|"Frontier / Lightweight"| VTX["Google Vertex AI (Gemini 2.5 Pro · Flash)"]
    CB -->|"Frontier / Lightweight"| OAI["OpenAI (GPT-4.1 · GPT-4.1 Mini)"]
    CB -->|"Balanced / Provisioned Standby"| OPW["Open-Weight VPC (Qwen3-32B · Llama 3.3 70B)"]

    CORE -->|"W3C Spans + gen_ai.*"| OTEL["OpenTelemetry / LangFuse Collector"]
    CORE -->|"Per-Workflow Spend Ledger"| DDB["Amazon DynamoDB (PAY_PER_REQUEST)"]
```

## 2. Circuit-Breaker & 429 Exponential-Backoff Failover Sequence

Each model provider maintains an independent sliding-window circuit breaker (`CLOSED` → `OPEN` → `HALF_OPEN`). During rate-limit bursts (`HTTP 429`), the router applies bounded jittered exponential backoff, opens unhealthy circuits after two consecutive 429s, fails over immediately to healthy peer providers in the same quality tier, and falls back to a provisioned Open-Weight standby pool to achieve **100.0% burst recovery**.

```mermaid
sequenceDiagram
    participant Client as Intake UI / Agent Client
    participant Router as FinOpsRouter
    participant Guard as Budget Guardrail
    participant Primary as Primary Provider (Bedrock)
    participant Peer as Peer Provider (Vertex AI / OpenAI)
    participant Standby as Provisioned Open-Weight Standby
    participant OTel as OTel / LangFuse Collector

    Client->>Router: POST /api/route (workflow steps, budget_cap_usd, 429_rate)
    Router->>Router: classify_step_complexity() -> tier (lightweight / balanced / frontier)
    Router->>Guard: verify remaining USD & token cap
    alt Exceeds USD Cap (downgrade allowed)
        Guard-->>Router: Downgrade candidate chain to budget-safe tier
    else Within Budget
        Guard-->>Router: Approved candidate chain
    end

    Router->>Primary: invoke(step, attempt=1)
    Primary-->>Router: HTTP 429 ThrottlingException
    Router->>Router: Jittered exponential backoff (65ms * 2^k) + record_429()
    Router->>Primary: invoke(step, attempt=2)
    Primary-->>Router: HTTP 429 -> Circuit Breaker transitions to OPEN (15s cooldown)

    Router->>Peer: failover_next_provider(step)
    alt Peer Healthy
        Peer-->>Router: 200 OK (tokens, latency, output)
    else All Cloud Peers Throttled
        Router->>Standby: provisioned_standby_recovered(qwen3-32b)
        Standby-->>Router: 200 OK (guaranteed capacity)
    end

    Router->>OTel: emit StepTraceSpan (trace_id, cost_usd, quality_score, failover_events)
    Router-->>Client: RouteResponse (total_cost, savings_pct, spans, circuit_snapshot)
```

## 3. Data-Flow & OpenTelemetry / LangFuse Telemetry Pipeline

```mermaid
flowchart TD
    IN["Workflow Prompt or 50-Task Benchmark Suite"] --> DEC["3-Step Workflow Decomposer (Triage -> Core -> Format)"]
    DEC --> CLF["Complexity Scorer (0.08 - 0.98)"]
    CLF -->|"< 0.50"| L["Lightweight Tier (Nova Lite / Gemini Flash)"]
    CLF -->|"0.50 - 0.74"| B["Balanced Tier (Qwen3-32B / Llama 3.3 70B)"]
    CLF -->|">= 0.74"| F["Frontier Tier (Claude 3.5 Sonnet / Gemini Pro / GPT-4.1)"]

    L --> EXEC["Provider Adapter (Bedrock Converse Live or Deterministic Sim)"]
    B --> EXEC
    F --> EXEC

    EXEC --> EVAL["Quality Rubric Evaluator (Structural + Complexity-Adjusted Accuracy)"]
    EVAL --> SPAN["OpenTelemetry GenAI Span + LangFuse Generation Metadata"]
    SPAN --> OTLP["OTLP JSON Export (/api/traces)"]
    SPAN --> JSON["Benchmark Artifact (benchmarks/results.json)"]
```

## 4. Production Deployment & Zero-Bloat Lambda Architecture

- **Frontend (`frontend/`)**: Vite + React 19 + TypeScript + Create UI Pro (`data-theme="ocean"`), built into `frontend/dist/` and synced to a private S3 bucket fronted by CloudFront Origin Access Control (SigV4 OAC).
- **Backend Dual-Runtime (`backend/`)**:
  - `backend/app/main.py`: Full FastAPI + Pydantic + OpenAPI server for local development, Docker containers, and Kubernetes/ECS deployments.
  - `backend/lambda_handler.py`: Pure Python stdlib + `boto3` AWS Lambda Function URL handler sharing the exact core routing, evaluation, and telemetry engine from `backend/app/` with zero heavy wheel bloat, mounted behind CloudFront `/api/*`.
- **Infrastructure as Code (`infra/terraform/`)**: Provisions S3 private bucket, CloudFront distribution + OAC, Lambda Function URL + dual invocation permissions, DynamoDB workflow budget ledger with PITR + TTL, and scoped IAM permissions for `bedrock:Converse`.
