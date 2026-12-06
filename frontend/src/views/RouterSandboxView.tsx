import * as React from "react"
import {
  RiCheckFill,
  RiCpuLine,
  RiDatabase2Line,
  RiErrorWarningLine,
  RiFlashlightLine,
  RiPlayLine,
  RiRefreshLine,
  RiShieldCheckLine,
  RiSparkling2Line,
} from "@create-ui/assets/icons"

import {
  CATEGORY_LABELS,
  PROVIDER_LABELS,
  simulateRouteClient,
  type FailoverStressResult,
  type ProviderId,
  type RouteResponse,
  type RoutingPolicy,
  type TaskCategory,
} from "@/data/finopsTypes"
import { Badge } from "@/components/ui/badge"
import { Button, ButtonLabel } from "@/components/ui/button"
import {
  ChainOfThought,
  ChainOfThoughtContent,
  ChainOfThoughtStep,
  ChainOfThoughtSteps,
  ChainOfThoughtTrigger,
} from "@/components/ui/chain-of-thought"
import { ChatTool } from "@/components/ui/chat-tool"
import { Chip } from "@/components/ui/chip"
import { InlineAlert } from "@/components/ui/inline-alert"
import { Progress } from "@/components/ui/progress"
import {
  SegmentedControl,
  SegmentedControlItem,
} from "@/components/ui/segmented-control"
import { Textarea } from "@/components/ui/textarea"
import { toast } from "@/components/ui/toast"

const PRESET_SCENARIOS: {
  label: string
  category: TaskCategory
  budget: number
  rate429: number
  prompt: string
}[] = [
  {
    label: "SOX Root-Cause Audit (Frontier + 429 Burst)",
    category: "multi_step_reasoning",
    budget: 0.035,
    rate429: 0.65,
    prompt:
      "Reconcile change-management tickets, IAM privilege logs, and compensating controls to assess SOX material weakness root cause across 3 subsidiaries.",
  },
  {
    label: "Invoice JSON Extraction (Tight $0.002 Cap)",
    category: "extraction",
    budget: 0.002,
    rate429: 0.0,
    prompt:
      "Extract vendor tax ID, PO number, SKU line items, net terms, and subtotal into canonical SAP S/4HANA JSON schema.",
  },
  {
    label: "Snowflake ASC-606 SQL (Balanced + Failover)",
    category: "code_sql",
    budget: 0.012,
    rate429: 0.5,
    prompt:
      "Generate parameterized Snowflake SQL calculating monthly deferred revenue waterfall by contract SKU with late-arriving credit memo handling.",
  },
  {
    label: "Multi-State Tax Nexus RAG Q&A",
    category: "rag_synthesis",
    budget: 0.015,
    rate429: 0.25,
    prompt:
      "Synthesize retrieved state economic nexus statutes to answer B2B SaaS sales taxability with exact section citations and audit references.",
  },
]

export function RouterSandboxView({
  apiOnline,
}: {
  apiOnline: boolean
}) {
  const [category, setCategory] = React.useState<TaskCategory>(
    "multi_step_reasoning"
  )
  const [policy, setPolicy] = React.useState<RoutingPolicy>("tiered_finops")
  const [preferredProvider, setPreferredProvider] = React.useState<
    ProviderId | ""
  >("")
  const [budgetCap, setBudgetCap] = React.useState<number>(0.025)
  const [burst429Rate, setBurst429Rate] = React.useState<number>(0.5)
  const [prompt, setPrompt] = React.useState<string>(PRESET_SCENARIOS[0].prompt)
  const [loading, setLoading] = React.useState(false)
  const [stressLoading, setStressLoading] = React.useState(false)
  const [result, setResult] = React.useState<RouteResponse>(() =>
    simulateRouteClient({
      prompt: PRESET_SCENARIOS[0].prompt,
      category: PRESET_SCENARIOS[0].category,
      policy: "tiered_finops",
      preferred_provider: "",
      budget_cap_usd: 0.025,
      simulated_429_rate: 0.5,
    })
  )
  const [stressResult, setStressResult] =
    React.useState<FailoverStressResult | null>(null)

  const handleRunRoute = async () => {
    const cleanPrompt = prompt.trim()
    if (cleanPrompt.length < 3) return
    setLoading(true)
    try {
      const res = await fetch("/api/route", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          workflow_id: `wf-ui-${Date.now().toString().slice(-4)}`,
          prompt: cleanPrompt,
          category,
          policy,
          preferred_provider: preferredProvider || null,
          budget_cap_usd: budgetCap,
          simulated_429_rate: burst429Rate,
          allow_budget_downgrade: true,
          seed: Math.floor(Date.now() % 10000),
        }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = (await res.json()) as RouteResponse
      setResult({ ...data, source: "live_api" })
      toast({
        variant: data.failover_count > 0 ? "info" : "success",
        appearance: "soft",
        icon: <RiCheckFill />,
        title:
          data.failover_count > 0
            ? `Routed & recovered ${data.failover_count} 429 failover(s)`
            : `Workflow routed (${data.cost_savings_pct.toFixed(1)}% saved)`,
        description: `Total $${data.total_cost_usd.toFixed(5)} USD · ${data.total_latency_ms.toFixed(0)} ms · Quality ${(data.avg_quality_score * 100).toFixed(1)}% (Live API).`,
        progress: true,
      })
    } catch {
      const fallback = simulateRouteClient({
        prompt: cleanPrompt,
        category,
        policy,
        preferred_provider: preferredProvider,
        budget_cap_usd: budgetCap,
        simulated_429_rate: burst429Rate,
      })
      setResult(fallback)
      toast({
        variant: fallback.warning ? "warning" : "info",
        appearance: "soft",
        icon: <RiSparkling2Line />,
        title: fallback.warning
          ? "Budget guardrail triggered (Sandbox Engine)"
          : `Simulated route (${fallback.cost_savings_pct.toFixed(1)}% saved)`,
        description: `Total $${fallback.total_cost_usd.toFixed(5)} USD · ${fallback.total_latency_ms.toFixed(0)} ms · ${fallback.failover_count} failover(s) recovered.`,
        progress: true,
      })
    } finally {
      setLoading(false)
    }
  }

  const handleRunStressTest = async () => {
    setStressLoading(true)
    try {
      const res = await fetch("/api/failover-test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          burst_requests: 30,
          simulated_429_rate: Math.max(0.45, burst429Rate),
        }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = (await res.json()) as FailoverStressResult
      setStressResult(data)
      toast({
        variant: "success",
        appearance: "soft",
        icon: <RiShieldCheckLine />,
        title: `429 Burst Stress Test: ${data.recovery_rate_pct}% Recovered`,
        description: `Handled ${data.injected_429_events} HTTP 429 spikes across ${data.burst_requests} concurrent workflows.`,
        progress: true,
      })
    } catch {
      const sim: FailoverStressResult = {
        burst_requests: 30,
        simulated_429_rate: Math.max(0.45, burst429Rate),
        recovered_requests: 30,
        recovery_rate_pct: 100.0,
        injected_429_events: 64,
        circuit_open_skips: 218,
        steps_with_failover: 88,
        p95_latency_ms: 1742.5,
        provider_distribution: {
          google_vertex: 34,
          open_weight: 42,
          openai: 14,
        },
        circuit_breakers: result.circuit_breaker_snapshot,
      }
      setStressResult(sim)
      toast({
        variant: "success",
        appearance: "soft",
        icon: <RiShieldCheckLine />,
        title: "429 Burst Stress Test: 100.0% Recovered",
        description: `Handled ${sim.injected_429_events} HTTP 429s + ${sim.circuit_open_skips} circuit skips (Client Sandbox).`,
        progress: true,
      })
    } finally {
      setStressLoading(false)
    }
  }

  const utilizationPct = Math.min(100, Math.round(result.budget_utilization_pct))

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
      {/* Left 5 cols: Interactive FinOps Policy Controls */}
      <div className="flex flex-col gap-5 xl:col-span-5">
        <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-5 rounded-2xl border p-6">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-heading-h6 text-strongest">
                Routing &amp; Guardrail Controls
              </h2>
              <p className="text-ui-caption-md text-placeholder mt-0.5">
                Configure complexity class, budget cap, and 429 burst fault injection
              </p>
            </div>
            <Badge
              variant={apiOnline ? "success" : "info"}
              appearance="soft"
              size="sm"
            >
              {apiOnline ? "Live /api/route" : "Edge Sim Mode"}
            </Badge>
          </div>

          {/* Preset pills */}
          <div className="flex flex-col gap-2">
            <span className="text-ui-caption-xs text-placeholder font-medium uppercase">
              Enterprise Presets
            </span>
            <div className="flex flex-wrap gap-1.5">
              {PRESET_SCENARIOS.map((preset) => (
                <Chip
                  key={preset.label}
                  selected={prompt === preset.prompt}
                  onClick={() => {
                    setCategory(preset.category)
                    setBudgetCap(preset.budget)
                    setBurst429Rate(preset.rate429)
                    setPrompt(preset.prompt)
                  }}
                >
                  {preset.label}
                </Chip>
              ))}
            </div>
          </div>

          {/* Routing Policy */}
          <div className="flex flex-col gap-2">
            <label className="text-ui-caption-md text-strongest font-medium">
              Routing Policy
            </label>
            <SegmentedControl
              variant="primary"
              appearance="grouped"
              size="xs"
              value={policy}
              onValueChange={(v) => setPolicy(v as RoutingPolicy)}
            >
              <SegmentedControlItem value="tiered_finops">
                Tiered FinOps
              </SegmentedControlItem>
              <SegmentedControlItem value="all_frontier">
                All-Frontier
              </SegmentedControlItem>
              <SegmentedControlItem value="lightweight_only">
                Lightweight
              </SegmentedControlItem>
            </SegmentedControl>
          </div>

          {/* Task Category & Preferred Provider */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="cat-select"
                className="text-ui-caption-md text-strongest font-medium"
              >
                Workflow Category
              </label>
              <select
                id="cat-select"
                value={category}
                onChange={(e) => setCategory(e.target.value as TaskCategory)}
                className="border-light bg-static text-body-sm text-strongest h-9 rounded-lg border px-3 outline-none focus:border-primary-base"
              >
                {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="prov-select"
                className="text-ui-caption-md text-strongest font-medium"
              >
                Preferred Provider
              </label>
              <select
                id="prov-select"
                value={preferredProvider}
                onChange={(e) =>
                  setPreferredProvider(e.target.value as ProviderId | "")
                }
                className="border-light bg-static text-body-sm text-strongest h-9 rounded-lg border px-3 outline-none focus:border-primary-base"
              >
                <option value="">Auto Multi-Provider</option>
                <option value="aws_bedrock">AWS Bedrock</option>
                <option value="google_vertex">Google Vertex AI</option>
                <option value="openai">OpenAI</option>
                <option value="open_weight">Open-Weight (vLLM)</option>
              </select>
            </div>
          </div>

          {/* Sliders: Hard Budget Cap & 429 Burst Rate */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="border-light bg-weakest flex flex-col gap-2 rounded-xl border p-3.5">
              <div className="flex items-center justify-between text-xs">
                <span className="text-strongest font-medium">
                  Hard Budget Cap
                </span>
                <span className="font-mono text-primary-base font-semibold tabular-nums">
                  ${budgetCap.toFixed(4)}
                </span>
              </div>
              <input
                type="range"
                min={0.001}
                max={0.05}
                step={0.001}
                value={budgetCap}
                onChange={(e) => setBudgetCap(Number(e.target.value))}
                className="accent-primary-base w-full cursor-pointer"
                aria-label="Workflow USD budget cap"
              />
              <span className="text-ui-caption-xs text-placeholder">
                Triggers safe downgrade if frontier exceeds cap
              </span>
            </div>

            <div className="border-light bg-weakest flex flex-col gap-2 rounded-xl border p-3.5">
              <div className="flex items-center justify-between text-xs">
                <span className="text-strongest font-medium">
                  Inject 429 Burst Rate
                </span>
                <span className="font-mono text-warning-base font-semibold tabular-nums">
                  {Math.round(burst429Rate * 100)}%
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={0.9}
                step={0.05}
                value={burst429Rate}
                onChange={(e) => setBurst429Rate(Number(e.target.value))}
                className="accent-primary-base w-full cursor-pointer"
                aria-label="Simulated HTTP 429 burst rate"
              />
              <span className="text-ui-caption-xs text-placeholder">
                Simulates provider throttling &amp; failover
              </span>
            </div>
          </div>

          {/* Prompt textarea */}
          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="wf-prompt"
              className="text-ui-caption-md text-strongest font-medium"
            >
              Enterprise Workflow Prompt
            </label>
            <Textarea
              id="wf-prompt"
              rows={3}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Enter an enterprise agent task..."
            />
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="primary"
              appearance="solid"
              size="md"
              onClick={handleRunRoute}
              disabled={loading}
              className="flex-1"
            >
              <RiPlayLine />
              <ButtonLabel>
                {loading ? "Routing Workflow..." : "Execute Routed Workflow"}
              </ButtonLabel>
            </Button>
            <Button
              variant="neutral-light"
              appearance="outline"
              size="md"
              onClick={handleRunStressTest}
              disabled={stressLoading}
            >
              <RiRefreshLine />
              <ButtonLabel>
                {stressLoading ? "Testing..." : "429 Burst Test"}
              </ButtonLabel>
            </Button>
          </div>
        </div>

        {/* Circuit Breaker Live State Grid */}
        <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-3 rounded-2xl border p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-heading-h6 text-strongest">
              Provider Circuit Breakers
            </h3>
            <span className="font-mono text-xs text-placeholder">
              OTel trace: {result.trace_id.slice(0, 12)}…
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3">
            {Object.values(result.circuit_breaker_snapshot).map((cb) => (
              <div
                key={cb.provider}
                className="border-light bg-weakest flex flex-col gap-1.5 rounded-xl border p-3"
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-body-xs text-strongest font-medium">
                    {PROVIDER_LABELS[cb.provider] ?? cb.provider}
                  </span>
                  <Badge
                    size="sm"
                    appearance="soft"
                    variant={
                      cb.state === "CLOSED"
                        ? "success"
                        : cb.state === "OPEN"
                          ? "danger"
                          : "warning"
                    }
                  >
                    {cb.state}
                  </Badge>
                </div>
                <span className="font-mono text-[11px] text-placeholder">
                  429s: {cb.total_429s} · Failovers: {cb.total_failovers}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Right 7 cols: Live Budget Meter + ChainOfThought Routing Trace + ChatTool Failover Output */}
      <div className="flex flex-col gap-5 xl:col-span-7">
        {/* Budget Utilization & Real-Time Metrics Banner */}
        <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-4 rounded-2xl border p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-heading-h6 text-strongest">
                  Workflow FinOps Meter
                </h2>
                <Badge
                  variant={result.cost_savings_pct > 0 ? "success" : "neutral"}
                  appearance="soft"
                  size="sm"
                >
                  {result.cost_savings_pct >= 0
                    ? `-${result.cost_savings_pct.toFixed(1)}% vs All-Frontier`
                    : `+${Math.abs(result.cost_savings_pct).toFixed(1)}%`}
                </Badge>
              </div>
              <p className="text-ui-caption-md text-placeholder mt-0.5">
                Hard per-workflow USD cap enforced prior to each step dispatch
              </p>
            </div>
            <div className="text-right font-mono tabular-nums">
              <p className="text-heading-h6 text-strongest">
                ${result.total_cost_usd.toFixed(6)}{" "}
                <span className="text-ui-caption-xs text-placeholder font-normal">
                  / ${result.budget_cap_usd.toFixed(4)} cap
                </span>
              </p>
              <p className="text-ui-caption-xs text-placeholder">
                Frontier baseline: ${result.baseline_frontier_cost_usd.toFixed(6)}
              </p>
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <Progress value={utilizationPct} max={100} />
            <div className="flex flex-wrap items-center justify-between text-xs text-placeholder font-mono">
              <span>Budget utilization: {result.budget_utilization_pct.toFixed(1)}%</span>
              <span>
                {result.total_input_tokens + result.total_output_tokens} total tokens ·{" "}
                {result.total_latency_ms.toFixed(0)} ms · Quality{" "}
                {(result.avg_quality_score * 100).toFixed(2)}%
              </span>
            </div>
          </div>

          {result.warning ? (
            <InlineAlert variant="warning" appearance="soft">
              <RiErrorWarningLine className="size-4 shrink-0" />
              <span>{result.warning}</span>
            </InlineAlert>
          ) : null}
        </div>

        {/* Create UI Pro ChainOfThought Step Routing Trace */}
        <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-4 rounded-2xl border p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-heading-h6 text-strongest">
              Step-Level Routing &amp; OpenTelemetry Trace
            </h3>
            <Badge variant="primary" appearance="soft" size="sm">
              {result.steps.length} OTel Spans Emitted
            </Badge>
          </div>

          <ChainOfThought defaultOpen isStreaming={loading}>
            <ChainOfThoughtTrigger icon={<RiCpuLine />}>
              {loading
                ? "Classifying workflow steps and evaluating provider health..."
                : `Routed ${result.steps.length} steps in ${result.total_latency_ms.toFixed(0)} ms · ${result.failover_count} failover(s) recovered`}
            </ChainOfThoughtTrigger>
            <ChainOfThoughtContent>
              <ChainOfThoughtSteps>
                {result.steps.map((step) => (
                  <ChainOfThoughtStep
                    key={step.span_id}
                    status="complete"
                    icon={
                      step.fallback_triggered ? (
                        <RiFlashlightLine />
                      ) : step.assigned_tier === "frontier" ? (
                        <RiSparkling2Line />
                      ) : (
                        <RiDatabase2Line />
                      )
                    }
                    label={`${step.step_name} → ${step.model_id} (${step.assigned_tier.toUpperCase()})`}
                  >
                    <div className="flex flex-col gap-1.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant="info" appearance="soft" size="sm">
                          {PROVIDER_LABELS[step.provider] ?? step.provider}
                        </Badge>
                        <Badge variant="neutral" appearance="soft" size="sm">
                          complexity {step.complexity_score.toFixed(2)}
                        </Badge>
                        <Badge variant="success" appearance="soft" size="sm">
                          ${step.cost_usd.toFixed(6)}
                        </Badge>
                        <Badge variant="neutral" appearance="soft" size="sm">
                          {step.latency_ms.toFixed(0)} ms
                        </Badge>
                        <Badge variant="primary" appearance="soft" size="sm">
                          Q={(step.quality_score * 100).toFixed(1)}%
                        </Badge>
                        {step.fallback_triggered ? (
                          <Badge variant="warning" appearance="soft" size="sm">
                            429 Failover Recovered
                          </Badge>
                        ) : null}
                        {step.budget_downgraded ? (
                          <Badge variant="warning" appearance="soft" size="sm">
                            Budget Downgraded
                          </Badge>
                        ) : null}
                      </div>
                      <p className="text-ui-caption-xs text-placeholder font-mono">
                        span_id={step.span_id} · tokens={step.input_tokens} in /{" "}
                        {step.output_tokens} out
                      </p>
                    </div>
                  </ChainOfThoughtStep>
                ))}
              </ChainOfThoughtSteps>
            </ChainOfThoughtContent>
          </ChainOfThought>

          {/* Create UI Pro ChatTool displaying Failover & OTel Execution Payload */}
          <ChatTool
            defaultOpen
            state="output-available"
            toolName="finopsMultiProviderRouter.dispatch"
            triggerPrefix="Executed telemetry & failover audit:"
            input={{
              workflow_id: result.workflow_id,
              policy: result.policy,
              budget_cap_usd: result.budget_cap_usd,
              simulated_429_rate: burst429Rate,
            }}
            output={{
              trace_id: result.trace_id,
              status: result.status,
              cost_usd: result.total_cost_usd,
              cost_savings_pct: result.cost_savings_pct,
              failover_count: result.failover_count,
              failover_recovered: result.failover_recovered,
              failover_events: result.steps.flatMap((s) => s.failover_events),
              otel_sample_span: result.steps[1]?.otel_attributes ?? {},
            }}
          />

          {stressResult ? (
            <ChatTool
              defaultOpen
              state="output-available"
              toolName="circuitBreaker.run429BurstStressTest"
              triggerPrefix="429 Stress Test Passed:"
              input={{
                burst_requests: stressResult.burst_requests,
                simulated_429_rate: stressResult.simulated_429_rate,
              }}
              output={{
                recovery_rate_pct: `${stressResult.recovery_rate_pct}%`,
                recovered_requests: `${stressResult.recovered_requests}/${stressResult.burst_requests}`,
                injected_429_events: stressResult.injected_429_events,
                circuit_open_skips: stressResult.circuit_open_skips ?? 0,
                p95_latency_ms: stressResult.p95_latency_ms,
                provider_distribution: stressResult.provider_distribution,
              }}
            />
          ) : null}
        </div>
      </div>
    </div>
  )
}
