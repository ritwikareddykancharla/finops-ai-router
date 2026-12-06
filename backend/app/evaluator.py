"""Deterministic quality evaluator and Enterprise Agent Use-Case Intake feasibility scorer."""

from __future__ import annotations

import random
from typing import List

from backend.app.providers import MODEL_CATALOG
from backend.app.schemas import (
    IntakeAssessment,
    IntakeRequest,
    ModelSpec,
    ModelTier,
    TaskCategory,
)


def evaluate_step_quality(
    model: ModelSpec,
    category: TaskCategory,
    complexity_score: float,
    rng: random.Random,
    budget_downgraded: bool = False,
) -> float:
    """Compute a rubric-grounded quality score in [0.50, 0.995].

    Accounts for empirical category capability, complexity sensitivity
    (lightweight models lose accuracy on high-complexity multi-step reasoning,
    while matching frontier models on structured extraction and triage),
    and small deterministic evaluation variance.
    """
    base = model.capability_by_category.get(category.value, 0.90)

    # High-complexity penalty primarily affects lightweight models on hard tasks
    complexity_penalty = 0.0
    if model.tier == ModelTier.LIGHTWEIGHT and complexity_score > 0.65:
        complexity_penalty = (complexity_score - 0.65) * 0.24
    elif model.tier == ModelTier.BALANCED and complexity_score > 0.78:
        complexity_penalty = (complexity_score - 0.78) * 0.11

    if budget_downgraded and complexity_score > 0.70:
        complexity_penalty += 0.015

    noise = rng.gauss(0.0, 0.009)
    score = base - complexity_penalty + noise
    return round(max(0.55, min(0.992, score)), 4)


def score_use_case_intake(req: IntakeRequest) -> IntakeAssessment:
    """Score an enterprise GenAI/Agent use case for Deloitte AI Transformation intake."""
    frontier_model = MODEL_CATALOG["anthropic.claude-3-5-sonnet"]
    if req.category in (TaskCategory.EXTRACTION, TaskCategory.CLASSIFICATION):
        primary_model = MODEL_CATALOG["amazon.nova-lite-v1:0"]
        fallback_model = MODEL_CATALOG["gemini-2.5-flash"]
        frontier_share = 0.08
    elif req.category in (TaskCategory.RAG_SYNTHESIS, TaskCategory.CODE_SQL):
        primary_model = MODEL_CATALOG["gemini-2.5-flash"]
        fallback_model = MODEL_CATALOG["qwen3-32b"]
        frontier_share = 0.28
    else:
        primary_model = MODEL_CATALOG["anthropic.claude-3-5-sonnet"]
        fallback_model = MODEL_CATALOG["gemini-2.5-pro"]
        frontier_share = 0.72

    frontier_unit_cost = frontier_model.estimate_cost_usd(
        req.avg_input_tokens, req.avg_output_tokens
    )
    primary_unit_cost = primary_model.estimate_cost_usd(
        req.avg_input_tokens, req.avg_output_tokens
    )

    blended_unit_cost = (
        frontier_share * frontier_unit_cost + (1.0 - frontier_share) * primary_unit_cost
    )
    monthly_frontier = round(frontier_unit_cost * req.monthly_requests, 2)
    monthly_tiered = round(blended_unit_cost * req.monthly_requests, 2)
    monthly_savings = round(max(0.0, monthly_frontier - monthly_tiered), 2)
    savings_pct = (
        round((monthly_savings / monthly_frontier) * 100.0, 1)
        if monthly_frontier > 0
        else 0.0
    )

    # Estimate p95 latency for tiered blend
    primary_p95 = (
        primary_model.base_latency_ms
        + req.avg_output_tokens * primary_model.ms_per_output_token
    ) * 1.24
    frontier_p95 = (
        frontier_model.base_latency_ms
        + req.avg_output_tokens * frontier_model.ms_per_output_token
    ) * 1.28
    blended_p95 = round(
        frontier_share * frontier_p95 + (1.0 - frontier_share) * primary_p95, 1
    )
    sla_compliant = blended_p95 <= req.latency_sla_ms

    # Feasibility rubric (0 - 100)
    score = 62.0
    if req.monthly_requests >= 50_000:
        score += 12.0
    elif req.monthly_requests >= 10_000:
        score += 8.0
    else:
        score += 4.0

    if savings_pct >= 50.0:
        score += 12.0
    elif savings_pct >= 25.0:
        score += 7.0
    else:
        score += 3.0

    if sla_compliant:
        score += 8.0
    else:
        score -= 7.0

    if req.existing_eval_dataset:
        score += 7.0
    else:
        score -= 4.0

    if req.contains_pii:
        score -= 5.0

    feasibility_score = round(max(35.0, min(98.0, score)), 1)

    governance_controls: List[str] = [
        "OpenTelemetry GenAI span + LangFuse cost attribution per workflow",
        "Hard per-workflow USD & token budget cap with safe downgrade policy",
        "Multi-provider circuit breaker with automated 429 exponential-backoff failover",
    ]
    risk_flags: List[str] = []

    if req.contains_pii:
        governance_controls.append(
            "Zero-retention VPC endpoint (AWS Bedrock / private Open-Weight vLLM) + PII redaction middleware"
        )
        risk_flags.append("PII/regulated payload requires zero-data-retention provider allowlist")
    if req.requires_audit_trail:
        governance_controls.append(
            "Immutable prompt/decision trace ledger in DynamoDB + S3 audit archive"
        )
    if not req.existing_eval_dataset:
        risk_flags.append("No golden evaluation dataset yet — create 50-task baseline before prod rollout")
    if not sla_compliant:
        risk_flags.append(
            f"Projected p95 latency ({blended_p95:.0f} ms) exceeds target SLA ({req.latency_sla_ms} ms); enable streaming or caching"
        )

    if feasibility_score >= 82.0:
        readiness_tier = "Production Ready"
        wave = "Wave 1 (0–30 days)"
    elif feasibility_score >= 68.0:
        readiness_tier = "Pilot Candidate"
        wave = "Wave 2 (30–60 days)"
    else:
        readiness_tier = "Discovery & Guardrails First"
        wave = "Wave 3 (60–90 days)"

    return IntakeAssessment(
        use_case_name=req.use_case_name,
        business_unit=req.business_unit,
        feasibility_score=feasibility_score,
        readiness_tier=readiness_tier,
        recommended_policy="tiered_finops",
        recommended_primary_model=primary_model.model_id,
        recommended_fallback_model=fallback_model.model_id,
        estimated_monthly_frontier_usd=monthly_frontier,
        estimated_monthly_tiered_usd=monthly_tiered,
        estimated_monthly_savings_usd=monthly_savings,
        estimated_savings_pct=savings_pct,
        estimated_p95_latency_ms=blended_p95,
        sla_compliant=sla_compliant,
        governance_controls=governance_controls,
        risk_flags=risk_flags,
        implementation_wave=wave,
    )
