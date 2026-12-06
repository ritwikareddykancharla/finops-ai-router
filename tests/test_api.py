"""Integration tests for both the FastAPI application and AWS Lambda Function URL handler."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.lambda_handler import handler as lambda_handler

client = TestClient(app)


def test_fastapi_health_endpoints():
    for path in ("/v1/health", "/api/health"):
        res = client.get(path)
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["failover_chain"] == ["bedrock", "vertex", "openai"]
        assert set(body["providers"]) == {
            "aws_bedrock",
            "google_vertex",
            "openai",
            "open_weight",
        }


def test_fastapi_benchmark_endpoint():
    res = client.get("/api/benchmark")
    assert res.status_code == 200
    body = res.json()
    assert body["task_count"] == 50
    assert body["execution_mode"] == "live_aws_bedrock_converse"
    assert body["headline_metrics"]["blended_cost_reduction_pct"] > 0.0
    assert body["headline_metrics"]["failover_429_recovery_rate_pct"] == 100.0
    assert body["controlled_fault_injection"]["budget_ceiling_http_402"]["http_status_returned"] == 402


def test_fastapi_route_and_failover_endpoints():
    res = client.post(
        "/api/route",
        json={
            "workflow_id": "wf-api-01",
            "prompt": "Synthesize multi-state sales tax nexus guidance with citations.",
            "category": "rag_synthesis",
            "policy": "tiered_finops",
            "budget_cap_usd": 0.02,
            "simulated_429_rate": 0.5,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "completed"
    assert body["failover_recovered"] is True
    assert len(body["steps"]) == 3

    stress_res = client.post(
        "/api/failover-test",
        json={"burst_requests": 15, "simulated_429_rate": 0.7},
    )
    assert stress_res.status_code == 200
    assert stress_res.json()["recovery_rate_pct"] == 100.0


def test_fastapi_intake_and_traces_endpoints():
    intake_res = client.post(
        "/api/intake",
        json={
            "use_case_name": "SOX Workpaper Review Copilot",
            "business_unit": "Audit & Assurance",
            "category": "rag_synthesis",
            "monthly_requests": 120_000,
            "latency_sla_ms": 2000,
            "contains_pii": True,
            "existing_eval_dataset": True,
        },
    )
    assert intake_res.status_code == 200
    intake = intake_res.json()
    assert intake["estimated_monthly_savings_usd"] > 0
    assert intake["recommended_policy"] == "tiered_finops"

    trace_res = client.get("/api/traces")
    assert trace_res.status_code == 200
    assert "otlp_export" in trace_res.json()


def test_lambda_function_url_all_routes():
    # /v1/health & /api/health
    for path in ("/v1/health", "/api/health"):
        r_health = lambda_handler(
            {"requestContext": {"http": {"method": "GET", "path": path}}}
        )
        assert r_health["statusCode"] == 200
        assert json.loads(r_health["body"])["runtime"] == "aws_lambda_function_url"

    # Benchmark
    r_bench = lambda_handler(
        {"requestContext": {"http": {"method": "GET", "path": "/api/benchmark"}}}
    )
    assert r_bench["statusCode"] == 200
    assert json.loads(r_bench["body"])["task_count"] == 50

    # Route
    r_route = lambda_handler(
        {
            "requestContext": {"http": {"method": "POST", "path": "/api/route"}},
            "body": json.dumps(
                {
                    "workflow_id": "wf-lambda-test",
                    "prompt": "Classify ServiceNow P1 incident and route resolver group.",
                    "category": "classification",
                    "policy": "tiered_finops",
                    "budget_cap_usd": 0.01,
                    "simulated_429_rate": 0.5,
                }
            ),
        }
    )
    assert r_route["statusCode"] == 200
    route_body = json.loads(r_route["body"])
    assert route_body["status"] == "completed"
    assert route_body["failover_recovered"] is True

    # Intake
    r_intake = lambda_handler(
        {
            "requestContext": {"http": {"method": "POST", "path": "/api/intake"}},
            "body": json.dumps(
                {
                    "use_case_name": "KYC Entity Parser",
                    "business_unit": "Risk & Compliance",
                    "category": "extraction",
                    "monthly_requests": 90_000,
                }
            ),
        }
    )
    assert r_intake["statusCode"] == 200
    assert json.loads(r_intake["body"])["feasibility_score"] >= 60.0

    # Failover stress test
    r_fail = lambda_handler(
        {
            "requestContext": {"http": {"method": "POST", "path": "/api/failover-test"}},
            "body": json.dumps({"burst_requests": 10, "simulated_429_rate": 0.7}),
        }
    )
    assert r_fail["statusCode"] == 200
    assert json.loads(r_fail["body"])["recovery_rate_pct"] == 100.0
