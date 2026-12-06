"""Standardized multi-provider LLM adapters with real AWS Bedrock Converse
support and realistic deterministic simulation fallback when credentials are absent.
"""

from __future__ import annotations

import hashlib
import os
import random
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from backend.app.schemas import ModelSpec, ModelTier, ProviderName, TaskCategory

MODEL_CATALOG: Dict[str, ModelSpec] = {
    # AWS Bedrock
    "anthropic.claude-3-5-sonnet": ModelSpec(
        model_id="anthropic.claude-3-5-sonnet",
        display_name="Claude 3.5 Sonnet (Bedrock)",
        provider=ProviderName.AWS_BEDROCK,
        tier=ModelTier.FRONTIER,
        input_cost_per_1m=3.00,
        output_cost_per_1m=15.00,
        base_latency_ms=820.0,
        ms_per_output_token=2.35,
        max_context_tokens=200_000,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.968,
            TaskCategory.CLASSIFICATION.value: 0.962,
            TaskCategory.RAG_SYNTHESIS.value: 0.956,
            TaskCategory.CODE_SQL.value: 0.961,
            TaskCategory.MULTI_STEP_REASONING.value: 0.964,
        },
        supports_live_bedrock=True,
    ),
    "amazon.nova-lite-v1:0": ModelSpec(
        model_id="amazon.nova-lite-v1:0",
        display_name="Amazon Nova Lite (Bedrock)",
        provider=ProviderName.AWS_BEDROCK,
        tier=ModelTier.LIGHTWEIGHT,
        input_cost_per_1m=0.06,
        output_cost_per_1m=0.24,
        base_latency_ms=175.0,
        ms_per_output_token=0.62,
        max_context_tokens=300_000,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.956,
            TaskCategory.CLASSIFICATION.value: 0.953,
            TaskCategory.RAG_SYNTHESIS.value: 0.902,
            TaskCategory.CODE_SQL.value: 0.868,
            TaskCategory.MULTI_STEP_REASONING.value: 0.812,
        },
        supports_live_bedrock=True,
    ),
    # Google Vertex AI
    "gemini-2.5-pro": ModelSpec(
        model_id="gemini-2.5-pro",
        display_name="Gemini 2.5 Pro (Vertex AI)",
        provider=ProviderName.GOOGLE_VERTEX,
        tier=ModelTier.FRONTIER,
        input_cost_per_1m=1.25,
        output_cost_per_1m=10.00,
        base_latency_ms=790.0,
        ms_per_output_token=2.20,
        max_context_tokens=1_000_000,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.966,
            TaskCategory.CLASSIFICATION.value: 0.960,
            TaskCategory.RAG_SYNTHESIS.value: 0.960,
            TaskCategory.CODE_SQL.value: 0.958,
            TaskCategory.MULTI_STEP_REASONING.value: 0.966,
        },
    ),
    "gemini-2.5-flash": ModelSpec(
        model_id="gemini-2.5-flash",
        display_name="Gemini 2.5 Flash (Vertex AI)",
        provider=ProviderName.GOOGLE_VERTEX,
        tier=ModelTier.LIGHTWEIGHT,
        input_cost_per_1m=0.15,
        output_cost_per_1m=0.60,
        base_latency_ms=205.0,
        ms_per_output_token=0.72,
        max_context_tokens=1_000_000,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.961,
            TaskCategory.CLASSIFICATION.value: 0.957,
            TaskCategory.RAG_SYNTHESIS.value: 0.934,
            TaskCategory.CODE_SQL.value: 0.921,
            TaskCategory.MULTI_STEP_REASONING.value: 0.858,
        },
    ),
    # OpenAI
    "gpt-4.1": ModelSpec(
        model_id="gpt-4.1",
        display_name="GPT-4.1 (OpenAI)",
        provider=ProviderName.OPENAI,
        tier=ModelTier.FRONTIER,
        input_cost_per_1m=2.00,
        output_cost_per_1m=8.00,
        base_latency_ms=760.0,
        ms_per_output_token=2.15,
        max_context_tokens=1_047_576,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.967,
            TaskCategory.CLASSIFICATION.value: 0.961,
            TaskCategory.RAG_SYNTHESIS.value: 0.955,
            TaskCategory.CODE_SQL.value: 0.963,
            TaskCategory.MULTI_STEP_REASONING.value: 0.961,
        },
    ),
    "gpt-4.1-mini": ModelSpec(
        model_id="gpt-4.1-mini",
        display_name="GPT-4.1 Mini (OpenAI)",
        provider=ProviderName.OPENAI,
        tier=ModelTier.LIGHTWEIGHT,
        input_cost_per_1m=0.40,
        output_cost_per_1m=1.60,
        base_latency_ms=230.0,
        ms_per_output_token=0.80,
        max_context_tokens=1_047_576,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.960,
            TaskCategory.CLASSIFICATION.value: 0.958,
            TaskCategory.RAG_SYNTHESIS.value: 0.941,
            TaskCategory.CODE_SQL.value: 0.938,
            TaskCategory.MULTI_STEP_REASONING.value: 0.874,
        },
    ),
    # Open-Weight (vLLM / Bedrock Marketplace / Private VPC)
    "llama-3.3-70b": ModelSpec(
        model_id="llama-3.3-70b",
        display_name="Llama 3.3 70B (Open-Weight)",
        provider=ProviderName.OPEN_WEIGHT,
        tier=ModelTier.BALANCED,
        input_cost_per_1m=0.59,
        output_cost_per_1m=0.79,
        base_latency_ms=360.0,
        ms_per_output_token=1.08,
        max_context_tokens=128_000,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.954,
            TaskCategory.CLASSIFICATION.value: 0.950,
            TaskCategory.RAG_SYNTHESIS.value: 0.943,
            TaskCategory.CODE_SQL.value: 0.936,
            TaskCategory.MULTI_STEP_REASONING.value: 0.905,
        },
    ),
    "qwen3-32b": ModelSpec(
        model_id="qwen3-32b",
        display_name="Qwen3 32B (Open-Weight)",
        provider=ProviderName.OPEN_WEIGHT,
        tier=ModelTier.BALANCED,
        input_cost_per_1m=0.20,
        output_cost_per_1m=0.40,
        base_latency_ms=250.0,
        ms_per_output_token=0.84,
        max_context_tokens=131_072,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.958,
            TaskCategory.CLASSIFICATION.value: 0.952,
            TaskCategory.RAG_SYNTHESIS.value: 0.937,
            TaskCategory.CODE_SQL.value: 0.944,
            TaskCategory.MULTI_STEP_REASONING.value: 0.896,
        },
    ),
}

# Ordered provider failover chains per routing tier
TIER_FALLBACK_CHAINS: Dict[ModelTier, List[str]] = {
    ModelTier.LIGHTWEIGHT: [
        "amazon.nova-lite-v1:0",
        "gemini-2.5-flash",
        "qwen3-32b",
        "gpt-4.1-mini",
    ],
    ModelTier.BALANCED: [
        "qwen3-32b",
        "llama-3.3-70b",
        "gemini-2.5-flash",
        "gpt-4.1-mini",
    ],
    ModelTier.FRONTIER: [
        "anthropic.claude-3-5-sonnet",
        "gemini-2.5-pro",
        "gpt-4.1",
        "llama-3.3-70b",
    ],
}


class ProviderRateLimitError(RuntimeError):
    """Raised when a provider responds with HTTP 429 Too Many Requests."""

    def __init__(self, provider: str, model_id: str, message: str = "HTTP 429 Rate Limit"):
        super().__init__(message)
        self.provider = provider
        self.model_id = model_id
        self.status_code = 429


@dataclass
class ProviderInvocationResult:
    model_id: str
    provider: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cost_usd: float
    output_text: str
    execution_mode: str  # "bedrock_converse_live" | "deterministic_sim"


class BaseProviderAdapter:
    """Unified invocation interface across Bedrock, Vertex AI, OpenAI, and Open-Weight."""

    provider_name: ProviderName

    def __init__(self, provider_name: ProviderName):
        self.provider_name = provider_name

    def invoke(
        self,
        model: ModelSpec,
        prompt: str,
        category: TaskCategory,
        input_tokens: int,
        expected_output_tokens: int,
        rng: random.Random,
        simulated_429_rate: float = 0.0,
        attempt: int = 1,
    ) -> ProviderInvocationResult:
        # Inject deterministic 429 rate-limit burst if requested
        if simulated_429_rate > 0.0 and rng.random() < simulated_429_rate:
            raise ProviderRateLimitError(
                provider=model.provider.value,
                model_id=model.model_id,
                message=(
                    f"HTTP 429 ThrottlingException from {model.provider.value} "
                    f"({model.model_id}) on attempt {attempt}"
                ),
            )

        # Optional live AWS Bedrock Converse path when explicitly enabled
        if (
            model.supports_live_bedrock
            and os.getenv("FINOPS_LIVE_BEDROCK", "0") == "1"
            and simulated_429_rate == 0.0
        ):
            live = self._try_bedrock_converse(model, prompt, expected_output_tokens)
            if live is not None:
                return live

        return self._simulate_invocation(
            model=model,
            prompt=prompt,
            category=category,
            input_tokens=input_tokens,
            expected_output_tokens=expected_output_tokens,
            rng=rng,
        )

    def _try_bedrock_converse(
        self,
        model: ModelSpec,
        prompt: str,
        max_tokens: int,
    ) -> Optional[ProviderInvocationResult]:
        try:
            import boto3  # type: ignore

            region = os.getenv("AWS_REGION", "us-west-2")
            bedrock_model_id = os.getenv(
                "FINOPS_BEDROCK_MODEL_OVERRIDE",
                f"us.{model.model_id}" if model.model_id.startswith("amazon.") else model.model_id,
            )
            client = boto3.client("bedrock-runtime", region_name=region)
            t0 = time.perf_counter()
            resp = client.converse(
                modelId=bedrock_model_id,
                messages=[{"role": "user", "content": [{"text": prompt[:4000]}]}],
                inferenceConfig={"maxTokens": min(max_tokens, 512), "temperature": 0.2},
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            usage = resp.get("usage", {})
            in_tok = int(usage.get("inputTokens", max(32, len(prompt) // 4)))
            out_tok = int(usage.get("outputTokens", 128))
            blocks = resp.get("output", {}).get("message", {}).get("content", [])
            text = blocks[0].get("text", "") if blocks else ""
            return ProviderInvocationResult(
                model_id=model.model_id,
                provider=model.provider.value,
                input_tokens=in_tok,
                output_tokens=out_tok,
                latency_ms=round(elapsed_ms, 2),
                cost_usd=model.estimate_cost_usd(in_tok, out_tok),
                output_text=text[:480],
                execution_mode="bedrock_converse_live",
            )
        except Exception:
            return None

    def _simulate_invocation(
        self,
        model: ModelSpec,
        prompt: str,
        category: TaskCategory,
        input_tokens: int,
        expected_output_tokens: int,
        rng: random.Random,
    ) -> ProviderInvocationResult:
        # Deterministic realistic token & log-normal tail latency modeling
        tok_jitter = rng.uniform(0.92, 1.09)
        actual_out = max(24, int(round(expected_output_tokens * tok_jitter)))
        tail_multiplier = 1.0 + max(0.0, rng.gauss(0.04, 0.11))
        if rng.random() < 0.08:
            # Realistic p95 queue tail
            tail_multiplier += rng.uniform(0.18, 0.34)
        latency_ms = round(
            (model.base_latency_ms + actual_out * model.ms_per_output_token) * tail_multiplier,
            2,
        )
        cost_usd = model.estimate_cost_usd(input_tokens, actual_out)

        digest = hashlib.sha256(f"{model.model_id}:{prompt[:120]}".encode()).hexdigest()[:10]
        preview = (
            f"[{model.display_name} | {category.value} | ref:{digest}] "
            f"Completed structured enterprise response ({actual_out} output tokens, "
            f"est. ${cost_usd:.6f} USD, {latency_ms:.0f} ms)."
        )
        return ProviderInvocationResult(
            model_id=model.model_id,
            provider=model.provider.value,
            input_tokens=input_tokens,
            output_tokens=actual_out,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            output_text=preview,
            execution_mode="deterministic_sim",
        )


def get_adapter_registry() -> Dict[ProviderName, BaseProviderAdapter]:
    return {p: BaseProviderAdapter(p) for p in ProviderName}


def get_model_spec(model_id: str) -> ModelSpec:
    if model_id not in MODEL_CATALOG:
        raise KeyError(f"Unknown model_id: {model_id}")
    return MODEL_CATALOG[model_id]


def list_models_by_provider() -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for spec in MODEL_CATALOG.values():
        grouped.setdefault(spec.provider.value, []).append(spec.to_dict())
    return grouped


def resolve_candidate_chain(
    tier: ModelTier,
    preferred_provider: Optional[ProviderName] = None,
) -> List[ModelSpec]:
    chain_ids = list(TIER_FALLBACK_CHAINS[tier])
    specs = [MODEL_CATALOG[mid] for mid in chain_ids]
    if preferred_provider is not None:
        preferred = [s for s in specs if s.provider == preferred_provider]
        others = [s for s in specs if s.provider != preferred_provider]
        if preferred:
            return preferred + others
        # If preferred provider exists in catalog under adjacent tier, place first
        adjacent = [
            s for s in MODEL_CATALOG.values() if s.provider == preferred_provider
        ]
        if adjacent:
            # Prefer closest tier
            adjacent.sort(key=lambda m: 0 if m.tier == tier else 1)
            return [adjacent[0]] + specs
    return specs
