"""Comprehensive offline tests for the /v1 gateway, jsonschema escalation,
atomic workflow_budgets HTTP 402 ceiling (including concurrency), 60s sliding-window
circuit breaker failover (bedrock -> vertex -> openai), and tasks_50.jsonl integrity.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.app.budget_store import BudgetCeilingExceededError, WorkflowBudgetStore
from backend.app.circuit_breaker import CircuitBreakerRegistry, SlidingWindowCircuitBreaker
from backend.app.main import app, router_engine
from backend.app.providers import (
    BEDROCK_FAST_MODEL_ID,
    BEDROCK_FLAGSHIP_MODEL_ID,
    ProviderInvocationResult,
    ProviderRateLimitError,
    ProviderUpstreamError,
    UnifiedProviderProxy,
)
from backend.app.router import FinOpsRouter
from backend.app.schemas import StructuredRunRequest, StructuredTaskType
from backend.lambda_handler import handler as lambda_handler

REPO_ROOT = Path(__file__).resolve().parent.parent
TASKS_50_PATH = REPO_ROOT / "benchmarks" / "tasks_50.jsonl"


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class StubProxy(UnifiedProviderProxy):
    """Deterministic test proxy allowing per-provider/model scripted responses or faults."""

    def __init__(self, behavior: Any) -> None:
        super().__init__()
        self.behavior = behavior
        self.calls: List[Dict[str, Any]] = []

    def invoke_structured(
        self,
        *,
        provider: str,
        model_id: str,
        prompt: str,
        output_schema: Dict[str, Any] | None = None,
        system_prompt: str | None = None,
        max_output_tokens: int = 1024,
        temperature: float = 0.0,
        live: bool = False,
        max_throttle_retries: int = 5,
    ) -> ProviderInvocationResult:
        call = {"provider": provider, "model_id": model_id, "prompt": prompt}
        self.calls.append(call)
        return self.behavior(provider, model_id, prompt, output_schema)


# ---------------------------------------------------------------------------
# 1. Tiered routing & automatic 1x jsonschema escalation
# ---------------------------------------------------------------------------
def test_tiered_routing_fast_vs_flagship_models():
    def ok_behavior(provider: str, model_id: str, _prompt: str, _schema: Any) -> ProviderInvocationResult:
        return ProviderInvocationResult(
            model_id=model_id,
            provider=provider,
            input_tokens=120,
            output_tokens=40,
            latency_ms=45.0,
            cost_usd=0.00002 if model_id == BEDROCK_FAST_MODEL_ID else 0.00096,
            output_text='{"status": "ok", "amount": 100}',
            execution_mode="offline_stub",
        )

    schema = {
        "type": "object",
        "properties": {"status": {"type": "string"}, "amount": {"type": "number"}},
        "required": ["status", "amount"],
        "additionalProperties": False,
    }
    router = FinOpsRouter(proxy=StubProxy(ok_behavior))

    for fast_tt in (
        StructuredTaskType.EXTRACT,
        StructuredTaskType.CLASSIFY,
        StructuredTaskType.FORMAT,
        StructuredTaskType.TRIAGE,
    ):
        res = router.execute_structured_task(
            StructuredRunRequest(
                workflow_id=f"wf-fast-{fast_tt.value}",
                task_type=fast_tt,
                prompt="Extract invoice amount $100",
                output_schema=schema,
            )
        )
        assert res.initial_tier == "fast"
        assert res.final_tier == "fast"
        assert res.model_id == BEDROCK_FAST_MODEL_ID
        assert res.escalated is False
        assert res.schema_valid is True

    for flagship_tt in (
        StructuredTaskType.SYNTHESIZE,
        StructuredTaskType.ANALYZE,
        StructuredTaskType.CONTRACT_REVIEW,
    ):
        res = router.execute_structured_task(
            StructuredRunRequest(
                workflow_id=f"wf-flag-{flagship_tt.value}",
                task_type=flagship_tt,
                prompt="Review multi-clause indemnity conflict",
                output_schema=schema,
            )
        )
        assert res.initial_tier == "flagship"
        assert res.final_tier == "flagship"
        assert res.model_id == BEDROCK_FLAGSHIP_MODEL_ID
        assert res.escalated is False
        assert res.schema_valid is True


@pytest.mark.parametrize(
    "bad_fast_output",
    [
        "NOT VALID JSON AT ALL sorry I cannot comply",
        '{"invoice_number": "INV-1", "total_due": "not_a_number"}',
    ],
)
def test_jsonschema_fast_to_flagship_automatic_escalation(bad_fast_output: str):
    schema = {
        "type": "object",
        "properties": {
            "invoice_number": {"type": "string"},
            "total_due": {"type": "number"},
        },
        "required": ["invoice_number", "total_due"],
        "additionalProperties": False,
    }

    def behavior(provider: str, model_id: str, _prompt: str, _schema: Any) -> ProviderInvocationResult:
        if model_id == BEDROCK_FAST_MODEL_ID:
            return ProviderInvocationResult(
                model_id=model_id,
                provider=provider,
                input_tokens=100,
                output_tokens=30,
                latency_ms=110.0,
                cost_usd=0.000013,
                output_text=bad_fast_output,
                execution_mode="offline_stub",
            )
        return ProviderInvocationResult(
            model_id=model_id,
            provider=provider,
            input_tokens=100,
            output_tokens=35,
            latency_ms=420.0,
            cost_usd=0.000825,
            output_text='{"invoice_number": "INV-1", "total_due": 22750.0}',
            execution_mode="offline_stub",
        )

    proxy = StubProxy(behavior)
    router = FinOpsRouter(proxy=proxy)
    res = router.execute_structured_task(
        StructuredRunRequest(
            workflow_id="wf-escalate-01",
            task_type=StructuredTaskType.EXTRACT,
            prompt="Extract invoice INV-1 total $22,750.00",
            output_schema=schema,
            budget_cap_usd=0.05,
        )
    )

    assert len(proxy.calls) == 2
    assert proxy.calls[0]["model_id"] == BEDROCK_FAST_MODEL_ID
    assert proxy.calls[1]["model_id"] == BEDROCK_FLAGSHIP_MODEL_ID
    assert res.initial_tier == "fast"
    assert res.final_tier == "flagship"
    assert res.escalated is True
    assert res.escalation_reason is not None and len(res.escalation_reason) > 0
    assert res.schema_valid is True
    assert res.output_json == {"invoice_number": "INV-1", "total_due": 22750.0}
    assert res.cost_usd == pytest.approx(0.000013 + 0.000825, rel=1e-4)
    assert res.otel_attributes["finops.schema.escalated"] is True


# ---------------------------------------------------------------------------
# 2. Atomic workflow_budgets store: HTTP 402 abort, reconciliation, concurrency
# ---------------------------------------------------------------------------
def test_budget_store_atomic_reconciliation_and_http_402():
    store = WorkflowBudgetStore(database_url="", sqlite_path=":memory:")
    store.ensure_workflow("wf-budget-1", cap_usd=0.010)

    snap1 = store.reserve("wf-budget-1", estimated_usd=0.006)
    assert snap1.reserved_usd == pytest.approx(0.006)
    assert snap1.spent_usd == 0.0

    # Reconcile actual spend ($0.0045) -> reserved returns to 0.0
    snap2 = store.reconcile("wf-budget-1", estimated_usd=0.006, actual_usd=0.0045)
    assert snap2.reserved_usd == 0.0
    assert snap2.spent_usd == pytest.approx(0.0045)
    assert snap2.remaining_usd == pytest.approx(0.0055)

    # Next request for $0.006 exceeds remaining $0.0055 -> BudgetCeilingExceededError
    with pytest.raises(BudgetCeilingExceededError) as exc_info:
        store.reserve("wf-budget-1", estimated_usd=0.006)

    detail = exc_info.value.to_detail()
    assert detail["status_code"] == 402
    assert detail["workflow_id"] == "wf-budget-1"
    # Verify failed reservation did not mutate reserved_usd or spent_usd
    final = store.get_budget("wf-budget-1")
    assert final is not None
    assert final.reserved_usd == 0.0
    assert final.spent_usd == pytest.approx(0.0045)


def test_budget_store_concurrent_contention_exact_ceiling():
    store = WorkflowBudgetStore(database_url="", sqlite_path=":memory:")
    wf_id = "wf-concurrent-race"
    store.ensure_workflow(wf_id, cap_usd=0.020)

    barrier = threading.Barrier(20)

    def try_reserve(_idx: int) -> bool:
        barrier.wait()
        try:
            store.reserve(wf_id, estimated_usd=0.004)
            return True
        except BudgetCeilingExceededError:
            return False

    with ThreadPoolExecutor(max_workers=20) as pool:
        outcomes = list(pool.map(try_reserve, range(20)))

    assert sum(1 for ok in outcomes if ok) == 5
    assert sum(1 for ok in outcomes if not ok) == 15
    snap = store.get_budget(wf_id)
    assert snap is not None
    assert snap.reserved_usd == pytest.approx(0.020, abs=1e-7)
    assert snap.remaining_usd == pytest.approx(0.0, abs=1e-7)


def test_fastapi_and_lambda_v1_run_return_http_402_on_exhausted_budget():
    client = TestClient(app)

    # FastAPI /v1/health
    r_h = client.get("/v1/health")
    assert r_h.status_code == 200
    assert r_h.json()["bedrock_models"]["fast"] == BEDROCK_FAST_MODEL_ID
    assert r_h.json()["bedrock_models"]["flagship"] == BEDROCK_FLAGSHIP_MODEL_ID

    # FastAPI /v1/run with tiny cap that cannot cover flagship estimated cost -> HTTP 402
    r_402 = client.post(
        "/v1/run",
        json={
            "workflow_id": "wf-api-402-abort",
            "task_type": "contract_review",
            "prompt": "Analyze multi-clause indemnity conflict across sections 4.1 and 7.2.",
            "budget_cap_usd": 0.00001,
            "live": False,
        },
    )
    assert r_402.status_code == 402
    assert r_402.json()["detail"]["error"] == "budget_ceiling_exceeded"

    # FastAPI /v1/run with adequate budget succeeds
    r_ok = client.post(
        "/v1/run",
        json={
            "workflow_id": "wf-api-ok-01",
            "task_type": "extract",
            "prompt": "Extract invoice number INV-99 from vendor receipt.",
            "output_schema": {
                "type": "object",
                "properties": {"invoice_number": {"type": "string"}},
                "required": ["invoice_number"],
            },
            "budget_cap_usd": 0.05,
            "live": False,
        },
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["schema_valid"] is True
    assert body["final_tier"] == "fast"
    assert body["model_id"] == BEDROCK_FAST_MODEL_ID
    assert body["budget"]["reserved_usd"] == 0.0

    # Lambda /v1/health and /v1/run HTTP 402
    l_h = lambda_handler({"requestContext": {"http": {"method": "GET", "path": "/v1/health"}}})
    assert l_h["statusCode"] == 200
    assert json.loads(l_h["body"])["version"] == "2.0.0"

    l_402 = lambda_handler(
        {
            "requestContext": {"http": {"method": "POST", "path": "/v1/run"}},
            "body": json.dumps(
                {
                    "workflow_id": "wf-lambda-402-abort",
                    "task_type": "analyze",
                    "prompt": "Reconcile SOX ITGC control failure root cause.",
                    "budget_cap_usd": 0.00001,
                    "live": False,
                }
            ),
        }
    )
    assert l_402["statusCode"] == 402
    assert json.loads(l_402["body"])["detail"]["status_code"] == 402

    # Keep router_engine clean
    router_engine.reset_circuit_breakers()


# ---------------------------------------------------------------------------
# 3. 60s Sliding-Window Circuit Breaker & bedrock -> vertex -> openai failover
# ---------------------------------------------------------------------------
def test_sliding_window_circuit_breaker_thresholds_and_cooldown():
    clock = FakeClock(start=1000.0)
    cb = SlidingWindowCircuitBreaker(
        provider="bedrock",
        window_seconds=60.0,
        min_calls=10,
        error_threshold=0.20,
        cooldown_seconds=30.0,
        clock=clock,
    )

    # 9 errors (< min_calls=10) -> must NOT trip OPEN yet
    for _ in range(9):
        assert cb.record_error(status_code=429) == "CLOSED"
    assert cb.allow_request() is True

    # Reset and verify exactly 20% error rate (2 errors out of 10) stays CLOSED (> 0.20 required)
    cb.reset()
    for _ in range(8):
        cb.record_success()
    cb.record_error(status_code=429)
    assert cb.record_error(status_code=503) == "CLOSED"

    # 11th call is an error -> 3/11 = 27.3% > 20% -> trips OPEN
    assert cb.record_error(status_code=429) == "OPEN"
    assert cb.allow_request() is False

    # Still OPEN at +29s
    clock.advance(29.0)
    assert cb.allow_request() is False

    # After 30s cooldown -> transitions to HALF_OPEN
    clock.advance(1.5)
    assert cb.allow_request() is True
    assert cb.state == "HALF_OPEN"

    # Successful HALF_OPEN probe closes circuit
    assert cb.record_success() == "CLOSED"
    assert cb.allow_request() is True

    # Verify 60s sliding window pruning removes stale errors
    cb.reset()
    for _ in range(5):
        cb.record_error(status_code=429)
    clock.advance(61.0)
    count, errors, rate = cb.window_stats()
    assert count == 0 and errors == 0 and rate == 0.0


def test_cross_provider_failover_bedrock_to_vertex_to_openai():
    clock = FakeClock(start=5000.0)
    registry = CircuitBreakerRegistry(
        window_seconds=60.0,
        min_calls=10,
        error_threshold=0.20,
        cooldown_seconds=30.0,
        clock=clock,
    )

    def failover_behavior(provider: str, model_id: str, _prompt: str, _schema: Any) -> ProviderInvocationResult:
        if provider == "bedrock":
            raise ProviderRateLimitError("bedrock", model_id, "HTTP 429 ThrottlingException")
        if provider == "vertex":
            raise ProviderUpstreamError("vertex", model_id, status_code=503, message="HTTP 503 Unavailable")
        return ProviderInvocationResult(
            model_id=model_id,
            provider=provider,
            input_tokens=80,
            output_tokens=20,
            latency_ms=95.0,
            cost_usd=0.000064,
            output_text='{"ok": true}',
            execution_mode="offline_stub",
        )

    proxy = StubProxy(failover_behavior)
    router = FinOpsRouter(circuit_breakers=registry, proxy=proxy)

    # Run 12 requests: first 10 record 429 on bedrock (100% > 20%), tripping bedrock OPEN;
    # requests 11-12 skip bedrock immediately via circuit_open_skip and fail over bedrock -> vertex -> openai.
    for i in range(12):
        res = router.execute_structured_task(
            StructuredRunRequest(
                workflow_id=f"wf-fo-{i}",
                task_type=StructuredTaskType.CLASSIFY,
                prompt="Classify alert severity",
                output_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
                budget_cap_usd=0.05,
            )
        )
        assert res.provider == "openai"
        assert res.schema_valid is True

    snap = registry.snapshot()
    assert snap["bedrock"]["state"] == "OPEN"
    assert snap["vertex"]["state"] == "OPEN"
    assert snap["openai"]["state"] == "CLOSED"

    # Verify request 12 had circuit_open_skip on bedrock and vertex (zero wasted upstream calls!)
    last_events = res.failover_events
    assert any(e.provider == "bedrock" and e.action == "circuit_open_skip" for e in last_events)
    assert any(e.provider == "vertex" and e.action == "circuit_open_skip" for e in last_events)


# ---------------------------------------------------------------------------
# 4. 50-Task Dataset (benchmarks/tasks_50.jsonl) Schema Integrity
# ---------------------------------------------------------------------------
def test_tasks_50_jsonl_schema_and_split_integrity():
    assert TASKS_50_PATH.exists(), "benchmarks/tasks_50.jsonl must exist"
    rows = [
        json.loads(line)
        for line in TASKS_50_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 50
    fast = [r for r in rows if r["expected_tier"] == "fast"]
    flagship = [r for r in rows if r["expected_tier"] == "flagship"]
    assert len(fast) == 30
    assert len(flagship) == 20

    seen_ids = set()
    for row in rows:
        assert row["task_id"] not in seen_ids
        seen_ids.add(row["task_id"])
        assert row["task_type"] in {t.value for t in StructuredTaskType}
        jsonschema.Draft7Validator.check_schema(row["output_schema"])
        sample = dict(row["expected"])
        for req_k in row["output_schema"].get("required", []):
            if req_k not in sample:
                sample[req_k] = "Verified non-empty text meeting minimum length."
        jsonschema.validate(instance=sample, schema=row["output_schema"])
