"""FastAPI application for the Multi-Provider FinOps AI Router.

Exposes:
  - GET  /v1/health         — Gateway health, models, budget backend, 60s circuit breaker snapshot
  - POST /v1/run            — Structured JSON router (tiered fast/flagship, 1x jsonschema escalation,
                              atomic workflow_budgets ceiling -> HTTP 402, 60s circuit breaker failover)
  - GET  /api/health        — Frontend-compatible health check
  - GET  /api/benchmark     — Live AWS Bedrock Converse 50-task Pareto results + controlled fault tests
  - POST /api/route         — Interactive multi-step sandbox routing
  - POST /api/intake        — Enterprise Use-Case Feasibility Intake Scorer
  - POST /api/failover-test — Controlled 429 burst sliding-window circuit breaker test
  - GET  /api/traces        — Recent OpenTelemetry GenAI + Langfuse v3 spans & OTLP JSON export
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.app.budget_store import BudgetCeilingExceededError
from backend.app.evaluator import score_use_case_intake
from backend.app.providers import (
    BEDROCK_FAST_MODEL_ID,
    BEDROCK_FLAGSHIP_MODEL_ID,
    BEDROCK_MID_MODEL_ID,
    ProviderUpstreamError,
    list_models_by_provider,
)
from backend.app.router import FinOpsRouter
from backend.app.schemas import (
    IntakeRequest,
    ProviderName,
    RouteRequest,
    RoutingPolicy,
    StructuredRunRequest,
    StructuredTaskType,
    TaskCategory,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_RESULTS_PATH = REPO_ROOT / "benchmarks" / "results.json"

app = FastAPI(
    title="Multi-Provider FinOps AI Router",
    version="2.0.0",
    description=(
        "Tiered LLM gateway across AWS Bedrock, Google Vertex AI, and OpenAI with "
        "jsonschema fast-to-flagship escalation, atomic workflow_budgets ceilings (HTTP 402), "
        "60s sliding-window circuit breakers, and Langfuse v3 / OpenTelemetry tracing."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

router_engine = FinOpsRouter()


class StructuredRunPayload(BaseModel):
    workflow_id: str = Field(default="wf-v1-001", min_length=1, max_length=128)
    task_type: StructuredTaskType = Field(default=StructuredTaskType.EXTRACT)
    prompt: str = Field(..., min_length=3, max_length=32000)
    output_schema: Optional[Dict[str, Any]] = Field(default=None)
    system_prompt: Optional[str] = Field(default=None, max_length=4000)
    policy: str = Field(default="tiered_router")
    budget_cap_usd: float = Field(default=0.05, gt=0.0, le=50.0)
    max_output_tokens: int = Field(default=1024, ge=64, le=8192)
    temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    preferred_provider: Optional[str] = Field(default=None)
    allow_escalation: bool = Field(default=True)
    live: bool = Field(default=False)


class RoutePayload(BaseModel):
    workflow_id: str = Field(default="wf-sandbox-001")
    prompt: str = Field(..., min_length=3, max_length=8000)
    category: TaskCategory = Field(default=TaskCategory.RAG_SYNTHESIS)
    policy: RoutingPolicy = Field(default=RoutingPolicy.TIERED_FINOPS)
    preferred_provider: Optional[ProviderName] = Field(default=None)
    budget_cap_usd: float = Field(default=0.02, gt=0.0, le=50.0)
    max_tokens: int = Field(default=8000, ge=256, le=128000)
    simulated_429_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    allow_budget_downgrade: bool = Field(default=True)
    seed: int = Field(default=42)


class IntakePayload(BaseModel):
    use_case_name: str = Field(..., min_length=2, max_length=200)
    business_unit: str = Field(default="Advisory & Tax Transformation")
    category: TaskCategory = Field(default=TaskCategory.RAG_SYNTHESIS)
    monthly_requests: int = Field(default=100_000, ge=100, le=50_000_000)
    avg_input_tokens: int = Field(default=1400, ge=50, le=64000)
    avg_output_tokens: int = Field(default=450, ge=20, le=16000)
    latency_sla_ms: int = Field(default=1800, ge=250, le=30000)
    contains_pii: bool = Field(default=False)
    requires_audit_trail: bool = Field(default=True)
    existing_eval_dataset: bool = Field(default=False)


class FailoverTestPayload(BaseModel):
    burst_requests: int = Field(default=20, ge=5, le=100)
    simulated_429_rate: float = Field(default=0.65, ge=0.1, le=1.0)


def _build_health_payload() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "finops-ai-router",
        "version": "2.0.0",
        "aws_region": os.getenv("AWS_REGION", "us-west-2"),
        "bedrock_models": {
            "fast": BEDROCK_FAST_MODEL_ID,
            "mid": BEDROCK_MID_MODEL_ID,
            "flagship": BEDROCK_FLAGSHIP_MODEL_ID,
        },
        "budget_store_backend": router_engine.budget_store.backend,
        "langfuse_enabled": router_engine.trace_collector.langfuse.enabled,
        "failover_chain": ["bedrock", "vertex", "openai"],
        "providers": list(list_models_by_provider().keys()),
        "models_by_provider": list_models_by_provider(),
        "circuit_breakers": router_engine.get_circuit_snapshot(),
    }


@app.get("/v1/health")
def v1_health() -> Dict[str, Any]:
    return _build_health_payload()


@app.post("/v1/run")
def v1_run(payload: StructuredRunPayload) -> Dict[str, Any]:
    req = StructuredRunRequest(
        workflow_id=payload.workflow_id,
        task_type=payload.task_type,
        prompt=payload.prompt,
        output_schema=payload.output_schema,
        system_prompt=payload.system_prompt,
        policy=payload.policy,
        budget_cap_usd=payload.budget_cap_usd,
        max_output_tokens=payload.max_output_tokens,
        temperature=payload.temperature,
        preferred_provider=payload.preferred_provider,
        allow_escalation=payload.allow_escalation,
        live=payload.live,
    )
    try:
        resp = router_engine.execute_structured_task(req)
        return resp.to_dict()
    except BudgetCeilingExceededError as exc:
        raise HTTPException(status_code=402, detail=exc.to_detail()) from exc
    except ProviderUpstreamError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "upstream_unavailable",
                "provider": exc.provider,
                "model_id": exc.model_id,
                "upstream_status": exc.status_code,
                "message": str(exc),
            },
        ) from exc


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return _build_health_payload()


@app.get("/api/benchmark")
def get_benchmark() -> Dict[str, Any]:
    if not BENCHMARK_RESULTS_PATH.exists():
        raise HTTPException(
            status_code=404,
            detail="benchmarks/results.json not found. Run python3 benchmarks/run_benchmark.py --live.",
        )
    return json.loads(BENCHMARK_RESULTS_PATH.read_text(encoding="utf-8"))


@app.post("/api/route")
def route_step(payload: RoutePayload) -> Dict[str, Any]:
    req = RouteRequest(
        workflow_id=payload.workflow_id,
        prompt=payload.prompt,
        category=payload.category,
        policy=payload.policy,
        preferred_provider=payload.preferred_provider,
        budget_cap_usd=payload.budget_cap_usd,
        max_tokens=payload.max_tokens,
        simulated_429_rate=payload.simulated_429_rate,
        allow_budget_downgrade=payload.allow_budget_downgrade,
        seed=payload.seed,
    )
    resp = router_engine.route_workflow(req)
    return resp.to_dict()


@app.post("/api/intake")
def evaluate_intake(payload: IntakePayload) -> Dict[str, Any]:
    req = IntakeRequest(
        use_case_name=payload.use_case_name,
        business_unit=payload.business_unit,
        category=payload.category,
        monthly_requests=payload.monthly_requests,
        avg_input_tokens=payload.avg_input_tokens,
        avg_output_tokens=payload.avg_output_tokens,
        latency_sla_ms=payload.latency_sla_ms,
        contains_pii=payload.contains_pii,
        requires_audit_trail=payload.requires_audit_trail,
        existing_eval_dataset=payload.existing_eval_dataset,
    )
    return score_use_case_intake(req).to_dict()


@app.post("/api/failover-test")
def failover_test(payload: FailoverTestPayload) -> Dict[str, Any]:
    return router_engine.run_failover_stress_test(
        burst_requests=payload.burst_requests,
        simulated_429_rate=payload.simulated_429_rate,
    )


@app.get("/api/traces")
def recent_traces(limit: int = 20) -> Dict[str, Any]:
    return {
        "spans": router_engine.trace_collector.recent(limit=limit),
        "otlp_export": router_engine.trace_collector.export_otlp_payload(),
    }
