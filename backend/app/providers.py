"""Unified multi-provider LLM proxy adapters for AWS Bedrock, Google Vertex AI, and OpenAI.

Active verified AWS Bedrock Converse models in us-west-2:
  - Fast tier:     us.amazon.nova-lite-v1:0                    ($0.06 / 1M in, $0.24 / 1M out)
  - Mid/fallback:  us.anthropic.claude-haiku-4-5-20251001-v1:0 ($1.00 / 1M in, $5.00 / 1M out)
  - Flagship tier: us.anthropic.claude-sonnet-4-6              ($3.00 / 1M in, $15.00 / 1M out)

Also provides live SDK wrappers for Google Vertex AI (`google-genai`) and OpenAI
(`openai`) when credentials are configured, plus explicit offline/fault-injection
support for unit tests and controlled 429/5xx resilience verification.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from backend.app.schemas import ModelSpec, ModelTier, ProviderName, TaskCategory

# Canonical live AWS Bedrock Converse model IDs (us-west-2)
BEDROCK_FAST_MODEL_ID = "us.amazon.nova-lite-v1:0"
BEDROCK_MID_MODEL_ID = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
BEDROCK_FLAGSHIP_MODEL_ID = "us.anthropic.claude-sonnet-4-6"

MODEL_CATALOG: Dict[str, ModelSpec] = {
    # AWS Bedrock (Verified live Converse models in us-west-2)
    BEDROCK_FLAGSHIP_MODEL_ID: ModelSpec(
        model_id=BEDROCK_FLAGSHIP_MODEL_ID,
        display_name="Claude Sonnet 4.6 (Bedrock)",
        provider=ProviderName.AWS_BEDROCK,
        tier=ModelTier.FRONTIER,
        input_cost_per_1m=3.00,
        output_cost_per_1m=15.00,
        base_latency_ms=820.0,
        ms_per_output_token=2.35,
        max_context_tokens=200_000,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.975,
            TaskCategory.CLASSIFICATION.value: 0.970,
            TaskCategory.RAG_SYNTHESIS.value: 0.968,
            TaskCategory.CODE_SQL.value: 0.972,
            TaskCategory.MULTI_STEP_REASONING.value: 0.974,
        },
        supports_live_bedrock=True,
    ),
    BEDROCK_MID_MODEL_ID: ModelSpec(
        model_id=BEDROCK_MID_MODEL_ID,
        display_name="Claude Haiku 4.5 (Bedrock)",
        provider=ProviderName.AWS_BEDROCK,
        tier=ModelTier.BALANCED,
        input_cost_per_1m=1.00,
        output_cost_per_1m=5.00,
        base_latency_ms=340.0,
        ms_per_output_token=1.10,
        max_context_tokens=200_000,
        capability_by_category={
            TaskCategory.EXTRACTION.value: 0.965,
            TaskCategory.CLASSIFICATION.value: 0.962,
            TaskCategory.RAG_SYNTHESIS.value: 0.950,
            TaskCategory.CODE_SQL.value: 0.946,
            TaskCategory.MULTI_STEP_REASONING.value: 0.920,
        },
        supports_live_bedrock=True,
    ),
    BEDROCK_FAST_MODEL_ID: ModelSpec(
        model_id=BEDROCK_FAST_MODEL_ID,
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
    # Open-Weight (vLLM / Private VPC standby)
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
}

# Ordered provider failover chains per routing tier: bedrock -> vertex -> openai
TIER_FALLBACK_CHAINS: Dict[ModelTier, List[str]] = {
    ModelTier.LIGHTWEIGHT: [
        BEDROCK_FAST_MODEL_ID,
        "gemini-2.5-flash",
        "gpt-4.1-mini",
        "qwen3-32b",
    ],
    ModelTier.BALANCED: [
        BEDROCK_MID_MODEL_ID,
        "gemini-2.5-flash",
        "gpt-4.1-mini",
        "qwen3-32b",
    ],
    ModelTier.FRONTIER: [
        BEDROCK_FLAGSHIP_MODEL_ID,
        "gemini-2.5-pro",
        "gpt-4.1",
        "llama-3.3-70b",
    ],
}

# Structured /v1/run provider -> tier -> model mapping
STRUCTURED_PROVIDER_MODELS: Dict[str, Dict[str, str]] = {
    "bedrock": {
        "fast": BEDROCK_FAST_MODEL_ID,
        "mid": BEDROCK_MID_MODEL_ID,
        "flagship": BEDROCK_FLAGSHIP_MODEL_ID,
    },
    "vertex": {
        "fast": "gemini-2.5-flash",
        "mid": "gemini-2.5-flash",
        "flagship": "gemini-2.5-pro",
    },
    "openai": {
        "fast": "gpt-4.1-mini",
        "mid": "gpt-4.1-mini",
        "flagship": "gpt-4.1",
    },
}


class ProviderUpstreamError(RuntimeError):
    """Raised on upstream HTTP 429 / 5xx or transport errors."""

    def __init__(
        self,
        provider: str,
        model_id: str,
        status_code: int = 503,
        message: str = "Upstream provider error",
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.model_id = model_id
        self.status_code = status_code


class ProviderRateLimitError(ProviderUpstreamError):
    """Raised when a provider responds with HTTP 429 Too Many Requests."""

    def __init__(
        self,
        provider: str,
        model_id: str,
        message: str = "HTTP 429 Rate Limit",
    ) -> None:
        super().__init__(
            provider=provider,
            model_id=model_id,
            status_code=429,
            message=message,
        )


@dataclass
class ProviderInvocationResult:
    model_id: str
    provider: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cost_usd: float
    output_text: str
    execution_mode: str  # "bedrock_converse_live" | "vertex_live" | "openai_live" | "offline_stub"


def build_structured_json_prompt(
    prompt: str,
    output_schema: Optional[Dict[str, Any]] = None,
) -> str:
    """Append strict JSON-only output instructions with schema when provided."""
    if not output_schema:
        return f"{prompt}\n\nRespond with ONLY a valid JSON object. Do not include commentary."
    schema_str = json.dumps(output_schema, separators=(",", ":"))
    return (
        f"{prompt}\n\n"
        f"Return ONLY a single valid JSON object matching this exact JSON Schema (no markdown prose outside JSON):\n"
        f"{schema_str}"
    )


def _generate_schema_conforming_stub(schema: Optional[Dict[str, Any]], prompt: str) -> str:
    """Build a deterministic schema-valid JSON payload for offline local/CI testing."""
    if not schema or schema.get("type") != "object":
        return json.dumps({"status": "ok", "summary": prompt[:120]})

    props = schema.get("properties", {})
    obj: Dict[str, Any] = {}
    for key, prop in props.items():
        if "enum" in prop and prop["enum"]:
            obj[key] = prop["enum"][0]
            continue
        ptype = prop.get("type", "string")
        if isinstance(ptype, list):
            ptype = next((t for t in ptype if t != "null"), "string")
        if ptype == "string":
            obj[key] = f"stub_{key}"
        elif ptype == "integer":
            obj[key] = int(prop.get("minimum", 1))
        elif ptype == "number":
            obj[key] = float(prop.get("minimum", 1.0))
        elif ptype == "boolean":
            obj[key] = False
        elif ptype == "array":
            item_schema = prop.get("items", {})
            min_items = int(prop.get("minItems", 1))
            if item_schema.get("type") == "object":
                obj[key] = [json.loads(_generate_schema_conforming_stub(item_schema, prompt))] * max(1, min_items)
            elif "enum" in item_schema and item_schema["enum"]:
                obj[key] = [item_schema["enum"][0]] * max(1, min_items)
            else:
                obj[key] = [f"stub_{key}_item"] * max(1, min_items)
        elif ptype == "object":
            obj[key] = json.loads(_generate_schema_conforming_stub(prop, prompt))
        else:
            obj[key] = None
    return json.dumps(obj)


class UnifiedProviderProxy:
    """Normalizes structured JSON LLM calls across AWS Bedrock, Vertex AI, and OpenAI."""

    def __init__(self, region_name: Optional[str] = None) -> None:
        self.region_name = region_name or os.getenv("AWS_REGION", "us-west-2")
        self._bedrock_client: Any = None

    def _get_bedrock_client(self) -> Any:
        if self._bedrock_client is None:
            import boto3  # type: ignore
            from botocore.config import Config  # type: ignore

            cfg = Config(
                region_name=self.region_name,
                read_timeout=60,
                connect_timeout=10,
                retries={"max_attempts": 1, "mode": "standard"},
            )
            self._bedrock_client = boto3.client(
                "bedrock-runtime", region_name=self.region_name, config=cfg
            )
        return self._bedrock_client

    def invoke_structured(
        self,
        *,
        provider: str,
        model_id: str,
        prompt: str,
        output_schema: Optional[Dict[str, Any]] = None,
        system_prompt: Optional[str] = None,
        max_output_tokens: int = 1024,
        temperature: float = 0.0,
        live: bool = False,
        max_throttle_retries: int = 12,
    ) -> ProviderInvocationResult:
        """Invoke a normalized structured JSON completion on bedrock, vertex, or openai."""
        canonical = provider.lower().strip()
        if canonical in ("aws_bedrock", "bedrock"):
            if live or os.getenv("FINOPS_LIVE_BEDROCK", "0") == "1":
                return self._invoke_bedrock_converse(
                    model_id=model_id,
                    prompt=prompt,
                    output_schema=output_schema,
                    system_prompt=system_prompt,
                    max_output_tokens=max_output_tokens,
                    temperature=temperature,
                    max_throttle_retries=max_throttle_retries,
                )
            return self._offline_structured_stub("bedrock", model_id, prompt, output_schema)

        if canonical in ("google_vertex", "vertex"):
            if live:
                if os.getenv("GOOGLE_API_KEY") or os.getenv("GOOGLE_CLOUD_PROJECT"):
                    return self._invoke_vertex_genai(
                        model_id=model_id,
                        prompt=prompt,
                        output_schema=output_schema,
                        system_prompt=system_prompt,
                        max_output_tokens=max_output_tokens,
                        temperature=temperature,
                    )
                raise ProviderUpstreamError(
                    provider="vertex",
                    model_id=model_id,
                    status_code=503,
                    message="Vertex live credentials not configured.",
                )
            return self._offline_structured_stub("vertex", model_id, prompt, output_schema)

        if canonical == "openai":
            if live:
                if os.getenv("OPENAI_API_KEY"):
                    return self._invoke_openai(
                        model_id=model_id,
                        prompt=prompt,
                        output_schema=output_schema,
                        system_prompt=system_prompt,
                        max_output_tokens=max_output_tokens,
                        temperature=temperature,
                    )
                raise ProviderUpstreamError(
                    provider="openai",
                    model_id=model_id,
                    status_code=503,
                    message="OpenAI live credentials not configured.",
                )
            return self._offline_structured_stub("openai", model_id, prompt, output_schema)

        raise ProviderUpstreamError(
            provider=canonical,
            model_id=model_id,
            status_code=400,
            message=f"Unsupported provider '{provider}'",
        )

    def _invoke_bedrock_converse(
        self,
        *,
        model_id: str,
        prompt: str,
        output_schema: Optional[Dict[str, Any]],
        system_prompt: Optional[str],
        max_output_tokens: int,
        temperature: float,
        max_throttle_retries: int,
    ) -> ProviderInvocationResult:
        from botocore.exceptions import ClientError  # type: ignore

        client = self._get_bedrock_client()
        full_prompt = build_structured_json_prompt(prompt, output_schema)
        spec = MODEL_CATALOG.get(model_id)

        kwargs: Dict[str, Any] = {
            "modelId": model_id,
            "messages": [{"role": "user", "content": [{"text": full_prompt}]}],
            "inferenceConfig": {
                "maxTokens": max(64, int(max_output_tokens)),
                "temperature": float(temperature),
            },
        }
        if system_prompt:
            kwargs["system"] = [{"text": system_prompt}]

        attempt = 0
        while True:
            attempt += 1
            t0 = time.perf_counter()
            try:
                resp = client.converse(**kwargs)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                usage = resp.get("usage", {})
                in_tok = int(usage.get("inputTokens", 0))
                out_tok = int(usage.get("outputTokens", 0))
                blocks = resp.get("output", {}).get("message", {}).get("content", [])
                text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
                cost_usd = (
                    spec.estimate_cost_usd(in_tok, out_tok)
                    if spec
                    else round((in_tok * 3.0 + out_tok * 15.0) / 1_000_000.0, 7)
                )
                return ProviderInvocationResult(
                    model_id=model_id,
                    provider="bedrock",
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    latency_ms=round(elapsed_ms, 2),
                    cost_usd=cost_usd,
                    output_text=text,
                    execution_mode="bedrock_converse_live",
                )
            except ClientError as exc:
                err_code = exc.response.get("Error", {}).get("Code", "")
                http_status = int(
                    exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 500)
                )
                is_throttle = err_code in (
                    "ThrottlingException",
                    "TooManyRequestsException",
                    "ServiceQuotaExceededException",
                ) or http_status == 429
                is_transient_5xx = err_code in (
                    "ServiceUnavailableException",
                    "InternalServerException",
                    "ModelTimeoutException",
                ) or http_status >= 500
                if (is_throttle or is_transient_5xx) and attempt <= max_throttle_retries:
                    sleep_s = min(30.0, (1.5 * (1.7 ** (attempt - 1))) + random.uniform(0.3, 1.2))
                    time.sleep(sleep_s)
                    continue
                if is_throttle:
                    raise ProviderRateLimitError("bedrock", model_id, str(exc)) from exc
                raise ProviderUpstreamError(
                    "bedrock", model_id, status_code=http_status, message=str(exc)
                ) from exc

    def _invoke_vertex_genai(
        self,
        *,
        model_id: str,
        prompt: str,
        output_schema: Optional[Dict[str, Any]],
        system_prompt: Optional[str],
        max_output_tokens: int,
        temperature: float,
    ) -> ProviderInvocationResult:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        api_key = os.getenv("GOOGLE_API_KEY")
        if api_key:
            client = genai.Client(api_key=api_key)
        else:
            client = genai.Client(
                vertexai=True,
                project=os.getenv("GOOGLE_CLOUD_PROJECT"),
                location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
            )

        full_prompt = build_structured_json_prompt(prompt, output_schema)
        config_kwargs: Dict[str, Any] = {
            "temperature": float(temperature),
            "max_output_tokens": int(max_output_tokens),
            "response_mime_type": "application/json",
        }
        if system_prompt:
            config_kwargs["system_instruction"] = system_prompt

        t0 = time.perf_counter()
        try:
            resp = client.models.generate_content(
                model=model_id,
                contents=full_prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            usage = getattr(resp, "usage_metadata", None)
            in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
            out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
            text = getattr(resp, "text", "") or ""
            spec = MODEL_CATALOG.get(model_id)
            cost_usd = spec.estimate_cost_usd(in_tok, out_tok) if spec else 0.0
            return ProviderInvocationResult(
                model_id=model_id,
                provider="vertex",
                input_tokens=in_tok,
                output_tokens=out_tok,
                latency_ms=round(elapsed_ms, 2),
                cost_usd=cost_usd,
                output_text=text,
                execution_mode="vertex_live",
            )
        except Exception as exc:
            status = 429 if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc) else 503
            if status == 429:
                raise ProviderRateLimitError("vertex", model_id, str(exc)) from exc
            raise ProviderUpstreamError("vertex", model_id, status_code=status, message=str(exc)) from exc

    def _invoke_openai(
        self,
        *,
        model_id: str,
        prompt: str,
        output_schema: Optional[Dict[str, Any]],
        system_prompt: Optional[str],
        max_output_tokens: int,
        temperature: float,
    ) -> ProviderInvocationResult:
        from openai import OpenAI  # type: ignore

        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        full_prompt = build_structured_json_prompt(prompt, output_schema)
        messages: List[Dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": full_prompt})

        t0 = time.perf_counter()
        try:
            resp = client.chat.completions.create(
                model=model_id,
                messages=messages,
                temperature=float(temperature),
                max_tokens=int(max_output_tokens),
                response_format={"type": "json_object"},
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            usage = resp.usage
            in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
            out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
            text = (resp.choices[0].message.content or "") if resp.choices else ""
            spec = MODEL_CATALOG.get(model_id)
            cost_usd = spec.estimate_cost_usd(in_tok, out_tok) if spec else 0.0
            return ProviderInvocationResult(
                model_id=model_id,
                provider="openai",
                input_tokens=in_tok,
                output_tokens=out_tok,
                latency_ms=round(elapsed_ms, 2),
                cost_usd=cost_usd,
                output_text=text,
                execution_mode="openai_live",
            )
        except Exception as exc:
            status = getattr(exc, "status_code", 503) or 503
            if status == 429:
                raise ProviderRateLimitError("openai", model_id, str(exc)) from exc
            raise ProviderUpstreamError("openai", model_id, status_code=int(status), message=str(exc)) from exc

    def _offline_structured_stub(
        self,
        provider: str,
        model_id: str,
        prompt: str,
        output_schema: Optional[Dict[str, Any]],
    ) -> ProviderInvocationResult:
        stub_text = _generate_schema_conforming_stub(output_schema, prompt)
        in_tok = max(32, len(prompt) // 4)
        out_tok = max(16, len(stub_text) // 4)
        spec = MODEL_CATALOG.get(model_id)
        cost_usd = spec.estimate_cost_usd(in_tok, out_tok) if spec else 0.00005
        return ProviderInvocationResult(
            model_id=model_id,
            provider=provider,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=12.0,
            cost_usd=cost_usd,
            output_text=stub_text,
            execution_mode="offline_stub",
        )


class BaseProviderAdapter:
    """Unified invocation interface used by legacy /api/route & controlled fault-injection lab."""

    provider_name: ProviderName

    def __init__(self, provider_name: ProviderName, proxy: Optional[UnifiedProviderProxy] = None):
        self.provider_name = provider_name
        self.proxy = proxy or UnifiedProviderProxy()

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
        # Controlled 429 fault injection for chaos testing
        if simulated_429_rate > 0.0 and rng.random() < simulated_429_rate:
            raise ProviderRateLimitError(
                provider=model.provider.value,
                model_id=model.model_id,
                message=(
                    f"HTTP 429 ThrottlingException from {model.provider.value} "
                    f"({model.model_id}) on attempt {attempt}"
                ),
            )

        if (
            model.supports_live_bedrock
            and os.getenv("FINOPS_LIVE_BEDROCK", "0") == "1"
            and simulated_429_rate == 0.0
        ):
            try:
                return self.proxy.invoke_structured(
                    provider="bedrock",
                    model_id=model.model_id,
                    prompt=prompt[:4000],
                    max_output_tokens=min(expected_output_tokens, 512),
                    live=True,
                )
            except Exception:
                pass

        return self._simulate_invocation(
            model=model,
            prompt=prompt,
            category=category,
            input_tokens=input_tokens,
            expected_output_tokens=expected_output_tokens,
            rng=rng,
        )

    def _simulate_invocation(
        self,
        model: ModelSpec,
        prompt: str,
        category: TaskCategory,
        input_tokens: int,
        expected_output_tokens: int,
        rng: random.Random,
    ) -> ProviderInvocationResult:
        tok_jitter = rng.uniform(0.92, 1.09)
        actual_out = max(24, int(round(expected_output_tokens * tok_jitter)))
        tail_multiplier = 1.0 + max(0.0, rng.gauss(0.04, 0.11))
        if rng.random() < 0.08:
            tail_multiplier += rng.uniform(0.18, 0.34)
        latency_ms = round(
            (model.base_latency_ms + actual_out * model.ms_per_output_token) * tail_multiplier,
            2,
        )
        cost_usd = model.estimate_cost_usd(input_tokens, actual_out)
        digest = hashlib.sha256(f"{model.model_id}:{prompt[:120]}".encode()).hexdigest()[:10]
        preview = (
            f"[{model.display_name} | {category.value} | ref:{digest}] "
            f"Completed structured sandbox step ({actual_out} output tokens, "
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
            execution_mode="sandbox_preview",
        )


def get_adapter_registry() -> Dict[ProviderName, BaseProviderAdapter]:
    proxy = UnifiedProviderProxy()
    return {p: BaseProviderAdapter(p, proxy=proxy) for p in ProviderName}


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
        adjacent = [
            s for s in MODEL_CATALOG.values() if s.provider == preferred_provider
        ]
        if adjacent:
            adjacent.sort(key=lambda m: 0 if m.tier == tier else 1)
            return [adjacent[0]] + specs
    return specs
