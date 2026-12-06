import rawBenchmark from "@/data/benchmarkResults.json"

export type TaskCategory =
  | "extraction"
  | "classification"
  | "rag_synthesis"
  | "code_sql"
  | "multi_step_reasoning"

export type RoutingPolicy =
  | "tiered_finops"
  | "all_frontier"
  | "lightweight_only"

export type ProviderId =
  | "aws_bedrock"
  | "google_vertex"
  | "openai"
  | "open_weight"

export interface BenchmarkTask {
  task_id: string
  title: string
  business_unit: string
  category: TaskCategory
  monthly_volume: number
  core_tier: "lightweight" | "balanced" | "frontier"
  core_model: string
  core_provider: ProviderId
  complexity_score: number
  cost_usd: number
  latency_ms: number
  quality_score: number
  total_tokens: number
  frontier_cost_usd: number
  lightweight_cost_usd: number
  frontier_quality_score: number
  lightweight_quality_score: number
  frontier_latency_ms: number
  cost_savings_pct: number
  projected_monthly_savings_usd: number
}

export interface PolicySummary {
  policy: string
  preferred_provider: string
  task_count: number
  total_steps: number
  total_cost_usd: number
  avg_cost_per_workflow_usd: number
  cost_per_1k_workflows_usd: number
  avg_latency_ms: number
  p50_latency_ms: number
  p95_latency_ms: number
  avg_quality_score: number
  min_quality_score: number
  total_input_tokens: number
  total_output_tokens: number
  tier_distribution: Record<string, number>
  provider_distribution: Record<string, number>
  cost_reduction_vs_frontier_pct?: number
  p95_latency_reduction_vs_frontier_pct?: number
  quality_delta_vs_frontier_pct?: number
}

export interface ProviderComparisonRow {
  provider: ProviderId
  frontier_cost_per_1k_usd: number
  tiered_cost_per_1k_usd: number
  cost_reduction_pct: number
  frontier_p95_latency_ms: number
  tiered_p95_latency_ms: number
  p95_latency_reduction_pct: number
  frontier_quality_pct: number
  tiered_quality_pct: number
  quality_delta_pct: number
}

export interface CategoryBreakdownRow {
  category: TaskCategory
  task_count: number
  frontier_cost_usd: number
  tiered_cost_usd: number
  lightweight_cost_usd: number
  cost_reduction_pct: number
  frontier_quality_pct: number
  tiered_quality_pct: number
  lightweight_quality_pct: number
  quality_delta_pct: number
  frontier_p95_ms: number
  tiered_p95_ms: number
  lightweight_p95_ms: number
}

export interface FailoverStressResult {
  burst_requests: number
  simulated_429_rate: number
  recovered_requests: number
  recovery_rate_pct: number
  injected_429_events: number
  circuit_open_skips?: number
  steps_with_failover: number
  p95_latency_ms: number
  provider_distribution: Record<string, number>
  circuit_breakers: Record<
    string,
    {
      provider: string
      state: string
      consecutive_failures: number
      total_429s: number
      total_failovers: number
    }
  >
}

export interface BenchmarkResults {
  generated_at: string
  benchmark_version: string
  task_count: number
  total_steps_evaluated: number
  headline_metrics: {
    blended_cost_reduction_pct: number
    p95_latency_reduction_pct: number
    quality_delta_pct: number
    tiered_avg_quality_pct: number
    frontier_avg_quality_pct: number
    lightweight_avg_quality_pct: number
    failover_429_recovery_rate_pct: number
    injected_429_events_recovered: number
    projected_enterprise_monthly_savings_usd: number
  }
  policies: {
    all_frontier: PolicySummary
    tiered_finops: PolicySummary
    lightweight_only: PolicySummary
  }
  provider_comparison: ProviderComparisonRow[]
  category_breakdown: CategoryBreakdownRow[]
  failover_stress_test: FailoverStressResult
  tasks: BenchmarkTask[]
}

export interface FailoverEvent {
  attempt: number
  provider: string
  model_id: string
  error_code: number
  backoff_ms: number
  circuit_state: string
  action: string
}

export interface StepTraceSpan {
  trace_id: string
  span_id: string
  parent_span_id: string | null
  step_id: string
  step_name: string
  category: string
  complexity_score: number
  assigned_tier: string
  provider: string
  model_id: string
  execution_mode: string
  input_tokens: number
  output_tokens: number
  latency_ms: number
  cost_usd: number
  quality_score: number
  fallback_triggered: boolean
  budget_downgraded: boolean
  failover_events: FailoverEvent[]
  otel_attributes: Record<string, unknown>
  langfuse_metadata: Record<string, unknown>
  output_preview: string
}

export interface RouteResponse {
  workflow_id: string
  trace_id: string
  policy: string
  status: string
  budget_cap_usd: number
  total_cost_usd: number
  budget_utilization_pct: number
  baseline_frontier_cost_usd: number
  cost_savings_pct: number
  total_input_tokens: number
  total_output_tokens: number
  total_latency_ms: number
  avg_quality_score: number
  failover_count: number
  failover_recovered: boolean
  steps: StepTraceSpan[]
  circuit_breaker_snapshot: Record<
    string,
    {
      provider: string
      state: string
      consecutive_failures: number
      total_429s: number
      total_failovers: number
    }
  >
  warning: string | null
  source?: "live_api" | "client_fallback"
}

export interface IntakeAssessment {
  use_case_name: string
  business_unit: string
  feasibility_score: number
  readiness_tier: string
  recommended_policy: string
  recommended_primary_model: string
  recommended_fallback_model: string
  estimated_monthly_frontier_usd: number
  estimated_monthly_tiered_usd: number
  estimated_monthly_savings_usd: number
  estimated_savings_pct: number
  estimated_p95_latency_ms: number
  sla_compliant: boolean
  governance_controls: string[]
  risk_flags: string[]
  implementation_wave: string
}

export const INITIAL_BENCHMARK: BenchmarkResults =
  rawBenchmark as unknown as BenchmarkResults

export const OCEAN_THEME = {
  id: "ocean",
  name: "Ocean",
  tagline: "Cobalt · Sky · Mint",
  meshColors: ["#0c1e4a", "#2563eb", "#0284c7", "#14b8a6"] as [
    string,
    string,
    string,
    string,
  ],
  promoGradient:
    "linear-gradient(125deg, #0c1e4a 0%, #1d4ed8 42%, #0284c7 76%, #0d9488 100%)",
}

export const CATEGORY_LABELS: Record<TaskCategory, string> = {
  extraction: "Extraction",
  classification: "Classification",
  rag_synthesis: "RAG Synthesis",
  code_sql: "Code & SQL",
  multi_step_reasoning: "Multi-Step Reasoning",
}

export const PROVIDER_LABELS: Record<string, string> = {
  aws_bedrock: "AWS Bedrock",
  google_vertex: "Google Vertex AI",
  openai: "OpenAI",
  open_weight: "Open-Weight (vLLM)",
}

export function formatUsd(value: number, decimals = 4): string {
  if (value >= 1000) {
    return `$${value.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
  }
  if (value >= 1) {
    return `$${value.toFixed(2)}`
  }
  return `$${value.toFixed(decimals)}`
}

/** Deterministic client-side fallback mirroring backend/app/router.py when /api/* is offline. */
export function simulateRouteClient(params: {
  prompt: string
  category: TaskCategory
  policy: RoutingPolicy
  preferred_provider: ProviderId | ""
  budget_cap_usd: number
  simulated_429_rate: number
}): RouteResponse {
  const models: Record<
    string,
    {
      provider: ProviderId
      tier: "lightweight" | "balanced" | "frontier"
      in1m: number
      out1m: number
      baseMs: number
      msPerTok: number
      qual: number
    }
  > = {
    "anthropic.claude-3-5-sonnet": {
      provider: "aws_bedrock",
      tier: "frontier",
      in1m: 3.0,
      out1m: 15.0,
      baseMs: 820,
      msPerTok: 2.35,
      qual: 0.964,
    },
    "gemini-2.5-pro": {
      provider: "google_vertex",
      tier: "frontier",
      in1m: 1.25,
      out1m: 10.0,
      baseMs: 790,
      msPerTok: 2.2,
      qual: 0.963,
    },
    "gpt-4.1": {
      provider: "openai",
      tier: "frontier",
      in1m: 2.0,
      out1m: 8.0,
      baseMs: 760,
      msPerTok: 2.15,
      qual: 0.962,
    },
    "qwen3-32b": {
      provider: "open_weight",
      tier: "balanced",
      in1m: 0.2,
      out1m: 0.4,
      baseMs: 250,
      msPerTok: 0.84,
      qual: 0.942,
    },
    "gemini-2.5-flash": {
      provider: "google_vertex",
      tier: "lightweight",
      in1m: 0.15,
      out1m: 0.6,
      baseMs: 205,
      msPerTok: 0.72,
      qual: 0.948,
    },
    "amazon.nova-lite-v1:0": {
      provider: "aws_bedrock",
      tier: "lightweight",
      in1m: 0.06,
      out1m: 0.24,
      baseMs: 175,
      msPerTok: 0.62,
      qual: 0.952,
    },
    "gpt-4.1-mini": {
      provider: "openai",
      tier: "lightweight",
      in1m: 0.4,
      out1m: 1.6,
      baseMs: 230,
      msPerTok: 0.8,
      qual: 0.944,
    },
  }

  const pickModel = (tier: "lightweight" | "balanced" | "frontier") => {
    if (params.preferred_provider === "google_vertex") {
      return tier === "frontier" ? "gemini-2.5-pro" : "gemini-2.5-flash"
    }
    if (params.preferred_provider === "openai") {
      return tier === "frontier" ? "gpt-4.1" : "gpt-4.1-mini"
    }
    if (params.preferred_provider === "open_weight") {
      return "qwen3-32b"
    }
    if (tier === "frontier") return "anthropic.claude-3-5-sonnet"
    if (tier === "balanced") return "qwen3-32b"
    return "amazon.nova-lite-v1:0"
  }

  const coreTier: "lightweight" | "balanced" | "frontier" =
    params.policy === "all_frontier"
      ? "frontier"
      : params.policy === "lightweight_only"
        ? "lightweight"
        : params.category === "multi_step_reasoning"
          ? "frontier"
          : params.category === "rag_synthesis" || params.category === "code_sql"
            ? "balanced"
            : "lightweight"

  const stepSpecs: {
    id: string
    name: string
    cat: TaskCategory
    comp: number
    tier: "lightweight" | "balanced" | "frontier"
    inTok: number
    outTok: number
  }[] = [
    {
      id: "step-1",
      name: "intake_triage_and_guardrail",
      cat: "classification",
      comp: 0.24,
      tier: params.policy === "all_frontier" ? "frontier" : "lightweight",
      inTok: 420,
      outTok: 115,
    },
    {
      id: "step-2",
      name: "core_execution_step",
      cat: params.category,
      comp:
        params.category === "multi_step_reasoning"
          ? 0.89
          : params.category === "code_sql"
            ? 0.64
            : params.category === "rag_synthesis"
              ? 0.59
              : 0.28,
      tier: coreTier,
      inTok: Math.max(950, params.prompt.length * 14),
      outTok: params.category === "multi_step_reasoning" ? 640 : 410,
    },
    {
      id: "step-3",
      name: "schema_validation_and_formatting",
      cat: "extraction",
      comp: 0.21,
      tier: params.policy === "all_frontier" ? "frontier" : "lightweight",
      inTok: 480,
      outTok: 150,
    },
  ]

  const traceId = `tr${Date.now().toString(16).padStart(30, "0").slice(0, 30)}`
  let spent = 0
  let frontierBase = 0
  let totalIn = 0
  let totalOut = 0
  let totalLat = 0
  let failovers = 0
  let warning: string | null = null

  const steps: StepTraceSpan[] = stepSpecs.map((s, idx) => {
    let modelId = pickModel(s.tier)
    let spec = models[modelId]
    let budgetDowngraded = false
    const estCost = (s.inTok / 1e6) * spec.in1m + (s.outTok / 1e6) * spec.out1m

    if (spent + estCost > params.budget_cap_usd) {
      modelId = "amazon.nova-lite-v1:0"
      spec = models[modelId]
      budgetDowngraded = true
      warning = `Budget guardrail downgraded '${s.name}' to stay within $${params.budget_cap_usd.toFixed(4)} cap.`
    }

    const events: FailoverEvent[] = []
    let fallbackTriggered = false
    let backoffMs = 0

    if (params.simulated_429_rate >= 0.25 && (idx === 1 || params.simulated_429_rate >= 0.6)) {
      fallbackTriggered = true
      failovers += 1
      backoffMs = 82.4
      events.push({
        attempt: 1,
        provider: spec.provider,
        model_id: modelId,
        error_code: 429,
        backoff_ms: 82.4,
        circuit_state: "OPEN",
        action: "failover_next_provider",
      })
      modelId =
        spec.tier === "frontier"
          ? "gemini-2.5-pro"
          : spec.provider === "aws_bedrock"
            ? "gemini-2.5-flash"
            : "qwen3-32b"
      spec = models[modelId]
    }

    const cost = Number(
      ((s.inTok / 1e6) * spec.in1m + (s.outTok / 1e6) * spec.out1m).toFixed(7)
    )
    const fCost =
      (s.inTok / 1e6) * 3.0 + (s.outTok / 1e6) * 15.0
    const lat = Number(
      (spec.baseMs + s.outTok * spec.msPerTok + backoffMs).toFixed(1)
    )

    spent += cost
    frontierBase += fCost
    totalIn += s.inTok
    totalOut += s.outTok
    totalLat += lat

    return {
      trace_id: traceId,
      span_id: `sp${idx + 1}a9c4e7f1b0d28`,
      parent_span_id: idx > 0 ? `sp${idx}a9c4e7f1b0d28` : null,
      step_id: s.id,
      step_name: s.name,
      category: s.cat,
      complexity_score: s.comp,
      assigned_tier: spec.tier,
      provider: spec.provider,
      model_id: modelId,
      execution_mode: "client_sim_fallback",
      input_tokens: s.inTok,
      output_tokens: s.outTok,
      latency_ms: lat,
      cost_usd: cost,
      quality_score: Number((spec.qual - (budgetDowngraded ? 0.02 : 0)).toFixed(4)),
      fallback_triggered: fallbackTriggered,
      budget_downgraded: budgetDowngraded,
      failover_events: events,
      otel_attributes: {
        "gen_ai.system": spec.provider,
        "gen_ai.request.model": modelId,
        "finops.routing.tier": spec.tier,
        "finops.cost.usd": cost,
        "finops.fallback.triggered": fallbackTriggered,
      },
      langfuse_metadata: {
        observation_type: "generation",
        model: modelId,
      },
      output_preview: `[${modelId}] Structured enterprise output generated (${s.outTok} tokens, $${cost.toFixed(6)} USD, ${lat} ms).`,
    }
  })

  const avgQ =
    steps.reduce((acc, s) => acc + s.quality_score, 0) / Math.max(1, steps.length)

  return {
    workflow_id: "wf-sandbox-live",
    trace_id: traceId,
    policy: params.policy,
    status: "completed",
    budget_cap_usd: params.budget_cap_usd,
    total_cost_usd: Number(spent.toFixed(7)),
    budget_utilization_pct: Number(
      ((spent / Math.max(params.budget_cap_usd, 1e-9)) * 100).toFixed(2)
    ),
    baseline_frontier_cost_usd: Number(frontierBase.toFixed(7)),
    cost_savings_pct: Number(
      (((frontierBase - spent) / Math.max(frontierBase, 1e-9)) * 100).toFixed(2)
    ),
    total_input_tokens: totalIn,
    total_output_tokens: totalOut,
    total_latency_ms: Number(totalLat.toFixed(2)),
    avg_quality_score: Number(avgQ.toFixed(4)),
    failover_count: failovers,
    failover_recovered: true,
    steps,
    circuit_breaker_snapshot: {
      aws_bedrock: {
        provider: "aws_bedrock",
        state: failovers > 0 ? "OPEN" : "CLOSED",
        consecutive_failures: failovers > 0 ? 2 : 0,
        total_429s: failovers,
        total_failovers: failovers,
      },
      google_vertex: {
        provider: "google_vertex",
        state: "CLOSED",
        consecutive_failures: 0,
        total_429s: 0,
        total_failovers: 0,
      },
      openai: {
        provider: "openai",
        state: "CLOSED",
        consecutive_failures: 0,
        total_429s: 0,
        total_failovers: 0,
      },
      open_weight: {
        provider: "open_weight",
        state: "CLOSED",
        consecutive_failures: 0,
        total_429s: 0,
        total_failovers: 0,
      },
    },
    warning,
    source: "client_fallback",
  }
}

export function simulateIntakeClient(params: {
  use_case_name: string
  business_unit: string
  category: TaskCategory
  monthly_requests: number
  latency_sla_ms: number
  contains_pii: boolean
  existing_eval_dataset: boolean
}): IntakeAssessment {
  const frontierUnit = (1400 / 1e6) * 3.0 + (450 / 1e6) * 15.0
  const isLight =
    params.category === "extraction" || params.category === "classification"
  const isReason = params.category === "multi_step_reasoning"
  const primaryModel = isLight
    ? "amazon.nova-lite-v1:0"
    : isReason
      ? "anthropic.claude-3-5-sonnet"
      : "gemini-2.5-flash"
  const fallbackModel = isLight
    ? "gemini-2.5-flash"
    : isReason
      ? "gemini-2.5-pro"
      : "qwen3-32b"
  const primaryUnit = isLight
    ? (1400 / 1e6) * 0.06 + (450 / 1e6) * 0.24
    : isReason
      ? frontierUnit
      : (1400 / 1e6) * 0.15 + (450 / 1e6) * 0.6
  const share = isLight ? 0.08 : isReason ? 0.72 : 0.28
  const tieredUnit = share * frontierUnit + (1 - share) * primaryUnit
  const mFrontier = Number((frontierUnit * params.monthly_requests).toFixed(2))
  const mTiered = Number((tieredUnit * params.monthly_requests).toFixed(2))
  const mSave = Number(Math.max(0, mFrontier - mTiered).toFixed(2))
  const savePct = mFrontier > 0 ? Number(((mSave / mFrontier) * 100).toFixed(1)) : 0
  const estP95 = isLight ? 710 : isReason ? 2140 : 1090
  const slaOk = estP95 <= params.latency_sla_ms
  let score = 68 + (params.monthly_requests >= 50000 ? 12 : 6) + (savePct >= 50 ? 10 : 4)
  if (slaOk) score += 6
  else score -= 8
  if (params.existing_eval_dataset) score += 5
  else score -= 4
  if (params.contains_pii) score -= 5
  score = Math.max(40, Math.min(98, score))

  return {
    use_case_name: params.use_case_name,
    business_unit: params.business_unit,
    feasibility_score: score,
    readiness_tier:
      score >= 82
        ? "Production Ready"
        : score >= 68
          ? "Pilot Candidate"
          : "Discovery & Guardrails First",
    recommended_policy: "tiered_finops",
    recommended_primary_model: primaryModel,
    recommended_fallback_model: fallbackModel,
    estimated_monthly_frontier_usd: mFrontier,
    estimated_monthly_tiered_usd: mTiered,
    estimated_monthly_savings_usd: mSave,
    estimated_savings_pct: savePct,
    estimated_p95_latency_ms: estP95,
    sla_compliant: slaOk,
    governance_controls: [
      "OpenTelemetry GenAI span + LangFuse cost attribution per workflow",
      "Hard per-workflow USD & token budget cap with safe downgrade policy",
      "Multi-provider circuit breaker with 429 exponential-backoff failover",
      ...(params.contains_pii
        ? ["Zero-retention VPC endpoint (Bedrock / Private vLLM) + PII redaction"]
        : []),
    ],
    risk_flags: [
      ...(params.contains_pii
        ? ["PII payload requires zero-data-retention provider allowlist"]
        : []),
      ...(!params.existing_eval_dataset
        ? ["No golden evaluation dataset yet — create 50-task baseline first"]
        : []),
      ...(!slaOk
        ? [`Projected p95 (${estP95} ms) exceeds SLA (${params.latency_sla_ms} ms)`]
        : []),
    ],
    implementation_wave:
      score >= 82
        ? "Wave 1 (0–30 days)"
        : score >= 68
          ? "Wave 2 (30–60 days)"
          : "Wave 3 (60–90 days)",
  }
}
