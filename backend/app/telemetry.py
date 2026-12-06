"""OpenTelemetry (GenAI Semantic Conventions) & Langfuse v3+ trace instrumentation.

When LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set in the environment and
`langfuse` is installed, emits live Langfuse v3+ OpenTelemetry-backed generation
observations via `langfuse.Langfuse.start_as_current_observation(...)`. Always
produces complete OTel GenAI span attributes and stores recent spans in the
in-memory TraceCollector for `/api/traces` OTLP JSON inspection.
"""

from __future__ import annotations

import hashlib
import os
import time
from typing import Any, Dict, List, Optional

from backend.app.schemas import StepTraceSpan


def new_trace_id(seed_text: str) -> str:
    raw = f"{seed_text}:{time.time_ns()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def new_span_id(trace_id: str, step_id: str, salt: int = 0) -> str:
    raw = f"{trace_id}:{step_id}:{salt}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def build_otel_attributes(
    *,
    provider: str,
    model_id: str,
    tier: str,
    category: str,
    complexity_score: float,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    latency_ms: float,
    quality_score: float,
    fallback_triggered: bool,
    budget_downgraded: bool,
    circuit_state: str,
    escalated: bool = False,
    escalation_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Return OpenTelemetry GenAI semantic-convention span attributes."""
    attrs: Dict[str, Any] = {
        "gen_ai.system": provider,
        "gen_ai.request.model": model_id,
        "gen_ai.usage.input_tokens": input_tokens,
        "gen_ai.usage.output_tokens": output_tokens,
        "finops.routing.tier": tier,
        "finops.task.category": category,
        "finops.task.complexity_score": round(complexity_score, 3),
        "finops.cost.usd": round(cost_usd, 7),
        "finops.latency.ms": round(latency_ms, 2),
        "finops.fallback.triggered": fallback_triggered,
        "finops.budget.downgraded": budget_downgraded,
        "finops.circuit_breaker.state": circuit_state,
        "finops.schema.escalated": escalated,
        "eval.quality.score": round(quality_score, 4),
    }
    if escalation_reason:
        attrs["finops.schema.escalation_reason"] = escalation_reason
    return attrs


def build_langfuse_metadata(
    *,
    trace_id: str,
    span_id: str,
    workflow_id: str,
    step_name: str,
    model_id: str,
    cost_usd: float,
    quality_score: float,
    fallback_triggered: bool,
    escalated: bool = False,
    provider: str = "bedrock",
    input_tokens: int = 0,
    output_tokens: int = 0,
    latency_ms: float = 0.0,
) -> Dict[str, Any]:
    """Return Langfuse v3+ Generation observation payload structure."""
    tags = [
        f"workflow:{workflow_id}",
        f"provider:{provider}",
        "failover:recovered" if fallback_triggered else "failover:none",
        "schema_escalation:yes" if escalated else "schema_escalation:no",
    ]
    return {
        "sdk_version": "langfuse_v3",
        "observation_type": "generation",
        "trace_id": trace_id,
        "observation_id": span_id,
        "name": f"finops.step.{step_name}",
        "model": model_id,
        "usage_details": {
            "input": input_tokens,
            "output": output_tokens,
            "total": input_tokens + output_tokens,
        },
        "cost_details": {
            "total": round(cost_usd, 7),
        },
        "latency_ms": round(latency_ms, 2),
        "tags": tags,
        "scores": [
            {"name": "quality_rubric", "value": round(quality_score, 4)},
            {"name": "cost_usd", "value": round(cost_usd, 7)},
        ],
    }


class LangfuseTelemetryBridge:
    """Optional live Langfuse v3+ SDK client backed by OpenTelemetry observations."""

    def __init__(self) -> None:
        self._client: Any = None
        self.enabled: bool = False
        pub = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
        sec = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
        if pub and sec:
            try:
                from langfuse import Langfuse  # type: ignore

                self._client = Langfuse(
                    public_key=pub,
                    secret_key=sec,
                    host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
                )
                self.enabled = True
            except Exception:  # pragma: no cover
                self._client = None
                self.enabled = False

    def record_generation(
        self,
        *,
        name: str,
        model_id: str,
        input_payload: Any,
        output_payload: Any,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
        otel_attributes: Dict[str, Any],
    ) -> bool:
        """Emit a Langfuse v3+ generation observation when keys are configured."""
        if not self.enabled or self._client is None:
            return False
        try:
            with self._client.start_as_current_observation(
                name=name,
                as_type="generation",
                model=model_id,
                input=input_payload,
                output=output_payload,
                usage_details={
                    "input": int(input_tokens),
                    "output": int(output_tokens),
                    "total": int(input_tokens + output_tokens),
                },
                cost_details={"total": round(float(cost_usd), 7)},
                metadata=otel_attributes,
            ):
                pass
            return True
        except Exception:  # pragma: no cover
            return False

    def flush(self) -> None:
        if self.enabled and self._client is not None:
            try:
                self._client.flush()
            except Exception:  # pragma: no cover
                pass


class TraceCollector:
    """In-memory ring buffer storing recent OTel/Langfuse spans for inspection & export."""

    def __init__(self, max_spans: int = 500):
        self._max_spans = max_spans
        self._spans: List[Dict[str, Any]] = []
        self.langfuse = LangfuseTelemetryBridge()

    def record(self, span: StepTraceSpan, emit_langfuse: bool = True) -> None:
        self._spans.append(span.to_dict())
        if len(self._spans) > self._max_spans:
            self._spans = self._spans[-self._max_spans :]
        if emit_langfuse and self.langfuse.enabled:
            self.langfuse.record_generation(
                name=f"finops.step.{span.step_name}",
                model_id=span.model_id,
                input_payload={"step_id": span.step_id, "category": span.category},
                output_payload=span.output_preview,
                input_tokens=span.input_tokens,
                output_tokens=span.output_tokens,
                cost_usd=span.cost_usd,
                otel_attributes=span.otel_attributes,
            )

    def recent(self, limit: int = 25) -> List[Dict[str, Any]]:
        return self._spans[-limit:]

    def export_otlp_payload(self, trace_id: Optional[str] = None) -> Dict[str, Any]:
        selected = (
            [s for s in self._spans if s["trace_id"] == trace_id]
            if trace_id
            else self._spans[-20:]
        )
        return {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": "finops-ai-router"}},
                            {"key": "service.version", "value": {"stringValue": "2.0.0"}},
                            {
                                "key": "telemetry.langfuse.enabled",
                                "value": {"stringValue": str(self.langfuse.enabled).lower()},
                            },
                        ]
                    },
                    "scopeSpans": [
                        {
                            "scope": {"name": "finops.telemetry.genai"},
                            "spans": [
                                {
                                    "traceId": s["trace_id"],
                                    "spanId": s["span_id"],
                                    "parentSpanId": s["parent_span_id"] or "",
                                    "name": f"llm.route.{s['category']}",
                                    "attributes": [
                                        {"key": k, "value": {"stringValue": str(v)}}
                                        for k, v in s["otel_attributes"].items()
                                    ],
                                }
                                for s in selected
                            ],
                        }
                    ],
                }
            ]
        }
