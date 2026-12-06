"""OpenTelemetry (GenAI Semantic Conventions) & LangFuse-compatible trace emitter."""

from __future__ import annotations

import hashlib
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
) -> Dict[str, Any]:
    """Return OpenTelemetry GenAI semantic-convention span attributes."""
    return {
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
        "eval.quality.score": round(quality_score, 4),
    }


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
) -> Dict[str, Any]:
    """Return LangFuse Generation observation payload structure."""
    return {
        "observation_type": "generation",
        "trace_id": trace_id,
        "observation_id": span_id,
        "name": f"finops.step.{step_name}",
        "model": model_id,
        "tags": [
            f"workflow:{workflow_id}",
            "failover:recovered" if fallback_triggered else "failover:none",
        ],
        "scores": [
            {"name": "quality_rubric", "value": round(quality_score, 4)},
            {"name": "cost_usd", "value": round(cost_usd, 7)},
        ],
    }


class TraceCollector:
    """In-memory ring buffer storing recent OTel/LangFuse spans for inspection & export."""

    def __init__(self, max_spans: int = 500):
        self._max_spans = max_spans
        self._spans: List[Dict[str, Any]] = []

    def record(self, span: StepTraceSpan) -> None:
        self._spans.append(span.to_dict())
        if len(self._spans) > self._max_spans:
            self._spans = self._spans[-self._max_spans :]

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
                            {"key": "service.version", "value": {"stringValue": "1.0.0"}},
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
