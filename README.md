# Multi-Provider FinOps AI Router & Enterprise Use-Case Intake Control Plane

A production **Multi-Provider LLM FinOps Gateway & Enterprise Agent Control Plane** built with **FastAPI**, **Pydantic**, **`jsonschema`**, **PostgreSQL (`psycopg`) / SQLite atomic budget ledgers**, **AWS Bedrock Converse (`boto3`)**, **Google Vertex AI (`google-genai`)**, **OpenAI (`openai`)**, **Langfuse v3**, **OpenTelemetry**, **Docker**, and **Terraform**.

Designed for enterprise AI Transformation and FinOps engineering teams qualifying and operating multi-step agent workloads at scale:
- **Use-Case Intake & Feasibility Qualification (`POST /api/intake`)**: Scores proposed AI workloads (0–100) across monthly volume, unit-economics savings vs. flagship baselines, p95 latency SLA compliance, PII/zero-retention VPC constraints, and golden evaluation readiness before committing API spend.
- **Multi-Provider Cloud AI Normalization (`backend/app/providers.py`)**: Normalizes structured JSON completions across **AWS Bedrock Converse** (`us.amazon.nova-lite-v1:0`, `us.anthropic.claude-sonnet-4-6`, `us.anthropic.claude-haiku-4-5-20251001-v1:0`), **Google Vertex AI** (`google-genai`), and **OpenAI** (`openai`) behind a single `POST /v1/run` contract.
- **Tiered Complexity Routing + `jsonschema` Escalation (`backend/app/router.py`)**: Routes `extract`, `classify`, `format`, and `triage` tasks to the fast tier (`us.amazon.nova-lite-v1:0`, \$0.06/\$0.24 per 1M tokens) and `synthesize`, `analyze`, and `contract_review` tasks to the flagship tier (`us.anthropic.claude-sonnet-4-6`, \$3.00/\$15.00 per 1M tokens). Every response is validated with `jsonschema.validate(parsed, task_schema)`; any fast-tier JSON parse or schema failure triggers an automatic 1× escalation to the flagship tier with full cost and escalation-reason attribution.
- **Atomic Per-Workflow USD Budget Ceilings (`backend/app/budget_store.py`)**: Implements the `workflow_budgets` table with atomic conditional `UPDATE workflow_budgets SET reserved_usd = reserved_usd + %s ... WHERE (spent_usd + reserved_usd + %s) <= cap_usd RETURNING ...` (PostgreSQL via `psycopg` when `DATABASE_URL` is configured, with `BEGIN IMMEDIATE` SQLite parity fallback). Exhausted ceilings abort pre-call with **`HTTP 402 Payment Required`**, eliminating runaway agent loops before token spend occurs; actual token cost is reconciled atomically post-call.
- **60-Second Sliding-Window Circuit Breaker (`backend/app/circuit_breaker.py`)**: Tracks rolling 60-second `(timestamp, is_error)` outcomes per provider (`min_calls=10`, `error_threshold=20%`, `cooldown_seconds=30s`). Trips `CLOSED → OPEN` on `429`/`5xx` bursts, probes `HALF_OPEN` after 30s, and fails over cleanly across `bedrock → vertex → openai`.
- **Langfuse v3 & OpenTelemetry Observability (`backend/app/telemetry.py`)**: Emits `langfuse.Langfuse.start_as_current_observation(..., as_type="generation")` spans alongside OpenTelemetry GenAI semantic attributes (`gen_ai.*`, `finops.*`) and OTLP JSON export (`GET /api/traces`).

---

## System Architecture

![Architecture Diagram](./docs/architecture.svg)

> Full **Business Context**, **Request/Escalation/Failover Sequence**, and **Observability Data-Flow** Mermaid diagrams are documented in [`ARCHITECTURE.md`](./ARCHITECTURE.md). Editable diagram source: [`docs/architecture.excalidraw`](./docs/architecture.excalidraw).

---

## 1. Live AWS Bedrock Converse 50-Task Benchmark (`us-west-2`)

All metrics in this section come exclusively from **100 real, live AWS Bedrock Converse API calls** executed via [`benchmarks/run_benchmark.py --live`](./benchmarks/run_benchmark.py) against [`benchmarks/tasks_50.jsonl`](./benchmarks/tasks_50.jsonl) (**30 fast-tier tasks**: 10 `extract`, 8 `classify`, 6 `triage`, 6 `format` + **20 complex flagship-tier tasks**: 8 `contract_review`, 6 `analyze`, 6 `synthesize`) in `us-west-2`. Every raw Bedrock response, token count, latency measurement, and deterministic ground-truth score is archived in [`benchmarks/live_bedrock_run.jsonl`](./benchmarks/live_bedrock_run.jsonl) and aggregated in [`benchmarks/results.json`](./benchmarks/results.json).

- **Execution Mode**: `live_aws_bedrock_converse` (`us-west-2`)
- **Models Evaluated**:
  - Fast tier: `us.amazon.nova-lite-v1:0` (\$0.06 / 1M input, \$0.24 / 1M output)
  - Flagship tier: `us.anthropic.claude-sonnet-4-6` (\$3.00 / 1M input, \$15.00 / 1M output)
  - Mid/fallback tier configured: `us.anthropic.claude-haiku-4-5-20251001-v1:0` (\$1.00 / 1M input, \$5.00 / 1M output)
- **Total Live AWS Bedrock Spend (100 calls)**: **\$0.192847 USD**

### Policy Comparison (50 Enterprise Tasks — Real Live AWS Bedrock Converse)

| Routing Policy | Total Cost (50 Tasks) | Cost / 1k Workflows | Cost Delta | p50 Latency | p95 Latency | Field Accuracy | Exact Task Pass | `jsonschema` Valid | Escalations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **All-Flagship** (`us.anthropic.claude-sonnet-4-6`, 50/50) | \$0.120840 | \$2.417 | Baseline | 1,591.43 ms | 4,386.63 ms | 94.10% | 84.00% (42/50) | 100.0% (50/50) | 0 |
| **Tiered Router** (`nova-lite` 30 + `sonnet-4-6` 20) | **\$0.072007** | **\$1.440** | **-40.41%** | **1,274.30 ms (-19.93%)** | **4,184.21 ms (-4.61%)** | **92.60% (-1.50%)** | **80.00% (40/50)** | **100.0% (50/50)** | **0** |
| *Fast-Tier 30-Task Subset Only* (`nova-lite` vs `sonnet-4-6`) | \$0.000862 | \$0.029 | **-98.27%** | 1,256.02 ms | 1,950.19 ms | 95.83% | 86.67% (26/30) | 100.0% (30/30) | 0 |

### Per-Task-Type Live Breakdown

| Task Type | Routed Tier | Tasks | Flagship Cost | Tiered Cost | Cost Reduction | Flagship Field Acc | Tiered Field Acc | Delta | p95 Latency (Flagship → Tiered) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `extract` | fast (`nova-lite`) | 10 | \$0.020844 | \$0.000359 | **-98.28%** | 98.33% | **98.33%** | **0.00%** | 1,936.65 → 1,950.19 ms |
| `classify` | fast (`nova-lite`) | 8 | \$0.009813 | \$0.000177 | **-98.20%** | 95.83% | **95.83%** | **0.00%** | 2,410.81 → 1,319.37 ms |
| `format` | fast (`nova-lite`) | 6 | \$0.011415 | \$0.000185 | **-98.38%** | 100.00% | **100.00%** | **0.00%** | 1,461.38 → 1,312.97 ms |
| `triage` | fast (`nova-lite`) | 6 | \$0.007668 | \$0.000141 | **-98.16%** | 100.00% | 87.50% | -12.50% | 2,483.37 → 2,127.08 ms |
| `contract_review` | flagship (`sonnet-4-6`) | 8 | \$0.045837 | \$0.046107 | -0.59% | 79.38% | 79.38% | 0.00% | 5,448.64 → 4,632.61 ms |
| `analyze` | flagship (`sonnet-4-6`) | 6 | \$0.013407 | \$0.013182 | 1.68% | 90.00% | 90.00% | 0.00% | 3,453.90 → 2,240.42 ms |
| `synthesize` | flagship (`sonnet-4-6`) | 6 | \$0.011856 | \$0.011856 | 0.00% | 96.67% | 96.67% | 0.00% | 1,646.57 → 1,965.50 ms |

> **Engineering Takeaway**: Across `extract`, `classify`, and `format` (24 tasks), `us.amazon.nova-lite-v1:0` matched `us.anthropic.claude-sonnet-4-6` with **0.00% accuracy loss** at **-98.27% lower token cost** and **100.0% first-attempt `jsonschema` validity**. Overall blended p50 latency dropped **-19.93%** while blended p95 dropped **-4.61%** because the 20 complex multi-clause `contract_review`/`analyze`/`synthesize` tasks dominate the top 5% tail and remain pinned to `us.anthropic.claude-sonnet-4-6`. On `triage`, 2 severity-tier edge disagreements produced a -12.5% subset delta (-1.50% blended), demonstrating why production FinOps gateways pair tiered routing with per-task-type evaluation gates and automated `jsonschema` escalation.

---

## 2. Controlled Fault-Injection Resilience Tests (Separated from Live LLM Metrics)

Resilience guardrails are verified independently via controlled fault injection in `benchmarks/run_benchmark.py` and `tests/test_v1_gateway.py`:

| Controlled Test | Parameters & Injected Fault | Verified Outcome |
| --- | --- | --- |
| **Sliding-Window 429 Burst Failover** | 50 burst workflows @ 65% injected `HTTP 429`; 60s window, `min_calls=10`, `error_threshold=20%`, `cooldown=30s`; chain `bedrock → vertex → openai` | **100.0% recovery** (50/50 workflows); 25 injected 429s handled + 554 circuit-open skips; burst p95 **1,839.37 ms** |
| **Atomic `workflow_budgets` Ceiling (`HTTP 402`)** | `cap_usd = $0.0005`, post-step-1 `spent_usd = $0.00032`, next step requests `$0.00040`; plus 20-thread concurrency race (`$0.004 × 20` vs `$0.020` cap) | **`HTTP 402 Payment Required`** pre-call abort with **\$0.00 overrun**; exactly 5/20 concurrent reservations granted |
| **`jsonschema` Fast → Flagship Escalation** | Scripted malformed non-JSON and schema-violating fast-tier outputs against strict Draft-7 JSON Schema | Automatic 1× escalation to `us.anthropic.claude-sonnet-4-6`, `escalated=True`, `escalation_reason` logged, `schema_valid=True` |

---

## Quickstart

### 1. Install Dependencies & Run Offline Test Suite + Verification

```bash
pip install -r requirements.txt
pytest -v
python3 benchmarks/run_benchmark.py --verify
```

### 2. Re-Run the Live AWS Bedrock Converse 50-Task Benchmark

```bash
eval "$(aws configure export-credentials --profile portfolio --format env)"
export AWS_REGION=us-west-2
python3 benchmarks/run_benchmark.py --live --max-workers 3
```

### 3. Run the FastAPI Gateway Locally or via Docker

```bash
# FastAPI ASGI server (http://localhost:8000/docs)
uvicorn backend.app.main:app --reload --port 8000

# Example structured /v1/run call
curl -s http://localhost:8000/v1/run \
  -H "Content-Type: application/json" \
  -d '{
    "workflow_id": "wf-demo-001",
    "task_type": "extract",
    "prompt": "Invoice INV-2026-8841 from Northstar Cloud Systems, PO-77310, Total $22,750.00 USD.",
    "output_schema": {
      "type": "object",
      "properties": {"invoice_number": {"type": "string"}, "total_due": {"type": "number"}},
      "required": ["invoice_number", "total_due"]
    },
    "budget_cap_usd": 0.05
  }' | jq .

# Or build & run container
docker build -t finops-ai-router .
docker run -p 8000:8000 -e AWS_REGION=us-west-2 finops-ai-router
```

### 4. Provision Infrastructure with Terraform

```bash
cd infra && terraform init && terraform plan
```

---

## Repository Structure

```text
finops-ai-router/
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI gateway (/v1/run, /v1/health, /api/*)
│   │   ├── router.py           # Tiered router, 1x jsonschema escalation, failover orchestration
│   │   ├── budget_store.py     # Atomic workflow_budgets (PostgreSQL psycopg + SQLite BEGIN IMMEDIATE -> HTTP 402)
│   │   ├── circuit_breaker.py  # 60s sliding-window circuit breaker (min 10 calls, >20% err, 30s cooldown)
│   │   ├── providers.py        # Unified AWS Bedrock Converse (boto3), Vertex AI (google-genai), OpenAI adapters
│   │   ├── schema_validator.py # jsonschema Draft-7 validation & JSON extraction
│   │   ├── telemetry.py        # Langfuse v3 SDK observations + OpenTelemetry GenAI spans & OTLP export
│   │   ├── evaluator.py        # Enterprise Use-Case Intake feasibility scorer
│   │   └── schemas.py          # Shared domain models and routing contracts
│   └── lambda_handler.py       # AWS Lambda Function URL adapter serving /v1/* and /api/*
├── benchmarks/
│   ├── tasks_50.jsonl          # 50 enterprise tasks (30 fast-tier, 20 flagship-tier) with JSON Schemas & ground truth
│   ├── run_benchmark.py        # --live AWS Bedrock Converse benchmark & --verify offline CI suite
│   ├── live_bedrock_run.jsonl  # 100 raw live AWS Bedrock Converse response traces
│   └── results.json            # Aggregated live Bedrock Pareto metrics + controlled 429/402 fault tests
├── infra/
│   ├── main.tf                 # Root Terraform entrypoint
│   └── terraform/              # AWS CloudFront OAC (/v1/*, /api/*), S3, Lambda URL, DynamoDB, Bedrock IAM
├── web/
│   └── index.html              # Cobalt Blueprint interactive console & live benchmark explorer
├── tests/
│   ├── test_v1_gateway.py      # /v1/run, jsonschema escalation, HTTP 402 concurrency, 60s sliding-window failover
│   ├── test_router.py          # Complexity routing, token/budget caps, telemetry & intake tests
│   └── test_api.py             # FastAPI TestClient & Lambda Function URL integration tests
├── ARCHITECTURE.md             # Business Context, Sequence & Data-Flow Mermaid diagrams
├── Dockerfile                  # Production Python 3.12 FastAPI container image
└── .github/workflows/ci.yml    # GitHub Actions CI (pytest + --verify + frontend build)
```
