# Architecture — Multi-Provider FinOps AI Router

This document defines the **Business Context**, **Request & Failover Sequence**, and **Telemetry Data-Flow** architectures for the **Multi-Provider FinOps AI Router**, an enterprise LLM control plane built with **FastAPI**, **Pydantic**, **`jsonschema`**, **PostgreSQL (`psycopg`) / SQLite atomic budgets**, **AWS Bedrock Converse (`boto3`)**, **Google Vertex AI (`google-genai`)**, **OpenAI (`openai`)**, **Langfuse v3**, **OpenTelemetry**, **Docker**, and **Terraform**.

## 1. Business Context Architecture

Enterprise AI engineering programs run heterogeneous production workloads—high-volume structured extraction, ticket classification, triage, and schema formatting alongside high-stakes contract review, regulatory compliance analysis, and multi-document synthesis. Sending every step to a flagship model (`us.anthropic.claude-sonnet-4-6` at \$3.00/\$15.00 per 1M tokens) inflates spend and p95 latency, whereas unguarded fast-tier routing (`us.amazon.nova-lite-v1:0` at \$0.06/\$0.24 per 1M tokens) risks schema drift or missed reasoning clauses without automated escalation and atomic per-workflow spend ceilings.

```mermaid
flowchart LR
    U["Enterprise AI Applications & FinOps Teams"] --> CF["Amazon CloudFront + SigV4 OAC (HTTPS)"]
    CF -->|"/"| S3["Private S3 Bucket (Cobalt Blueprint Console)"]
    CF -->|"/v1/* & /api/*"| GW["FastAPI Service / AWS Lambda API Origin"]

    subgraph CORE["FinOps Control Plane (backend/app)"]
        RT["Tiered Complexity Router (Fast vs Flagship)"]
        BDG["Atomic workflow_budgets Gate (PostgreSQL / SQLite -> HTTP 402)"]
        CB["60s Sliding-Window Circuit Breaker (min 10 calls, >20% err, 30s cooldown)"]
        SCH["jsonschema Validator + 1x Fast->Flagship Escalation"]
        RT --> BDG --> CB --> SCH
    end

    GW --> CORE

    CB -->|"Primary (Tier 1)"| BED["AWS Bedrock Converse (Nova Lite · Claude Sonnet 4.6 · Haiku 4.5)"]
    CB -->|"Failover (Tier 2)"| VTX["Google Vertex AI (google-genai: Gemini 2.5 Flash · Pro)"]
    CB -->|"Failover (Tier 3)"| OAI["OpenAI (openai: GPT-4.1 Mini · GPT-4.1)"]

    BDG -->|"Conditional UPDATE ... RETURNING"| PG["PostgreSQL workflow_budgets / SQLite Parity"]
    CORE -->|"Generation Observations + gen_ai.* Spans"| LF["Langfuse v3 + OpenTelemetry OTLP"]
```

## 2. Request, Budget Ceiling, `jsonschema` Escalation & Circuit-Breaker Sequence

Every `POST /v1/run` request follows a strict pre-call atomic reservation, sliding-window provider failover, post-call token cost reconciliation, and automated 1x `jsonschema` escalation path:

```mermaid
sequenceDiagram
    participant Client as Agent / Application Client
    participant API as FastAPI Gateway (/v1/run)
    participant Budget as PostgreSQL workflow_budgets
    participant CB as 60s Sliding-Window Breaker
    participant Bedrock as AWS Bedrock Converse
    participant Peer as Vertex AI / OpenAI Failover
    participant Schema as jsonschema Validator
    participant LF as Langfuse v3 / OpenTelemetry

    Client->>API: POST /v1/run (workflow_id, task_type, prompt, output_schema, budget_cap_usd)
    API->>API: select_structured_tier(task_type) -> fast (extract/classify/triage/format) or flagship

    API->>Budget: UPDATE workflow_budgets SET reserved_usd = reserved_usd + est WHERE spent + reserved + est <= cap
    alt 0 rows updated (ceiling breached)
        Budget-->>API: BudgetCeilingExceededError
        API-->>Client: HTTP 402 Payment Required (zero upstream token spend)
    else Reservation granted
        Budget-->>API: Reservation committed
    end

    API->>CB: allow_request("bedrock") [60s window, min_calls=10, err>20%, cooldown=30s]
    alt Bedrock Circuit CLOSED / HALF_OPEN
        API->>Bedrock: converse(modelId=us.amazon.nova-lite-v1:0)
        alt HTTP 429 / 5xx Burst
            Bedrock-->>API: ThrottlingException / 5xx
            API->>CB: record_error(429) -> trips OPEN when calls >= 10 & err > 20%
            API->>Peer: failover bedrock -> vertex -> openai
            Peer-->>API: 200 OK (tokens, latency, output)
        else 200 OK
            Bedrock-->>API: 200 OK (real inputTokens, outputTokens, text)
            API->>CB: record_success("bedrock")
        end
    else Bedrock Circuit OPEN
        API->>Peer: circuit_open_skip -> invoke Vertex AI / OpenAI directly
        Peer-->>API: 200 OK
    end

    API->>Budget: Reconcile actual token spend (reserved_usd -= est, spent_usd += actual)
    API->>Schema: jsonschema.validate(parsed_json, output_schema)

    alt Fast tier failed JSON parse or jsonschema validation
        Schema-->>API: SchemaValidationError (escalated=True, escalation_reason)
        API->>Budget: Atomic reserve flagship estimated cost
        API->>Bedrock: Escalate 1x to us.anthropic.claude-sonnet-4-6
        Bedrock-->>API: 200 OK (schema-valid flagship response)
        API->>Budget: Reconcile flagship actual token cost
    end

    API->>LF: Record Langfuse v3 generation observation + OTel gen_ai.* span
    API-->>Client: 200 OK (output_json, schema_valid, escalated, cost_usd, budget, trace_id)
```

## 3. Data-Flow & Observability Pipeline

```mermaid
flowchart TD
    DS["50-Task Enterprise Dataset (benchmarks/tasks_50.jsonl: 30 Fast · 20 Flagship)"] --> RUN["Live Benchmark Runner (benchmarks/run_benchmark.py --live)"]
    REQ["Live Production Traffic (POST /v1/run)"] --> ROUTE["Tiered Complexity Classifier"]
    RUN --> ROUTE

    ROUTE -->|"extract / classify / triage / format"| FAST["Fast Tier: us.amazon.nova-lite-v1:0 ($0.06 / $0.24 per 1M)"]
    ROUTE -->|"contract_review / analyze / synthesize"| FLAG["Flagship Tier: us.anthropic.claude-sonnet-4-6 ($3.00 / $15.00 per 1M)"]

    FAST --> VAL["jsonschema.validate(parsed, output_schema)"]
    VAL -->|"Invalid JSON / Schema Violation (1x)"| FLAG
    VAL -->|"Schema Valid"| RECON["Atomic Budget Reconcile (workflow_budgets)"]
    FLAG --> RECON

    RECON --> TELEM["Langfuse v3 Observation + OpenTelemetry gen_ai.* Attributes"]
    TELEM --> OTLP["OTLP JSON Export (GET /api/traces)"]
    TELEM --> RAW["Raw Live Traces (benchmarks/live_bedrock_run.jsonl)"]
    RAW --> AGG["Measured Pareto Artifact (benchmarks/results.json -> GET /api/benchmark)"]
```

## 4. Infrastructure & Deployment Topology

- **Containerized API (`Dockerfile`, `docker-compose.yml`)**: Python 3.12 FastAPI + Uvicorn ASGI service configured with PostgreSQL (`DATABASE_URL`), AWS Bedrock Converse (`AWS_REGION=us-west-2`), Google Vertex AI (`GOOGLE_API_KEY` / `GOOGLE_CLOUD_PROJECT`), OpenAI (`OPENAI_API_KEY`), and Langfuse v3 (`LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY`).
- **Serverless Edge Deployment (`infra/main.tf`, `infra/terraform/main.tf`)**: Private S3 static bucket fronted by Amazon CloudFront with SigV4 Origin Access Control (OAC), ordered cache behaviors forwarding `/v1/*` and `/api/*` directly to an AWS Lambda Function URL (`finops-router-api-origin`), least-privilege `bedrock:Converse` IAM policy, and PITR-enabled DynamoDB audit table alongside PostgreSQL `workflow_budgets`.
