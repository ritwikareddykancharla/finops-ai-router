# Multi-Provider FinOps AI Router & Enterprise Agent Intake Sandbox

A production-ready **Multi-Provider LLM FinOps Control Plane & Enterprise Agent Intake Sandbox** built for enterprise AI Transformation engineering teams. Dynamically routes multi-step agent workflows across **AWS Bedrock**, **Google Vertex AI**, **OpenAI**, and **Open-Weight (vLLM)** endpoints with hard per-workflow USD/token budget guardrails, circuit-breaker HTTP 429 failover, OpenTelemetry/LangFuse trace instrumentation, and an **Ocean-themed Create UI Pro** interactive workbench.


## System Architecture (Excalidraw)

![Architecture Diagram](./docs/architecture.svg)

> Editable Excalidraw source: [`docs/architecture.excalidraw`](./docs/architecture.excalidraw)

## Measured 50-Task Enterprise Benchmark Results

All metrics below are **directly measured** by executing [`benchmarks/run_benchmark.py`](benchmarks/run_benchmark.py) across **50 multi-step enterprise workflows (150 total LLM steps)** spanning 5 categories (`extraction`, `classification`, `rag_synthesis`, `code_sql`, `multi_step_reasoning`) and saved in [`benchmarks/results.json`](benchmarks/results.json).

### Policy Comparison (50 Workflows · 150 Steps)

| Routing Policy | Cost / 1,000 Workflows | Cost Delta vs. Frontier | p50 Latency | p95 Latency | p95 Delta | Avg Quality Score | Quality Delta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **All-Frontier Baseline** (`Claude 3.5 Sonnet`) | $20.383 | Baseline | 4,137.59 ms | 5,773.52 ms | Baseline | 96.40% | Baseline |
| **Tiered FinOps Router** (Multi-Provider) | **$4.779** | **-76.55%** | **1,169.01 ms** | **3,517.17 ms** | **-39.08%** | **95.27%** | **-1.13%** |
| **Lightweight-Only** (`Amazon Nova Lite`) | $0.370 | -98.18% | 996.58 ms | 1,399.82 ms | -75.75% | 92.98% | -3.42% *(88.19% on reasoning)* |

### Multi-Provider Single-Cloud Tiered Comparison

| Cloud Provider | Frontier / 1k Workflows | Tiered / 1k Workflows | Cost Reduction | Tiered p95 Latency | p95 Reduction | Tiered Quality (Delta) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **AWS Bedrock** (`Claude 3.5` + `Nova Lite`) | $20.478 | $9.665 | **-52.80%** | 3,497.09 ms | **-38.36%** | 95.57% (-0.82%) |
| **Google Vertex AI** (`Gemini 2.5 Pro` + `Flash`) | $10.929 | $3.089 | **-71.73%** | 3,689.37 ms | **-33.70%** | 95.40% (-0.97%) |
| **OpenAI** (`GPT-4.1` + `GPT-4.1 Mini`) | $12.297 | $4.511 | **-63.31%** | 3,426.96 ms | **-36.62%** | 95.64% (-0.62%) |

### Resilience & Enterprise ROI Highlights

- **429 Burst Failover Recovery Rate**: **100.0%** (50/50 burst workflows recovered at 65% injected HTTP 429 rate; **112** injected 429 events handled + **435** circuit-breaker short-circuit skips; burst p95 latency **1,794.70 ms**).
- **3-Tier Step Allocation**: **121** lightweight steps (`80.7%`) + **19** balanced open-weight steps (`12.7%`) + **10** frontier reasoning steps (`6.7%`).
- **Projected Monthly Enterprise Savings**: **$61,638.09 / month** across the 50 modeled enterprise intake workloads.

---

## Key Capabilities

1. **Standardized Multi-Provider Adapters (`backend/app/providers.py`)**:
   - AWS Bedrock (`anthropic.claude-3-5-sonnet`, `amazon.nova-lite-v1:0`) with real `boto3` Bedrock Converse API support (`FINOPS_LIVE_BEDROCK=1`) and deterministic simulation fallback when cloud credentials are absent.
   - Google Vertex AI (`gemini-2.5-pro`, `gemini-2.5-flash`), OpenAI (`gpt-4.1`, `gpt-4.1-mini`), and Open-Weight VPC (`qwen3-32b`, `llama-3.3-70b`).
2. **Tiered FinOps Model Router (`backend/app/router.py`)**:
   - Classifies every workflow step by complexity (`extraction`/`classification` → lightweight; `rag_synthesis`/`code_sql` → balanced open-weight; `multi_step_reasoning` → frontier).
   - Enforces hard per-workflow USD and token caps (with safe downgrade or strict halt).
   - Implements per-provider sliding-window circuit breakers with jittered exponential backoff and cross-provider failover.
3. **OpenTelemetry & LangFuse Trace Instrumentation (`backend/app/telemetry.py`)**:
   - Emits W3C `trace_id`/`span_id` records with `gen_ai.*` and `finops.*` semantic attributes plus OTLP JSON export (`/api/traces`).
4. **Dual Runtime API (`backend/app/main.py` & `backend/lambda_handler.py`)**:
   - Full FastAPI service + zero-bloat pure-stdlib/boto3 AWS Lambda Function URL handler for `/api/health`, `/api/benchmark`, `/api/route`, `/api/intake`, and `/api/failover-test`.
5. **Ocean Create UI Pro Frontend (`frontend/`)**:
   - Locked `data-theme="ocean"` (Cobalt · Sky · Mint) with Light/Dark toggle, collapsible `Sidebar`, `Sparkline` KPI cards, interactive Pareto SVG chart, Ocean `MeshGradient` executive card, `ChainOfThought` routing trace, `ChatTool` failover audit, 50-task filterable `Table`, and interactive Use-Case Intake Scorer.

---

## Quickstart

### 1. Run the 50-Task Benchmark & Unit/API Tests

```bash
pip install -r requirements.txt
python3 benchmarks/run_benchmark.py
pytest -v
```

### 2. Start the FastAPI Backend & Ocean Frontend Locally

```bash
# Terminal 1: FastAPI API on http://localhost:8000
uvicorn backend.app.main:app --reload --port 8000

# Terminal 2: Vite + Create UI Pro Ocean frontend on http://localhost:5173
cd frontend && npm ci && npm run dev
```

### 3. Docker Compose

```bash
docker compose up --build
```

### 4. Deploy to AWS (S3 + CloudFront OAC + Lambda Function URL)

```bash
./scripts/deploy_cloudfront.sh
# Or provision full Terraform stack (including DynamoDB budget ledger):
cd infra/terraform && terraform init && terraform plan
```

---

## Repository Structure

```text
finops-ai-router/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI API service (/api/health, /route, /intake, /benchmark, /failover-test, /traces)
│   │   ├── router.py        # Complexity classifier, hard USD/token budget gate, circuit-breaker 429 failover
│   │   ├── providers.py     # AWS Bedrock (Converse + sim), Vertex AI, OpenAI, Open-Weight adapters
│   │   ├── evaluator.py     # Quality rubric evaluator & Enterprise Use-Case Intake feasibility scorer
│   │   ├── telemetry.py     # OpenTelemetry GenAI + LangFuse span emitter & OTLP exporter
│   │   └── schemas.py       # Stdlib dataclasses shared across FastAPI & Lambda
│   └── lambda_handler.py    # Pure stdlib + boto3 AWS Lambda Function URL handler
├── benchmarks/
│   ├── run_benchmark.py     # 50-task executable FinOps & 429 failover benchmark
│   └── results.json         # Measured benchmark outputs
├── frontend/                # Create UI Pro (Ocean theme) React 19 + TypeScript + Vite SPA
├── infra/terraform/         # AWS Lambda, S3, CloudFront OAC, DynamoDB budget ledger, IAM
├── scripts/
│   └── deploy_cloudfront.sh # Automated AWS S3 + CloudFront + Lambda deployment script
├── tests/
│   ├── test_router.py       # Core routing, budget cap, circuit breaker, telemetry & intake unit tests
│   └── test_api.py          # FastAPI TestClient & Lambda Function URL integration tests
├── .github/workflows/ci.yml # GitHub Actions CI (pytest + benchmark + frontend build)
├── ARCHITECTURE.md          # Mermaid Business Context, Sequence & Data-Flow diagrams
├── Dockerfile
└── docker-compose.yml
```
