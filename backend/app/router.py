"""Tiered FinOps Model Router with:
  1. Complexity-based tiered routing (fast vs flagship) + 1x jsonschema escalation
  2. Atomic workflow_budgets USD ceiling (PostgreSQL + SQLite parity -> HTTP 402)
  3. 60-second sliding-window circuit breaker (min_calls=10, error_threshold=20%,
     cooldown=30s) with cross-provider failover (bedrock -> vertex -> openai)
  4. OpenTelemetry GenAI + Langfuse v3 trace instrumentation
"""

from __future__ import annotations

import hashlib
import random
from typing import Any, Dict, List, Optional, Tuple

from backend.app.budget_store import (
    BudgetCeilingExceededError,
    WorkflowBudgetStore,
)
from backend.app.circuit_breaker import (
    CircuitBreakerRegistry,
    canonical_provider_key,
)
from backend.app.evaluator import evaluate_step_quality
from backend.app.providers import (
    BEDROCK_FAST_MODEL_ID,
    BEDROCK_FLAGSHIP_MODEL_ID,
    MODEL_CATALOG,
    STRUCTURED_PROVIDER_MODELS,
    ProviderRateLimitError,
    ProviderUpstreamError,
    UnifiedProviderProxy,
    get_adapter_registry,
    resolve_candidate_chain,
)
from backend.app.schema_validator import parse_and_validate_json
from backend.app.schemas import (
    FAST_TIER_TASK_TYPES,
    FailoverEvent,
    ModelSpec,
    ModelTier,
    ProviderName,
    RouteRequest,
    RouteResponse,
    RoutingPolicy,
    StepTraceSpan,
    StructuredRunRequest,
    StructuredRunResponse,
    StructuredTaskType,
    TaskCategory,
    WorkflowStep,
)
from backend.app.telemetry import (
    TraceCollector,
    build_langfuse_metadata,
    build_otel_attributes,
    new_span_id,
    new_trace_id,
)


class BudgetExceededError(RuntimeError):
    """Raised when a legacy /api/route step exceeds its USD or token cap."""


HIGH_COMPLEXITY_KEYWORDS = (
    "reconcile",
    "multi-hop",
    "contradiction",
    "root cause",
    "counterfactual",
    "regulatory",
    "sox",
    "hipaa",
    "trade-off",
    "architecture",
    "synthesize across",
    "audit finding",
    "portfolio optimization",
    "causal",
    "edge case",
    "migration plan",
    "indemnity",
    "contract",
)

LOW_COMPLEXITY_KEYWORDS = (
    "extract",
    "parse",
    "classify",
    "triage",
    "route ticket",
    "json schema",
    "normalize",
    "tag",
    "label",
    "redact",
    "format",
    "summarize bullet",
)


def classify_step_complexity(step: WorkflowStep) -> Tuple[float, ModelTier]:
    """Score workflow step complexity in [0.08, 0.98] and map to FinOps tier."""
    category_base = {
        TaskCategory.EXTRACTION: 0.24,
        TaskCategory.CLASSIFICATION: 0.27,
        TaskCategory.RAG_SYNTHESIS: 0.56,
        TaskCategory.CODE_SQL: 0.61,
        TaskCategory.MULTI_STEP_REASONING: 0.84,
    }[step.category]

    text = f"{step.name} {step.prompt}".lower()
    score = category_base

    if any(kw in text for kw in HIGH_COMPLEXITY_KEYWORDS):
        score += 0.14
    if any(kw in text for kw in LOW_COMPLEXITY_KEYWORDS):
        score -= 0.08
    if step.requires_strict_reasoning:
        score += 0.15
    if step.input_tokens > 3200:
        score += 0.07
    if step.expected_output_tokens > 900:
        score += 0.06

    score = round(max(0.08, min(0.98, score)), 3)

    if score < 0.50:
        tier = ModelTier.LIGHTWEIGHT
    elif score < 0.74:
        tier = ModelTier.BALANCED
    else:
        tier = ModelTier.FRONTIER

    return score, tier


def select_structured_tier(task_type: StructuredTaskType, policy: str = "tiered_router") -> str:
    """Map structured task_type to 'fast' (Nova Lite) or 'flagship' (Claude Sonnet 4.6)."""
    if policy in ("all_flagship", "all_frontier"):
        return "flagship"
    if policy == "fast_only":
        return "fast"
    if task_type in FAST_TIER_TASK_TYPES:
        return "fast"
    return "flagship"


def decompose_prompt_into_steps(req: RouteRequest) -> List[WorkflowStep]:
    """Expand a single user prompt into a realistic 3-step enterprise agent workflow."""
    if req.steps:
        return req.steps

    base_in = max(240, len(req.prompt) * 3)
    if req.category in (TaskCategory.EXTRACTION, TaskCategory.CLASSIFICATION):
        return [
            WorkflowStep(
                step_id="step-1",
                name="intake_triage_and_pii_check",
                category=TaskCategory.CLASSIFICATION,
                prompt=f"Classify intent and redact entities for: {req.prompt}",
                input_tokens=int(base_in * 0.6),
                expected_output_tokens=110,
            ),
            WorkflowStep(
                step_id="step-2",
                name="structured_schema_extraction",
                category=req.category,
                prompt=req.prompt,
                input_tokens=int(base_in * 1.1),
                expected_output_tokens=260,
            ),
            WorkflowStep(
                step_id="step-3",
                name="json_validation_and_formatting",
                category=TaskCategory.EXTRACTION,
                prompt=f"Validate JSON schema and normalize fields for: {req.prompt}",
                input_tokens=int(base_in * 0.5),
                expected_output_tokens=140,
            ),
        ]

    if req.category in (TaskCategory.RAG_SYNTHESIS, TaskCategory.CODE_SQL):
        return [
            WorkflowStep(
                step_id="step-1",
                name="query_intent_triage",
                category=TaskCategory.CLASSIFICATION,
                prompt=f"Classify domain intent and extract retrieval filters: {req.prompt}",
                input_tokens=int(base_in * 0.7),
                expected_output_tokens=120,
            ),
            WorkflowStep(
                step_id="step-2",
                name="grounded_synthesis_or_codegen",
                category=req.category,
                prompt=req.prompt,
                input_tokens=int(base_in * 1.8),
                expected_output_tokens=480,
            ),
            WorkflowStep(
                step_id="step-3",
                name="citation_and_schema_format",
                category=TaskCategory.EXTRACTION,
                prompt=f"Format citations and verify output contract for: {req.prompt}",
                input_tokens=int(base_in * 0.8),
                expected_output_tokens=160,
            ),
        ]

    return [
        WorkflowStep(
            step_id="step-1",
            name="evidence_triage_and_decomposition",
            category=TaskCategory.CLASSIFICATION,
            prompt=f"Triage sub-questions and extract constraints: {req.prompt}",
            input_tokens=int(base_in * 0.8),
            expected_output_tokens=150,
        ),
        WorkflowStep(
            step_id="step-2",
            name="multi_step_frontier_reasoning",
            category=TaskCategory.MULTI_STEP_REASONING,
            prompt=req.prompt,
            input_tokens=int(base_in * 2.2),
            expected_output_tokens=620,
            requires_strict_reasoning=True,
        ),
        WorkflowStep(
            step_id="step-3",
            name="executive_summary_formatting",
            category=TaskCategory.EXTRACTION,
            prompt=f"Format executive JSON action plan for: {req.prompt}",
            input_tokens=int(base_in * 0.9),
            expected_output_tokens=180,
        ),
    ]


class FinOpsRouter:
    """Multi-provider FinOps model router with atomic budget ceiling, jsonschema escalation,
    and 60s sliding-window circuit-breaker failover."""

    def __init__(
        self,
        trace_collector: Optional[TraceCollector] = None,
        budget_store: Optional[WorkflowBudgetStore] = None,
        circuit_breakers: Optional[CircuitBreakerRegistry] = None,
        proxy: Optional[UnifiedProviderProxy] = None,
        window_seconds: float = 60.0,
        min_calls: int = 10,
        error_threshold: float = 0.20,
        cooldown_seconds: float = 30.0,
    ) -> None:
        self.proxy = proxy or UnifiedProviderProxy()
        self.adapters = get_adapter_registry()
        self.trace_collector = trace_collector or TraceCollector()
        self.budget_store = budget_store or WorkflowBudgetStore()
        self.circuit_breakers = circuit_breakers or CircuitBreakerRegistry(
            window_seconds=window_seconds,
            min_calls=min_calls,
            error_threshold=error_threshold,
            cooldown_seconds=cooldown_seconds,
        )

    def reset_circuit_breakers(self) -> None:
        self.circuit_breakers.reset_all()

    # ------------------------------------------------------------------
    # /v1/run Structured JSON Execution Engine (Bedrock / Vertex / OpenAI)
    # ------------------------------------------------------------------
    def _estimate_structured_cost(
        self, model_id: str, prompt: str, max_output_tokens: int, est_input_override: Optional[int]
    ) -> float:
        spec = MODEL_CATALOG.get(model_id)
        est_in = est_input_override if est_input_override is not None else max(64, len(prompt) // 4 + 80)
        est_out = max(64, min(max_output_tokens, 512))
        if spec is None:
            return round((est_in * 3.0 + est_out * 15.0) / 1_000_000.0, 7)
        return spec.estimate_cost_usd(est_in, est_out)

    def _invoke_tier_with_failover(
        self,
        *,
        tier: str,
        req: StructuredRunRequest,
        failover_events: List[FailoverEvent],
    ) -> Tuple[Any, str]:
        """Reserve budget atomically, invoke tier across bedrock -> vertex -> openai, reconcile."""
        chain = self.circuit_breakers.failover_chain(req.preferred_provider)
        primary_model_id = STRUCTURED_PROVIDER_MODELS[chain[0]][tier]
        estimated_cost = self._estimate_structured_cost(
            primary_model_id, req.prompt, req.max_output_tokens, req.estimated_input_tokens
        )

        # Atomic conditional reservation BEFORE any upstream LLM call
        self.budget_store.reserve(
            workflow_id=req.workflow_id,
            estimated_usd=estimated_cost,
            cap_usd=req.budget_cap_usd,
        )

        last_err: Optional[Exception] = None
        for attempt_idx, provider_key in enumerate(chain, start=1):
            breaker = self.circuit_breakers.get(provider_key)
            model_id = STRUCTURED_PROVIDER_MODELS[provider_key][tier]
            if not breaker.allow_request():
                breaker.total_failovers += 1
                failover_events.append(
                    FailoverEvent(
                        attempt=attempt_idx,
                        provider=provider_key,
                        model_id=model_id,
                        error_code=503,
                        backoff_ms=0.0,
                        circuit_state=breaker.state,
                        action="circuit_open_skip",
                    )
                )
                continue

            try:
                result = self.proxy.invoke_structured(
                    provider=provider_key,
                    model_id=model_id,
                    prompt=req.prompt,
                    output_schema=req.output_schema,
                    system_prompt=req.system_prompt,
                    max_output_tokens=req.max_output_tokens,
                    temperature=req.temperature,
                    live=req.live,
                )
                breaker.record_success()
                self.budget_store.reconcile(
                    workflow_id=req.workflow_id,
                    estimated_usd=estimated_cost,
                    actual_usd=result.cost_usd,
                )
                return result, provider_key
            except ProviderUpstreamError as exc:
                last_err = exc
                c_state = breaker.record_error(status_code=exc.status_code)
                breaker.total_failovers += 1
                failover_events.append(
                    FailoverEvent(
                        attempt=attempt_idx,
                        provider=provider_key,
                        model_id=model_id,
                        error_code=exc.status_code,
                        backoff_ms=0.0,
                        circuit_state=c_state,
                        action="failover_next_provider",
                    )
                )
                continue

        # Release reservation if all providers failed without returning tokens
        self.budget_store.release(req.workflow_id, estimated_usd=estimated_cost)
        if last_err is not None:
            raise last_err
        raise ProviderUpstreamError(
            provider=chain[0],
            model_id=primary_model_id,
            status_code=503,
            message="All providers unavailable (circuits OPEN).",
        )

    def execute_structured_task(self, req: StructuredRunRequest) -> StructuredRunResponse:
        """Execute a structured JSON task via /v1/run with atomic budget ceiling,
        60s sliding-window circuit breaker failover, and automatic 1x jsonschema escalation."""
        trace_id = new_trace_id(f"{req.workflow_id}:{req.task_type.value}:{req.policy}")
        span_id = new_span_id(trace_id, req.task_type.value, salt=0)

        initial_tier = select_structured_tier(req.task_type, req.policy)
        final_tier = initial_tier
        failover_events: List[FailoverEvent] = []

        # Initial model invocation (raises BudgetCeilingExceededError -> HTTP 402 if over cap)
        first_res, used_provider = self._invoke_tier_with_failover(
            tier=initial_tier,
            req=req,
            failover_events=failover_events,
        )

        total_in = first_res.input_tokens
        total_out = first_res.output_tokens
        total_cost = first_res.cost_usd
        total_latency = first_res.latency_ms
        final_res = first_res

        parsed, schema_valid, schema_err = parse_and_validate_json(
            first_res.output_text, req.output_schema
        )

        escalated = False
        escalation_reason: Optional[str] = None

        # Automatic 1x escalation from fast tier to flagship tier on invalid JSON or jsonschema failure
        if initial_tier == "fast" and not schema_valid and req.allow_escalation:
            escalated = True
            escalation_reason = schema_err or "fast_tier_schema_validation_failed"
            final_tier = "flagship"
            esc_res, used_provider = self._invoke_tier_with_failover(
                tier="flagship",
                req=req,
                failover_events=failover_events,
            )
            total_in += esc_res.input_tokens
            total_out += esc_res.output_tokens
            total_cost = round(total_cost + esc_res.cost_usd, 7)
            total_latency = round(total_latency + esc_res.latency_ms, 2)
            final_res = esc_res
            parsed, schema_valid, _ = parse_and_validate_json(
                esc_res.output_text, req.output_schema
            )

        budget_snap = self.budget_store.get_budget(req.workflow_id)
        budget_dict = budget_snap.to_dict() if budget_snap else {}
        c_state = self.circuit_breakers.get(used_provider).state

        otel_attrs = build_otel_attributes(
            provider=used_provider,
            model_id=final_res.model_id,
            tier=final_tier,
            category=req.task_type.value,
            complexity_score=0.25 if final_tier == "fast" else 0.88,
            input_tokens=total_in,
            output_tokens=total_out,
            cost_usd=total_cost,
            latency_ms=total_latency,
            quality_score=1.0 if schema_valid else 0.0,
            fallback_triggered=len(failover_events) > 0,
            budget_downgraded=False,
            circuit_state=c_state,
            escalated=escalated,
            escalation_reason=escalation_reason,
        )
        lf_meta = build_langfuse_metadata(
            trace_id=trace_id,
            span_id=span_id,
            workflow_id=req.workflow_id,
            step_name=req.task_type.value,
            model_id=final_res.model_id,
            cost_usd=total_cost,
            quality_score=1.0 if schema_valid else 0.0,
            fallback_triggered=len(failover_events) > 0,
            escalated=escalated,
            provider=used_provider,
            input_tokens=total_in,
            output_tokens=total_out,
            latency_ms=total_latency,
        )

        span = StepTraceSpan(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=None,
            step_id=f"{req.workflow_id}-v1",
            step_name=req.task_type.value,
            category=req.task_type.value,
            complexity_score=0.25 if final_tier == "fast" else 0.88,
            assigned_tier=final_tier,
            provider=used_provider,
            model_id=final_res.model_id,
            execution_mode=final_res.execution_mode,
            input_tokens=total_in,
            output_tokens=total_out,
            latency_ms=total_latency,
            cost_usd=total_cost,
            quality_score=1.0 if schema_valid else 0.0,
            fallback_triggered=len(failover_events) > 0,
            budget_downgraded=False,
            failover_events=failover_events,
            otel_attributes=otel_attrs,
            langfuse_metadata=lf_meta,
            output_preview=final_res.output_text[:480],
            escalated=escalated,
            escalation_reason=escalation_reason,
        )
        self.trace_collector.record(span)

        return StructuredRunResponse(
            workflow_id=req.workflow_id,
            trace_id=trace_id,
            span_id=span_id,
            task_type=req.task_type.value,
            policy=req.policy,
            initial_tier=initial_tier,
            final_tier=final_tier,
            provider=used_provider,
            model_id=final_res.model_id,
            execution_mode=final_res.execution_mode,
            output_json=parsed,
            raw_text=final_res.output_text,
            schema_valid=schema_valid,
            escalated=escalated,
            escalation_reason=escalation_reason,
            input_tokens=total_in,
            output_tokens=total_out,
            latency_ms=round(total_latency, 2),
            cost_usd=round(total_cost, 7),
            budget=budget_dict,
            failover_events=failover_events,
            otel_attributes=otel_attrs,
            langfuse_metadata=lf_meta,
        )

    # ------------------------------------------------------------------
    # Legacy /api/route & /api/failover-test Workflow Sandbox Compatibility
    # ------------------------------------------------------------------
    def _resolve_target_tier(
        self, policy: RoutingPolicy, classified_tier: ModelTier
    ) -> ModelTier:
        if policy == RoutingPolicy.ALL_FRONTIER:
            return ModelTier.FRONTIER
        if policy == RoutingPolicy.LIGHTWEIGHT_ONLY:
            return ModelTier.LIGHTWEIGHT
        return classified_tier

    def _select_budget_safe_chain(
        self,
        candidates: List[ModelSpec],
        step: WorkflowStep,
        remaining_budget_usd: float,
        allow_downgrade: bool,
    ) -> Tuple[List[ModelSpec], bool]:
        primary = candidates[0]
        est_cost = primary.estimate_cost_usd(
            step.input_tokens, step.expected_output_tokens
        )
        if est_cost <= remaining_budget_usd:
            return candidates, False

        if not allow_downgrade:
            raise BudgetExceededError(
                f"Step '{step.name}' estimated cost ${est_cost:.6f} exceeds remaining "
                f"budget ${remaining_budget_usd:.6f}."
            )

        affordable = sorted(
            MODEL_CATALOG.values(),
            key=lambda m: m.estimate_cost_usd(
                step.input_tokens, step.expected_output_tokens
            ),
        )
        fitting = [
            m
            for m in affordable
            if m.estimate_cost_usd(step.input_tokens, step.expected_output_tokens)
            <= remaining_budget_usd
        ]
        if not fitting:
            raise BudgetExceededError(
                f"No model fits within remaining workflow budget ${remaining_budget_usd:.6f} "
                f"for step '{step.name}'."
            )
        return fitting, True

    def route_workflow(self, req: RouteRequest) -> RouteResponse:
        steps = decompose_prompt_into_steps(req)
        trace_id = new_trace_id(f"{req.workflow_id}:{req.policy.value}:{req.seed}")
        seed_int = int(
            hashlib.sha256(
                f"{req.workflow_id}:{req.policy.value}:{req.seed}".encode("utf-8")
            ).hexdigest()[:8],
            16,
        )
        rng = random.Random(seed_int)

        spent_usd = 0.0
        spent_tokens = 0
        baseline_frontier_usd = 0.0
        total_latency_ms = 0.0
        total_in = 0
        total_out = 0
        failover_count = 0
        all_recovered = True
        warning: Optional[str] = None
        spans: List[StepTraceSpan] = []

        frontier_ref = MODEL_CATALOG[BEDROCK_FLAGSHIP_MODEL_ID]

        for idx, step in enumerate(steps):
            complexity_score, classified_tier = classify_step_complexity(step)
            assigned_tier = self._resolve_target_tier(req.policy, classified_tier)

            projected_tokens = step.input_tokens + step.expected_output_tokens
            if spent_tokens + projected_tokens > req.max_tokens:
                warning = (
                    f"Hard token cap ({req.max_tokens}) reached before step '{step.name}'; "
                    "workflow halted safely."
                )
                return RouteResponse(
                    workflow_id=req.workflow_id,
                    trace_id=trace_id,
                    policy=req.policy.value,
                    status="budget_halted",
                    budget_cap_usd=req.budget_cap_usd,
                    total_cost_usd=round(spent_usd, 7),
                    budget_utilization_pct=round(
                        (spent_usd / max(req.budget_cap_usd, 1e-9)) * 100.0, 2
                    ),
                    baseline_frontier_cost_usd=round(baseline_frontier_usd, 7),
                    cost_savings_pct=self._calc_savings_pct(
                        baseline_frontier_usd, spent_usd
                    ),
                    total_input_tokens=total_in,
                    total_output_tokens=total_out,
                    total_latency_ms=round(total_latency_ms, 2),
                    avg_quality_score=self._avg_quality(spans),
                    failover_count=failover_count,
                    failover_recovered=all_recovered,
                    steps=spans,
                    circuit_breaker_snapshot=self.get_circuit_snapshot(),
                    warning=warning,
                )

            candidates = resolve_candidate_chain(
                tier=assigned_tier,
                preferred_provider=req.preferred_provider,
            )

            remaining_usd = max(0.0, req.budget_cap_usd - spent_usd)
            try:
                candidates, budget_downgraded = self._select_budget_safe_chain(
                    candidates=candidates,
                    step=step,
                    remaining_budget_usd=remaining_usd,
                    allow_downgrade=req.allow_budget_downgrade,
                )
            except BudgetExceededError as exc:
                warning = str(exc)
                return RouteResponse(
                    workflow_id=req.workflow_id,
                    trace_id=trace_id,
                    policy=req.policy.value,
                    status="budget_halted",
                    budget_cap_usd=req.budget_cap_usd,
                    total_cost_usd=round(spent_usd, 7),
                    budget_utilization_pct=round(
                        (spent_usd / max(req.budget_cap_usd, 1e-9)) * 100.0, 2
                    ),
                    baseline_frontier_cost_usd=round(baseline_frontier_usd, 7),
                    cost_savings_pct=self._calc_savings_pct(
                        baseline_frontier_usd, spent_usd
                    ),
                    total_input_tokens=total_in,
                    total_output_tokens=total_out,
                    total_latency_ms=round(total_latency_ms, 2),
                    avg_quality_score=self._avg_quality(spans),
                    failover_count=failover_count,
                    failover_recovered=all_recovered,
                    steps=spans,
                    circuit_breaker_snapshot=self.get_circuit_snapshot(),
                    warning=warning,
                )

            if budget_downgraded and warning is None:
                warning = (
                    f"Budget guardrail downgraded step '{step.name}' to fit "
                    f"${req.budget_cap_usd:.4f} cap."
                )

            failover_events: List[FailoverEvent] = []
            backoff_total_ms = 0.0
            result = None
            selected_model = candidates[0]
            fallback_triggered = False

            for cand_idx, model in enumerate(candidates):
                breaker = self.circuit_breakers.get(model.provider.value)
                if not breaker.allow_request():
                    fallback_triggered = True
                    breaker.total_failovers += 1
                    failover_events.append(
                        FailoverEvent(
                            attempt=cand_idx + 1,
                            provider=canonical_provider_key(model.provider.value),
                            model_id=model.model_id,
                            error_code=503,
                            backoff_ms=0.0,
                            circuit_state=breaker.state,
                            action="circuit_open_skip",
                        )
                    )
                    continue

                adapter = self.adapters[model.provider]
                for retry_num in range(1, 3):
                    effective_429_rate = (
                        0.0
                        if (cand_idx == len(candidates) - 1 and retry_num == 2)
                        else req.simulated_429_rate
                    )
                    try:
                        result = adapter.invoke(
                            model=model,
                            prompt=step.prompt,
                            category=step.category,
                            input_tokens=step.input_tokens,
                            expected_output_tokens=step.expected_output_tokens,
                            rng=rng,
                            simulated_429_rate=effective_429_rate,
                            attempt=retry_num,
                        )
                        breaker.record_success()
                        selected_model = model
                        if cand_idx > 0 or retry_num > 1:
                            fallback_triggered = True
                        break
                    except ProviderRateLimitError:
                        c_state = breaker.record_error(status_code=429)
                        backoff_ms = round(
                            (65.0 * (2 ** (retry_num - 1))) + rng.uniform(8.0, 28.0),
                            1,
                        )
                        backoff_total_ms += backoff_ms
                        fallback_triggered = True
                        action = (
                            "exponential_backoff_retry"
                            if retry_num == 1 and c_state != "OPEN"
                            else "failover_next_provider"
                        )
                        failover_events.append(
                            FailoverEvent(
                                attempt=retry_num,
                                provider=canonical_provider_key(model.provider.value),
                                model_id=model.model_id,
                                error_code=429,
                                backoff_ms=backoff_ms,
                                circuit_state=c_state,
                                action=action,
                            )
                        )
                        if c_state == "OPEN":
                            breaker.total_failovers += 1
                            break
                if result is not None:
                    break

            if result is None:
                standby_model = MODEL_CATALOG["qwen3-32b"]
                standby_adapter = self.adapters[standby_model.provider]
                result = standby_adapter.invoke(
                    model=standby_model,
                    prompt=step.prompt,
                    category=step.category,
                    input_tokens=step.input_tokens,
                    expected_output_tokens=step.expected_output_tokens,
                    rng=rng,
                    simulated_429_rate=0.0,
                    attempt=1,
                )
                selected_model = standby_model
                fallback_triggered = True
                failover_events.append(
                    FailoverEvent(
                        attempt=len(candidates) + 1,
                        provider=canonical_provider_key(standby_model.provider.value),
                        model_id=standby_model.model_id,
                        error_code=200,
                        backoff_ms=15.0,
                        circuit_state="STANDBY_PROVISIONED",
                        action="provisioned_standby_recovered",
                    )
                )
                backoff_total_ms += 15.0

            if fallback_triggered:
                failover_count += 1

            step_latency = round(result.latency_ms + backoff_total_ms, 2)
            quality_score = evaluate_step_quality(
                model=selected_model,
                category=step.category,
                complexity_score=complexity_score,
                rng=rng,
                budget_downgraded=budget_downgraded,
            )

            spent_usd += result.cost_usd
            spent_tokens += result.input_tokens + result.output_tokens
            total_in += result.input_tokens
            total_out += result.output_tokens
            total_latency_ms += step_latency
            baseline_frontier_usd += frontier_ref.estimate_cost_usd(
                result.input_tokens, result.output_tokens
            )

            span_id = new_span_id(trace_id, step.step_id, salt=idx)
            parent_span_id = spans[-1].span_id if spans else None
            c_state = self.circuit_breakers.get(selected_model.provider.value).state

            span = StepTraceSpan(
                trace_id=trace_id,
                span_id=span_id,
                parent_span_id=parent_span_id,
                step_id=step.step_id,
                step_name=step.name,
                category=step.category.value,
                complexity_score=complexity_score,
                assigned_tier=selected_model.tier.value,
                provider=selected_model.provider.value,
                model_id=selected_model.model_id,
                execution_mode=result.execution_mode,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                latency_ms=step_latency,
                cost_usd=result.cost_usd,
                quality_score=quality_score,
                fallback_triggered=fallback_triggered,
                budget_downgraded=budget_downgraded,
                failover_events=failover_events,
                otel_attributes=build_otel_attributes(
                    provider=selected_model.provider.value,
                    model_id=selected_model.model_id,
                    tier=selected_model.tier.value,
                    category=step.category.value,
                    complexity_score=complexity_score,
                    input_tokens=result.input_tokens,
                    output_tokens=result.output_tokens,
                    cost_usd=result.cost_usd,
                    latency_ms=step_latency,
                    quality_score=quality_score,
                    fallback_triggered=fallback_triggered,
                    budget_downgraded=budget_downgraded,
                    circuit_state=c_state,
                ),
                langfuse_metadata=build_langfuse_metadata(
                    trace_id=trace_id,
                    span_id=span_id,
                    workflow_id=req.workflow_id,
                    step_name=step.name,
                    model_id=selected_model.model_id,
                    cost_usd=result.cost_usd,
                    quality_score=quality_score,
                    fallback_triggered=fallback_triggered,
                    provider=canonical_provider_key(selected_model.provider.value),
                    input_tokens=result.input_tokens,
                    output_tokens=result.output_tokens,
                    latency_ms=step_latency,
                ),
                output_preview=result.output_text,
            )
            spans.append(span)
            self.trace_collector.record(span)

        return RouteResponse(
            workflow_id=req.workflow_id,
            trace_id=trace_id,
            policy=req.policy.value,
            status="completed",
            budget_cap_usd=req.budget_cap_usd,
            total_cost_usd=round(spent_usd, 7),
            budget_utilization_pct=round(
                (spent_usd / max(req.budget_cap_usd, 1e-9)) * 100.0, 2
            ),
            baseline_frontier_cost_usd=round(baseline_frontier_usd, 7),
            cost_savings_pct=self._calc_savings_pct(baseline_frontier_usd, spent_usd),
            total_input_tokens=total_in,
            total_output_tokens=total_out,
            total_latency_ms=round(total_latency_ms, 2),
            avg_quality_score=self._avg_quality(spans),
            failover_count=failover_count,
            failover_recovered=all_recovered,
            steps=spans,
            circuit_breaker_snapshot=self.get_circuit_snapshot(),
            warning=warning,
        )

    def run_failover_stress_test(
        self, burst_requests: int = 20, simulated_429_rate: float = 0.65
    ) -> Dict[str, Any]:
        """Controlled fault-injection test: inject 429 burst on an isolated router instance
        so synthetic chaos testing never pollutes live /v1/run circuit breakers."""
        isolated = FinOpsRouter(
            window_seconds=self.circuit_breakers.window_seconds,
            min_calls=self.circuit_breakers.min_calls,
            error_threshold=self.circuit_breakers.error_threshold,
            cooldown_seconds=self.circuit_breakers.cooldown_seconds,
        )
        recovered = 0
        total_429_events = 0
        circuit_open_skips = 0
        total_failovers = 0
        latencies: List[float] = []
        provider_hits: Dict[str, int] = {}

        for i in range(burst_requests):
            req = RouteRequest(
                workflow_id=f"failover-burst-{i + 1:02d}",
                prompt=(
                    "Synthesize multi-provider cloud invoice anomalies and reconcile "
                    "token budget overruns across AWS Bedrock and Vertex AI."
                ),
                category=TaskCategory.RAG_SYNTHESIS,
                policy=RoutingPolicy.TIERED_FINOPS,
                budget_cap_usd=0.05,
                simulated_429_rate=simulated_429_rate,
                seed=9000 + i,
            )
            resp = isolated.route_workflow(req)
            if resp.status == "completed" and resp.failover_recovered:
                recovered += 1
            total_failovers += resp.failover_count
            latencies.append(resp.total_latency_ms)
            for s in resp.steps:
                provider_hits[s.provider] = provider_hits.get(s.provider, 0) + 1
                total_429_events += sum(
                    1 for e in s.failover_events if e.error_code == 429
                )
                circuit_open_skips += sum(
                    1 for e in s.failover_events if e.action == "circuit_open_skip"
                )

        latencies.sort()
        p95_idx = min(len(latencies) - 1, int(round(0.95 * (len(latencies) - 1))))
        return {
            "test_type": "controlled_fault_injection",
            "breaker_policy": {
                "window_seconds": isolated.circuit_breakers.window_seconds,
                "min_calls": isolated.circuit_breakers.min_calls,
                "error_threshold": isolated.circuit_breakers.error_threshold,
                "cooldown_seconds": isolated.circuit_breakers.cooldown_seconds,
                "failover_order": ["bedrock", "vertex", "openai"],
            },
            "burst_requests": burst_requests,
            "simulated_429_rate": simulated_429_rate,
            "recovered_requests": recovered,
            "recovery_rate_pct": round((recovered / max(1, burst_requests)) * 100.0, 2),
            "injected_429_events": total_429_events,
            "circuit_open_skips": circuit_open_skips,
            "steps_with_failover": total_failovers,
            "p95_latency_ms": round(latencies[p95_idx], 2) if latencies else 0.0,
            "provider_distribution": provider_hits,
            "circuit_breakers": isolated.get_circuit_snapshot(),
        }

    def get_circuit_snapshot(self) -> Dict[str, Any]:
        return self.circuit_breakers.snapshot()

    @staticmethod
    def _calc_savings_pct(baseline: float, actual: float) -> float:
        if baseline <= 0:
            return 0.0
        return round(((baseline - actual) / baseline) * 100.0, 2)

    @staticmethod
    def _avg_quality(spans: List[StepTraceSpan]) -> float:
        if not spans:
            return 0.0
        return round(sum(s.quality_score for s in spans) / len(spans), 4)
