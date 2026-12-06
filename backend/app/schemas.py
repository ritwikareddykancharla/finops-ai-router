"""Core domain models and routing contracts for the Multi-Provider FinOps AI Router.

Shared across the FastAPI ASGI service (`backend/app/main.py`) and the AWS Lambda
Function URL adapter (`backend/lambda_handler.py`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ModelTier(str, Enum):
    LIGHTWEIGHT = "lightweight"
    BALANCED = "balanced"
    FRONTIER = "frontier"


class ProviderName(str, Enum):
    AWS_BEDROCK = "aws_bedrock"
    GOOGLE_VERTEX = "google_vertex"
    OPENAI = "openai"
    OPEN_WEIGHT = "open_weight"


class RoutingPolicy(str, Enum):
    ALL_FRONTIER = "all_frontier"
    TIERED_FINOPS = "tiered_finops"
    LIGHTWEIGHT_ONLY = "lightweight_only"


class TaskCategory(str, Enum):
    EXTRACTION = "extraction"
    CLASSIFICATION = "classification"
    RAG_SYNTHESIS = "rag_synthesis"
    CODE_SQL = "code_sql"
    MULTI_STEP_REASONING = "multi_step_reasoning"


class StructuredTaskType(str, Enum):
    EXTRACT = "extract"
    CLASSIFY = "classify"
    FORMAT = "format"
    TRIAGE = "triage"
    SYNTHESIZE = "synthesize"
    ANALYZE = "analyze"
    CONTRACT_REVIEW = "contract_review"


FAST_TIER_TASK_TYPES = frozenset(
    {
        StructuredTaskType.EXTRACT,
        StructuredTaskType.CLASSIFY,
        StructuredTaskType.FORMAT,
        StructuredTaskType.TRIAGE,
    }
)

FLAGSHIP_TIER_TASK_TYPES = frozenset(
    {
        StructuredTaskType.SYNTHESIZE,
        StructuredTaskType.ANALYZE,
        StructuredTaskType.CONTRACT_REVIEW,
    }
)


@dataclass
class ModelSpec:
    model_id: str
    display_name: str
    provider: ProviderName
    tier: ModelTier
    input_cost_per_1m: float
    output_cost_per_1m: float
    base_latency_ms: float
    ms_per_output_token: float
    max_context_tokens: int
    capability_by_category: Dict[str, float]
    supports_live_bedrock: bool = False

    def estimate_cost_usd(self, input_tokens: int, output_tokens: int) -> float:
        return round(
            (input_tokens / 1_000_000.0) * self.input_cost_per_1m
            + (output_tokens / 1_000_000.0) * self.output_cost_per_1m,
            7,
        )

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["provider"] = self.provider.value
        d["tier"] = self.tier.value
        return d


@dataclass
class WorkflowStep:
    step_id: str
    name: str
    category: TaskCategory
    prompt: str
    input_tokens: int
    expected_output_tokens: int
    requires_strict_reasoning: bool = False
    pii_sensitive: bool = False

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["category"] = self.category.value
        return d


@dataclass
class RouteRequest:
    workflow_id: str
    prompt: str
    category: TaskCategory = TaskCategory.RAG_SYNTHESIS
    policy: RoutingPolicy = RoutingPolicy.TIERED_FINOPS
    preferred_provider: Optional[ProviderName] = None
    budget_cap_usd: float = 0.05
    max_tokens: int = 8000
    simulated_429_rate: float = 0.0
    allow_budget_downgrade: bool = True
    seed: int = 42
    steps: Optional[List[WorkflowStep]] = None


@dataclass
class FailoverEvent:
    attempt: int
    provider: str
    model_id: str
    error_code: int
    backoff_ms: float
    circuit_state: str
    action: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class StepTraceSpan:
    trace_id: str
    span_id: str
    parent_span_id: Optional[str]
    step_id: str
    step_name: str
    category: str
    complexity_score: float
    assigned_tier: str
    provider: str
    model_id: str
    execution_mode: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cost_usd: float
    quality_score: float
    fallback_triggered: bool
    budget_downgraded: bool
    failover_events: List[FailoverEvent] = field(default_factory=list)
    otel_attributes: Dict[str, Any] = field(default_factory=dict)
    langfuse_metadata: Dict[str, Any] = field(default_factory=dict)
    output_preview: str = ""
    escalated: bool = False
    escalation_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["failover_events"] = [e.to_dict() for e in self.failover_events]
        return d


@dataclass
class RouteResponse:
    workflow_id: str
    trace_id: str
    policy: str
    status: str
    budget_cap_usd: float
    total_cost_usd: float
    budget_utilization_pct: float
    baseline_frontier_cost_usd: float
    cost_savings_pct: float
    total_input_tokens: int
    total_output_tokens: int
    total_latency_ms: float
    avg_quality_score: float
    failover_count: int
    failover_recovered: bool
    steps: List[StepTraceSpan] = field(default_factory=list)
    circuit_breaker_snapshot: Dict[str, Any] = field(default_factory=dict)
    warning: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["steps"] = [s.to_dict() for s in self.steps]
        return d


@dataclass
class StructuredRunRequest:
    workflow_id: str
    task_type: StructuredTaskType
    prompt: str
    output_schema: Optional[Dict[str, Any]] = None
    system_prompt: Optional[str] = None
    policy: str = "tiered_router"  # "tiered_router" | "all_flagship"
    budget_cap_usd: float = 0.05
    max_output_tokens: int = 1024
    temperature: float = 0.0
    preferred_provider: Optional[str] = None  # "bedrock" | "vertex" | "openai"
    allow_escalation: bool = True
    live: bool = False
    estimated_input_tokens: Optional[int] = None


@dataclass
class StructuredRunResponse:
    workflow_id: str
    trace_id: str
    span_id: str
    task_type: str
    policy: str
    initial_tier: str
    final_tier: str
    provider: str
    model_id: str
    execution_mode: str
    output_json: Any
    raw_text: str
    schema_valid: bool
    escalated: bool
    escalation_reason: Optional[str]
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cost_usd: float
    budget: Dict[str, Any]
    failover_events: List[FailoverEvent] = field(default_factory=list)
    otel_attributes: Dict[str, Any] = field(default_factory=dict)
    langfuse_metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["failover_events"] = [e.to_dict() for e in self.failover_events]
        return d


@dataclass
class IntakeRequest:
    use_case_name: str
    business_unit: str
    category: TaskCategory
    monthly_requests: int
    avg_input_tokens: int = 1200
    avg_output_tokens: int = 450
    latency_sla_ms: int = 2000
    contains_pii: bool = False
    requires_audit_trail: bool = True
    existing_eval_dataset: bool = False


@dataclass
class IntakeAssessment:
    use_case_name: str
    business_unit: str
    feasibility_score: float
    readiness_tier: str
    recommended_policy: str
    recommended_primary_model: str
    recommended_fallback_model: str
    estimated_monthly_frontier_usd: float
    estimated_monthly_tiered_usd: float
    estimated_monthly_savings_usd: float
    estimated_savings_pct: float
    estimated_p95_latency_ms: float
    sla_compliant: bool
    governance_controls: List[str]
    risk_flags: List[str]
    implementation_wave: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
