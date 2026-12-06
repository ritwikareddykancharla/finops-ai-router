"""Unit tests for the Tiered FinOps Router, budget guardrails, circuit breaker, and telemetry."""

from __future__ import annotations

from backend.app.evaluator import score_use_case_intake
from backend.app.providers import MODEL_CATALOG
from backend.app.router import FinOpsRouter, classify_step_complexity
from backend.app.schemas import (
    IntakeRequest,
    ModelTier,
    ProviderName,
    RouteRequest,
    RoutingPolicy,
    TaskCategory,
    WorkflowStep,
)


def test_step_complexity_classifier_tiers():
    extract_step = WorkflowStep(
        step_id="s1",
        name="extract_invoice_json",
        category=TaskCategory.EXTRACTION,
        prompt="Extract vendor tax ID and line items into JSON schema.",
        input_tokens=600,
        expected_output_tokens=180,
    )
    score_ext, tier_ext = classify_step_complexity(extract_step)
    assert score_ext < 0.50
    assert tier_ext == ModelTier.LIGHTWEIGHT

    rag_step = WorkflowStep(
        step_id="s2",
        name="tax_nexus_synthesis",
        category=TaskCategory.RAG_SYNTHESIS,
        prompt="Answer state sales tax questions using retrieved statutes.",
        input_tokens=1800,
        expected_output_tokens=420,
    )
    score_rag, tier_rag = classify_step_complexity(rag_step)
    assert 0.50 <= score_rag < 0.74
    assert tier_rag == ModelTier.BALANCED

    reason_step = WorkflowStep(
        step_id="s3",
        name="sox_root_cause_audit",
        category=TaskCategory.MULTI_STEP_REASONING,
        prompt="Reconcile multi-hop SOX control contradictions and root cause.",
        input_tokens=3600,
        expected_output_tokens=780,
        requires_strict_reasoning=True,
    )
    score_rsn, tier_rsn = classify_step_complexity(reason_step)
    assert score_rsn >= 0.74
    assert tier_rsn == ModelTier.FRONTIER


def test_tiered_router_saves_cost_vs_all_frontier():
    router = FinOpsRouter()
    prompt = "Extract vendor PO number, invoice line items, and validate schema."
    frontier_resp = router.route_workflow(
        RouteRequest(
            workflow_id="wf-frontier",
            prompt=prompt,
            category=TaskCategory.EXTRACTION,
            policy=RoutingPolicy.ALL_FRONTIER,
            budget_cap_usd=0.25,
            seed=101,
        )
    )
    tiered_resp = router.route_workflow(
        RouteRequest(
            workflow_id="wf-tiered",
            prompt=prompt,
            category=TaskCategory.EXTRACTION,
            policy=RoutingPolicy.TIERED_FINOPS,
            budget_cap_usd=0.25,
            seed=101,
        )
    )
    assert tiered_resp.status == "completed"
    assert tiered_resp.total_cost_usd < frontier_resp.total_cost_usd * 0.25
    assert tiered_resp.cost_savings_pct > 75.0
    assert tiered_resp.avg_quality_score >= 0.92


def test_hard_budget_cap_downgrades_or_halts():
    router = FinOpsRouter()
    # Tight cap that triggers safe downgrade on reasoning workflow
    downgraded = router.route_workflow(
        RouteRequest(
            workflow_id="wf-tight-downgrade",
            prompt="Reconcile SOX material weakness root cause across 3 entities.",
            category=TaskCategory.MULTI_STEP_REASONING,
            policy=RoutingPolicy.ALL_FRONTIER,
            budget_cap_usd=0.002,
            allow_budget_downgrade=True,
            seed=7,
        )
    )
    assert downgraded.status == "completed"
    assert downgraded.total_cost_usd <= 0.0025
    assert any(s.budget_downgraded for s in downgraded.steps)

    # Strict cap with downgrade disabled halts cleanly
    halted = router.route_workflow(
        RouteRequest(
            workflow_id="wf-strict-halt",
            prompt="Reconcile SOX material weakness root cause across 3 entities.",
            category=TaskCategory.MULTI_STEP_REASONING,
            policy=RoutingPolicy.ALL_FRONTIER,
            budget_cap_usd=0.0005,
            allow_budget_downgrade=False,
            seed=7,
        )
    )
    assert halted.status == "budget_halted"
    assert halted.warning is not None


def test_hard_token_cap_enforced():
    router = FinOpsRouter()
    resp = router.route_workflow(
        RouteRequest(
            workflow_id="wf-tok-cap",
            prompt="Analyze enterprise cloud architecture trade-offs across regions.",
            category=TaskCategory.MULTI_STEP_REASONING,
            policy=RoutingPolicy.TIERED_FINOPS,
            max_tokens=500,
            seed=99,
        )
    )
    assert resp.status == "budget_halted"
    assert resp.warning and "token cap" in resp.warning.lower()


def test_429_burst_circuit_breaker_100_percent_recovery():
    router = FinOpsRouter()
    stress = router.run_failover_stress_test(burst_requests=25, simulated_429_rate=0.75)
    assert stress["recovery_rate_pct"] == 100.0
    assert stress["recovered_requests"] == 25
    assert stress["injected_429_events"] > 0
    assert stress["steps_with_failover"] > 0


def test_otel_and_langfuse_telemetry_emitted():
    router = FinOpsRouter()
    resp = router.route_workflow(
        RouteRequest(
            workflow_id="wf-otel",
            prompt="Write Snowflake deferred revenue SQL waterfall query.",
            category=TaskCategory.CODE_SQL,
            policy=RoutingPolicy.TIERED_FINOPS,
            preferred_provider=ProviderName.GOOGLE_VERTEX,
            seed=12,
        )
    )
    assert len(resp.steps) == 3
    for span in resp.steps:
        assert len(span.trace_id) == 32
        assert len(span.span_id) == 16
        assert "gen_ai.system" in span.otel_attributes
        assert "finops.cost.usd" in span.otel_attributes
        assert span.langfuse_metadata["observation_type"] == "generation"

    otlp = router.trace_collector.export_otlp_payload(trace_id=resp.trace_id)
    exported_spans = otlp["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(exported_spans) == 3


def test_use_case_intake_scorer():
    assessment = score_use_case_intake(
        IntakeRequest(
            use_case_name="AP Invoice Extraction",
            business_unit="Finance Ops",
            category=TaskCategory.EXTRACTION,
            monthly_requests=250_000,
            latency_sla_ms=1500,
            contains_pii=True,
            existing_eval_dataset=True,
        )
    )
    assert assessment.feasibility_score >= 80.0
    assert assessment.estimated_savings_pct > 75.0
    assert assessment.recommended_primary_model in MODEL_CATALOG
    assert any("PII" in flag for flag in assessment.risk_flags)
