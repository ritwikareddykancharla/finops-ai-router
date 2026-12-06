"""AWS Lambda Function URL entrypoint for CloudFront /v1/* and /api/* origins.

Shares the FinOps routing engine, atomic PostgreSQL/SQLite `workflow_budgets` store,
60-second sliding-window circuit breaker, JSON Schema validator, and Langfuse v3 /
OpenTelemetry telemetry modules from `backend.app`.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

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

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_RESULTS_PATH = REPO_ROOT / "benchmarks" / "results.json"

_ROUTER = FinOpsRouter()

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Cache-Control": "no-store",
}


def _response(status: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "statusCode": status,
        "headers": CORS_HEADERS,
        "body": json.dumps(payload),
    }


def _parse_body(event: Dict[str, Any]) -> Dict[str, Any]:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def _enum_or_default(enum_cls: Any, value: Optional[str], default: Any) -> Any:
    if not value:
        return default
    try:
        return enum_cls(value)
    except ValueError:
        return default


def _health_payload() -> Dict[str, Any]:
    return {
        "status": "ok",
        "runtime": "aws_lambda_function_url",
        "service": "finops-ai-router",
        "version": "2.0.0",
        "aws_region": os.getenv("AWS_REGION", "us-west-2"),
        "bedrock_models": {
            "fast": BEDROCK_FAST_MODEL_ID,
            "mid": BEDROCK_MID_MODEL_ID,
            "flagship": BEDROCK_FLAGSHIP_MODEL_ID,
        },
        "budget_store_backend": _ROUTER.budget_store.backend,
        "failover_chain": ["bedrock", "vertex", "openai"],
        "providers": list(list_models_by_provider().keys()),
        "models_by_provider": list_models_by_provider(),
        "circuit_breakers": _ROUTER.get_circuit_snapshot(),
    }


def handler(event: Dict[str, Any], _context: Any = None) -> Dict[str, Any]:
    http_ctx = event.get("requestContext", {}).get("http", {})
    method = (http_ctx.get("method") or event.get("httpMethod") or "GET").upper()
    path = (
        http_ctx.get("path")
        or event.get("rawPath")
        or event.get("path")
        or "/v1/health"
    ).rstrip("/")

    if method == "OPTIONS":
        return _response(200, {"ok": True})

    if path in ("/v1/health", "/api/health") and method == "GET":
        return _response(200, _health_payload())

    if path == "/v1/run" and method == "POST":
        body = _parse_body(event)
        prompt = str(body.get("prompt") or "").strip()
        if len(prompt) < 3:
            return _response(400, {"error": "prompt must be at least 3 characters"})
        req = StructuredRunRequest(
            workflow_id=str(body.get("workflow_id") or "wf-lambda-v1"),
            task_type=_enum_or_default(
                StructuredTaskType, body.get("task_type"), StructuredTaskType.EXTRACT
            ),
            prompt=prompt,
            output_schema=body.get("output_schema"),
            system_prompt=body.get("system_prompt"),
            policy=str(body.get("policy") or "tiered_router"),
            budget_cap_usd=max(0.000001, float(body.get("budget_cap_usd", 0.05))),
            max_output_tokens=min(8192, max(64, int(body.get("max_output_tokens", 1024)))),
            temperature=min(1.0, max(0.0, float(body.get("temperature", 0.0)))),
            preferred_provider=body.get("preferred_provider"),
            allow_escalation=bool(body.get("allow_escalation", True)),
            live=bool(body.get("live", False)),
        )
        try:
            resp = _ROUTER.execute_structured_task(req)
            return _response(200, resp.to_dict())
        except BudgetCeilingExceededError as exc:
            return _response(402, {"detail": exc.to_detail()})
        except ProviderUpstreamError as exc:
            return _response(
                503,
                {
                    "error": "upstream_unavailable",
                    "provider": exc.provider,
                    "model_id": exc.model_id,
                    "message": str(exc),
                },
            )

    if path == "/api/benchmark" and method == "GET":
        if not BENCHMARK_RESULTS_PATH.exists():
            return _response(
                404, {"error": "benchmarks/results.json missing in deployment package"}
            )
        return _response(
            200, json.loads(BENCHMARK_RESULTS_PATH.read_text(encoding="utf-8"))
        )

    if path == "/api/route" and method == "POST":
        body = _parse_body(event)
        prompt = str(body.get("prompt") or "").strip()
        if len(prompt) < 3:
            return _response(400, {"error": "prompt must be at least 3 characters"})
        pref_raw = body.get("preferred_provider")
        pref = _enum_or_default(ProviderName, pref_raw, None) if pref_raw else None
        req = RouteRequest(
            workflow_id=str(body.get("workflow_id") or "wf-lambda-001"),
            prompt=prompt,
            category=_enum_or_default(
                TaskCategory, body.get("category"), TaskCategory.RAG_SYNTHESIS
            ),
            policy=_enum_or_default(
                RoutingPolicy, body.get("policy"), RoutingPolicy.TIERED_FINOPS
            ),
            preferred_provider=pref,
            budget_cap_usd=max(0.0001, float(body.get("budget_cap_usd", 0.02))),
            max_tokens=max(256, int(body.get("max_tokens", 8000))),
            simulated_429_rate=min(
                1.0, max(0.0, float(body.get("simulated_429_rate", 0.0)))
            ),
            allow_budget_downgrade=bool(body.get("allow_budget_downgrade", True)),
            seed=int(body.get("seed", 42)),
        )
        return _response(200, _ROUTER.route_workflow(req).to_dict())

    if path == "/api/intake" and method == "POST":
        body = _parse_body(event)
        name = str(body.get("use_case_name") or "").strip()
        if len(name) < 2:
            return _response(400, {"error": "use_case_name is required"})
        req = IntakeRequest(
            use_case_name=name,
            business_unit=str(body.get("business_unit") or "AI Transformation"),
            category=_enum_or_default(
                TaskCategory, body.get("category"), TaskCategory.RAG_SYNTHESIS
            ),
            monthly_requests=max(100, int(body.get("monthly_requests", 100_000))),
            avg_input_tokens=max(50, int(body.get("avg_input_tokens", 1400))),
            avg_output_tokens=max(20, int(body.get("avg_output_tokens", 450))),
            latency_sla_ms=max(250, int(body.get("latency_sla_ms", 1800))),
            contains_pii=bool(body.get("contains_pii", False)),
            requires_audit_trail=bool(body.get("requires_audit_trail", True)),
            existing_eval_dataset=bool(body.get("existing_eval_dataset", False)),
        )
        return _response(200, score_use_case_intake(req).to_dict())

    if path == "/api/failover-test" and method == "POST":
        body = _parse_body(event)
        burst_requests = min(100, max(5, int(body.get("burst_requests", 20))))
        rate = min(1.0, max(0.1, float(body.get("simulated_429_rate", 0.65))))
        return _response(
            200,
            _ROUTER.run_failover_stress_test(
                burst_requests=burst_requests, simulated_429_rate=rate
            ),
        )

    if path == "/api/traces" and method == "GET":
        return _response(
            200,
            {
                "spans": _ROUTER.trace_collector.recent(limit=20),
                "otlp_export": _ROUTER.trace_collector.export_otlp_payload(),
            },
        )

    return _response(404, {"error": f"Unknown route: {method} {path}"})
