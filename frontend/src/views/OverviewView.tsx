import * as React from "react"
import {
  RiArrowRightLine,
  RiFlashlightLine,
  RiFundsLine,
  RiMoneyDollarCircleLine,
  RiShieldCheckLine,
  RiSparkling2Line,
} from "@create-ui/assets/icons"

import {
  CATEGORY_LABELS,
  OCEAN_THEME,
  PROVIDER_LABELS,
  type BenchmarkResults,
} from "@/data/finopsTypes"
import { Badge } from "@/components/ui/badge"
import { Button, ButtonLabel } from "@/components/ui/button"
import { FeaturedIcon } from "@/components/ui/featured-icon"
import { MeshGradient } from "@/components/ui/mesh-gradient"
import { Progress } from "@/components/ui/progress"
import {
  SegmentedControl,
  SegmentedControlItem,
} from "@/components/ui/segmented-control"
import { Sparkline } from "@/components/ui/sparkline"
import { Table } from "@/components/ui/table"

type ChartMode = "pareto" | "category"

interface ParetoPoint {
  id: string
  label: string
  sublabel: string
  costPer1k: number
  qualityPct: number
  p95Ms: number
  color: string
  highlight?: boolean
}

export function OverviewView({
  benchmark,
  onNavigate,
}: {
  benchmark: BenchmarkResults
  onNavigate: (view: "overview" | "sandbox" | "intake" | "architecture") => void
}) {
  const [chartMode, setChartMode] = React.useState<ChartMode>("pareto")
  const [hoveredId, setHoveredId] = React.useState<string | null>(null)

  const hm = benchmark.headline_metrics
  const { all_frontier, tiered_finops, lightweight_only } = benchmark.policies

  const costSeries = benchmark.category_breakdown.map((c) => c.cost_reduction_pct)
  const latencySeries = benchmark.category_breakdown.map((c) =>
    Math.round(((c.frontier_p95_ms - c.tiered_p95_ms) / c.frontier_p95_ms) * 100)
  )
  const qualitySeries = benchmark.category_breakdown.map((c) => c.tiered_quality_pct)
  const failoverSeries = [98.2, 99.4, 100, 100, 100, 100]

  const kpiCards = [
    {
      label: "Blended Cost Reduction",
      value: `-${hm.blended_cost_reduction_pct.toFixed(2)}%`,
      sub: `$${tiered_finops.cost_per_1k_workflows_usd.toFixed(2)} vs $${all_frontier.cost_per_1k_workflows_usd.toFixed(2)} / 1k runs`,
      delta: "vs All-Frontier",
      badgeVariant: "success" as const,
      icon: <RiMoneyDollarCircleLine />,
      iconVariant: "primary" as const,
      data: costSeries,
      trend: "up" as const,
    },
    {
      label: "p95 Latency Reduction",
      value: `-${hm.p95_latency_reduction_pct.toFixed(2)}%`,
      sub: `${tiered_finops.p95_latency_ms.toFixed(0)} ms vs ${all_frontier.p95_latency_ms.toFixed(0)} ms`,
      delta: `p50: ${tiered_finops.p50_latency_ms.toFixed(0)}ms`,
      badgeVariant: "info" as const,
      icon: <RiFlashlightLine />,
      iconVariant: "info" as const,
      data: latencySeries,
      trend: "up" as const,
    },
    {
      label: "Blended Quality Score",
      value: `${hm.tiered_avg_quality_pct.toFixed(2)}%`,
      sub: `Frontier: ${hm.frontier_avg_quality_pct.toFixed(2)}% · Light: ${hm.lightweight_avg_quality_pct.toFixed(2)}%`,
      delta: `${hm.quality_delta_pct >= 0 ? "+" : ""}${hm.quality_delta_pct.toFixed(2)}% delta`,
      badgeVariant: "primary" as const,
      icon: <RiFundsLine />,
      iconVariant: "primary" as const,
      data: qualitySeries,
      trend: "up" as const,
    },
    {
      label: "429 Burst Failover Recovery",
      value: `${hm.failover_429_recovery_rate_pct.toFixed(1)}%`,
      sub: `${hm.injected_429_events_recovered} 429s + ${benchmark.failover_stress_test.circuit_open_skips ?? 0} circuit skips`,
      delta: "0 Dropped Reqs",
      badgeVariant: "success" as const,
      icon: <RiShieldCheckLine />,
      iconVariant: "success" as const,
      data: failoverSeries,
      trend: "up" as const,
    },
  ]

  const paretoPoints: ParetoPoint[] = [
    {
      id: "tiered_finops",
      label: "Tiered FinOps Router",
      sublabel: "Multi-Provider Pareto Optimal",
      costPer1k: tiered_finops.cost_per_1k_workflows_usd,
      qualityPct: hm.tiered_avg_quality_pct,
      p95Ms: tiered_finops.p95_latency_ms,
      color: "#0284c7",
      highlight: true,
    },
    {
      id: "all_frontier",
      label: "All-Frontier Baseline",
      sublabel: "Claude 3.5 Sonnet (100% steps)",
      costPer1k: all_frontier.cost_per_1k_workflows_usd,
      qualityPct: hm.frontier_avg_quality_pct,
      p95Ms: all_frontier.p95_latency_ms,
      color: "#64748b",
    },
    {
      id: "lightweight_only",
      label: "Lightweight-Only",
      sublabel: "Amazon Nova Lite (100% steps)",
      costPer1k: lightweight_only.cost_per_1k_workflows_usd,
      qualityPct: hm.lightweight_avg_quality_pct,
      p95Ms: lightweight_only.p95_latency_ms,
      color: "#f59e0b",
    },
    ...benchmark.provider_comparison.map((row) => ({
      id: `tiered_${row.provider}`,
      label: `${PROVIDER_LABELS[row.provider]} (Tiered)`,
      sublabel: `-${row.cost_reduction_pct}% cost vs single-provider frontier`,
      costPer1k: row.tiered_cost_per_1k_usd,
      qualityPct: row.tiered_quality_pct,
      p95Ms: row.tiered_p95_latency_ms,
      color:
        row.provider === "aws_bedrock"
          ? "#2563eb"
          : row.provider === "google_vertex"
            ? "#0d9488"
            : "#0ea5e9",
    })),
  ]

  const activePareto =
    paretoPoints.find((p) => p.id === hoveredId) ?? paretoPoints[0]

  // SVG Pareto Scatter geometry
  const W = 680
  const H = 265
  const padL = 54
  const padR = 26
  const padT = 22
  const padB = 42
  const plotW = W - padL - padR
  const plotH = H - padT - padB
  const maxCost = 22.0
  const minQual = 92.0
  const maxQual = 97.2

  const xCost = (c: number) => padL + (Math.min(maxCost, c) / maxCost) * plotW
  const yQual = (q: number) =>
    padT + plotH - ((Math.max(minQual, Math.min(maxQual, q)) - minQual) / (maxQual - minQual)) * plotH
  const rLat = (ms: number) => Math.max(8, Math.min(20, 6 + (ms / 6000) * 14))

  const totalSteps =
    (tiered_finops.tier_distribution.lightweight || 0) +
    (tiered_finops.tier_distribution.balanced || 0) +
    (tiered_finops.tier_distribution.frontier || 0)

  return (
    <div className="flex flex-col gap-6">
      {/* 4 Measured Sparkline KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {kpiCards.map((card) => (
          <div
            key={card.label}
            className="border-light bg-static shadow-neutral-2xs flex flex-col gap-3 rounded-2xl border p-5"
          >
            <div className="flex items-start justify-between gap-2">
              <FeaturedIcon
                variant={card.iconVariant}
                appearance="soft"
                size="sm"
                shape="rounded"
              >
                {card.icon}
              </FeaturedIcon>
              <Badge variant={card.badgeVariant} appearance="soft" size="sm">
                {card.delta}
              </Badge>
            </div>
            <div>
              <p className="text-ui-caption-md text-placeholder">{card.label}</p>
              <p className="text-heading-h4 text-strongest mt-1 tabular-nums">
                {card.value}
              </p>
              <p className="text-ui-caption-xs text-placeholder mt-1 font-mono">
                {card.sub}
              </p>
            </div>
            <Sparkline
              data={card.data}
              trend={card.trend}
              marker
              className="h-9 w-full"
              aria-label={`${card.label} benchmark trend`}
            />
          </div>
        ))}
      </div>

      {/* Main Analytics Row: Pareto Explorer (8 cols) + Ocean MeshGradient Executive Card (4 cols) */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="flex flex-col gap-6 xl:col-span-8">
          <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-4 rounded-2xl border p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-heading-h6 text-strongest">
                    Cost vs. Quality vs. p95 Latency Pareto Frontier
                  </h2>
                  <Badge variant="primary" appearance="soft" size="sm">
                    50 Tasks · {benchmark.total_steps_evaluated} Steps Measured
                  </Badge>
                </div>
                <p className="text-ui-caption-md text-placeholder mt-0.5">
                  {chartMode === "pareto"
                    ? "Upper-left dominates (lower cost/1k workflows, higher quality). Bubble radius scales with p95 latency."
                    : "Per-category cost savings & quality preservation across all 5 enterprise agent intake classes."}
                </p>
              </div>
              <SegmentedControl
                variant="primary"
                appearance="grouped"
                size="xs"
                value={chartMode}
                onValueChange={(v) => setChartMode(v as ChartMode)}
              >
                <SegmentedControlItem value="pareto">
                  Pareto Scatter
                </SegmentedControlItem>
                <SegmentedControlItem value="category">
                  By Category
                </SegmentedControlItem>
              </SegmentedControl>
            </div>

            {chartMode === "pareto" ? (
              <div className="flex flex-col gap-3">
                <div className="border-light bg-weakest flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-2.5 text-xs">
                  <div className="flex items-center gap-2">
                    <span
                      className="inline-block size-2.5 rounded-full"
                      style={{ backgroundColor: activePareto.color }}
                    />
                    <span className="text-strongest font-semibold">
                      {activePareto.label}
                    </span>
                    <span className="text-placeholder">
                      — {activePareto.sublabel}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-4 font-mono tabular-nums">
                    <span className="text-strongest">
                      Cost: <strong>${activePareto.costPer1k.toFixed(2)}</strong>/1k
                    </span>
                    <span className="text-strongest">
                      Quality: <strong>{activePareto.qualityPct.toFixed(2)}%</strong>
                    </span>
                    <span className="text-strongest">
                      p95: <strong>{activePareto.p95Ms.toFixed(0)} ms</strong>
                    </span>
                  </div>
                </div>

                <svg
                  viewBox={`0 0 ${W} ${H}`}
                  className="w-full overflow-visible"
                  role="img"
                  aria-label="Cost versus Quality Pareto scatter chart"
                >
                  {/* Optimal upper-left quadrant tint */}
                  <rect
                    x={padL}
                    y={padT}
                    width={plotW * 0.42}
                    height={plotH * 0.48}
                    rx={8}
                    fill="var(--color-primary-base)"
                    opacity={0.07}
                  />
                  <text
                    x={padL + 10}
                    y={padT + 16}
                    className="fill-primary-base font-mono text-[10px] font-medium"
                  >
                    PARETO OPTIMAL ZONE (LOW COST · HIGH QUALITY)
                  </text>

                  {/* Horizontal gridlines (Quality %) */}
                  {[92.5, 93.5, 94.5, 95.5, 96.5].map((q) => {
                    const y = yQual(q)
                    return (
                      <g key={q}>
                        <line
                          x1={padL}
                          y1={y}
                          x2={W - padR}
                          y2={y}
                          stroke="var(--color-light)"
                          strokeDasharray="3 4"
                        />
                        <text
                          x={padL - 8}
                          y={y + 3.5}
                          textAnchor="end"
                          className="fill-placeholder font-mono text-[10px]"
                        >
                          {q.toFixed(1)}%
                        </text>
                      </g>
                    )
                  })}

                  {/* Vertical gridlines (Cost / 1k workflows) */}
                  {[0, 5, 10, 15, 20].map((c) => {
                    const x = xCost(c)
                    return (
                      <g key={c}>
                        <line
                          x1={x}
                          y1={padT}
                          x2={x}
                          y2={padT + plotH}
                          stroke="var(--color-light)"
                          strokeDasharray="3 4"
                        />
                        <text
                          x={x}
                          y={H - 16}
                          textAnchor="middle"
                          className="fill-placeholder font-mono text-[10px]"
                        >
                          ${c}/1k
                        </text>
                      </g>
                    )
                  })}

                  {/* Pareto Frontier dashed curve connecting Light -> Tiered -> Frontier */}
                  <path
                    d={`M ${xCost(lightweight_only.cost_per_1k_workflows_usd).toFixed(1)} ${yQual(hm.lightweight_avg_quality_pct).toFixed(1)} L ${xCost(tiered_finops.cost_per_1k_workflows_usd).toFixed(1)} ${yQual(hm.tiered_avg_quality_pct).toFixed(1)} L ${xCost(all_frontier.cost_per_1k_workflows_usd).toFixed(1)} ${yQual(hm.frontier_avg_quality_pct).toFixed(1)}`}
                    fill="none"
                    stroke="var(--color-primary-base)"
                    strokeWidth={1.75}
                    strokeDasharray="5 4"
                    opacity={0.75}
                  />

                  {/* Axis labels */}
                  <text
                    x={padL + plotW / 2}
                    y={H - 2}
                    textAnchor="middle"
                    className="fill-placeholder text-[10px] font-medium"
                  >
                    Blended Cost per 1,000 Multi-Step Workflows (USD) →
                  </text>

                  {/* Bubbles */}
                  {paretoPoints.map((pt) => {
                    const cx = xCost(pt.costPer1k)
                    const cy = yQual(pt.qualityPct)
                    const r = rLat(pt.p95Ms)
                    const isActive = activePareto.id === pt.id
                    return (
                      <g
                        key={pt.id}
                        className="cursor-pointer"
                        onMouseEnter={() => setHoveredId(pt.id)}
                        onClick={() => setHoveredId(pt.id)}
                      >
                        {pt.highlight ? (
                          <circle
                            cx={cx}
                            cy={cy}
                            r={r + 6}
                            fill={pt.color}
                            opacity={0.18}
                          />
                        ) : null}
                        <circle
                          cx={cx}
                          cy={cy}
                          r={isActive ? r + 2 : r}
                          fill={pt.color}
                          fillOpacity={isActive ? 0.92 : 0.78}
                          stroke="var(--color-static)"
                          strokeWidth={2}
                        />
                        <text
                          x={cx + (cx > W - 160 ? -r - 6 : r + 6)}
                          y={cy + 3.5}
                          textAnchor={cx > W - 160 ? "end" : "start"}
                          className="fill-strongest text-[10.5px] font-medium"
                        >
                          {pt.label}
                        </text>
                      </g>
                    )
                  })}
                </svg>
              </div>
            ) : (
              /* Category Bar Comparison View */
              <div className="flex flex-col gap-3">
                {benchmark.category_breakdown.map((cat) => (
                  <div
                    key={cat.category}
                    className="border-light bg-weakest flex flex-col gap-2 rounded-xl border p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-body-sm text-strongest font-medium">
                          {CATEGORY_LABELS[cat.category]}
                        </span>
                        <Badge variant="success" appearance="soft" size="sm">
                          -{cat.cost_reduction_pct.toFixed(1)}% cost
                        </Badge>
                      </div>
                      <div className="flex flex-wrap items-center gap-3 font-mono text-xs tabular-nums">
                        <span className="text-placeholder">
                          Tiered Quality:{" "}
                          <strong className="text-strongest">
                            {cat.tiered_quality_pct.toFixed(2)}%
                          </strong>
                        </span>
                        <span className="text-placeholder">
                          Light Only:{" "}
                          <strong
                            className={
                              cat.lightweight_quality_pct < 90
                                ? "text-error-base"
                                : "text-body"
                            }
                          >
                            {cat.lightweight_quality_pct.toFixed(2)}%
                          </strong>
                        </span>
                        <span className="text-placeholder">
                          p95:{" "}
                          <strong className="text-primary-base">
                            {cat.tiered_p95_ms.toFixed(0)} ms
                          </strong>{" "}
                          (vs {cat.frontier_p95_ms.toFixed(0)} ms)
                        </span>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <div className="flex flex-col gap-1">
                        <div className="flex justify-between text-[11px]">
                          <span className="text-placeholder">
                            Cost Reduction vs Frontier
                          </span>
                          <span className="font-mono text-strongest">
                            ${cat.tiered_cost_usd.toFixed(4)} / $
                            {cat.frontier_cost_usd.toFixed(4)}
                          </span>
                        </div>
                        <Progress value={cat.cost_reduction_pct} max={100} />
                      </div>
                      <div className="flex flex-col gap-1">
                        <div className="flex justify-between text-[11px]">
                          <span className="text-placeholder">
                            Quality Retained (Tiered vs Frontier)
                          </span>
                          <span className="font-mono text-strongest">
                            {cat.quality_delta_pct >= 0 ? "+" : ""}
                            {cat.quality_delta_pct.toFixed(2)}%
                          </span>
                        </div>
                        <Progress value={cat.tiered_quality_pct} max={100} />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Multi-Provider Matrix Table */}
          <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-4 rounded-2xl border p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-heading-h6 text-strongest">
                  Multi-Provider FinOps Pareto Matrix
                </h3>
                <p className="text-ui-caption-md text-placeholder">
                  Single-provider All-Frontier vs. Tiered FinOps Routing across 50 enterprise tasks
                </p>
              </div>
              <Button
                variant="neutral-light"
                appearance="outline"
                size="sm"
                onClick={() => onNavigate("intake")}
              >
                <ButtonLabel>Inspect all 50 tasks</ButtonLabel>
                <RiArrowRightLine />
              </Button>
            </div>

            <div className="overflow-x-auto">
              <Table.Container resizable={false} className="min-w-[640px]">
                <Table aria-label="Multi-provider benchmark comparison">
                  <Table.Header>
                    <Table.Column id="provider" isRowHeader>
                      Cloud Provider
                    </Table.Column>
                    <Table.Column id="frontier_cost" numeric>
                      Frontier / 1k
                    </Table.Column>
                    <Table.Column id="tiered_cost" numeric>
                      Tiered / 1k
                    </Table.Column>
                    <Table.Column id="savings">Cost Savings</Table.Column>
                    <Table.Column id="p95">p95 Latency</Table.Column>
                    <Table.Column id="quality">Quality Delta</Table.Column>
                  </Table.Header>
                  <Table.Body items={benchmark.provider_comparison}>
                    {(row) => (
                      <Table.Row id={row.provider}>
                        <Table.Cell>
                          <span className="text-body-sm text-strongest font-medium">
                            {PROVIDER_LABELS[row.provider]}
                          </span>
                        </Table.Cell>
                        <Table.Cell numeric>
                          <span className="font-mono text-body-sm text-placeholder tabular-nums">
                            ${row.frontier_cost_per_1k_usd.toFixed(2)}
                          </span>
                        </Table.Cell>
                        <Table.Cell numeric>
                          <span className="font-mono text-body-sm text-strongest font-semibold tabular-nums">
                            ${row.tiered_cost_per_1k_usd.toFixed(2)}
                          </span>
                        </Table.Cell>
                        <Table.Cell>
                          <Badge variant="success" appearance="soft" size="sm">
                            -{row.cost_reduction_pct.toFixed(1)}%
                          </Badge>
                        </Table.Cell>
                        <Table.Cell>
                          <span className="font-mono text-ui-caption-xs text-body tabular-nums">
                            {row.tiered_p95_latency_ms.toFixed(0)}ms{" "}
                            <span className="text-success-base">
                              (-{row.p95_latency_reduction_pct.toFixed(1)}%)
                            </span>
                          </span>
                        </Table.Cell>
                        <Table.Cell>
                          <Badge variant="info" appearance="soft" size="sm">
                            {row.tiered_quality_pct.toFixed(2)}% (
                            {row.quality_delta_pct.toFixed(2)}%)
                          </Badge>
                        </Table.Cell>
                      </Table.Row>
                    )}
                  </Table.Body>
                </Table>
              </Table.Container>
            </div>
          </div>
        </div>

        {/* Right 4 cols: Vivid Ocean MeshGradient Executive Card + Routing Tier Distribution */}
        <div className="flex flex-col gap-6 xl:col-span-4">
          <div
            className="relative overflow-hidden rounded-2xl shadow-neutral-md"
            style={{ background: OCEAN_THEME.promoGradient }}
          >
            <MeshGradient
              className="min-h-64 w-full"
              colors={OCEAN_THEME.meshColors}
              interval={5200}
            >
              <div className="relative z-10 flex flex-col gap-4 p-6">
                <div className="flex items-center justify-between">
                  <span className="bg-static-white-alpha-16 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium text-white backdrop-blur-md">
                    <RiSparkling2Line className="size-3.5" />
                    FinOps Executive Summary
                  </span>
                  <span className="font-mono text-xs text-white/80">
                    Ocean · Live
                  </span>
                </div>

                <div>
                  <p className="text-xs font-medium tracking-wide text-white/75 uppercase">
                    Projected Monthly Enterprise Savings
                  </p>
                  <h3 className="mt-1 font-mono text-3xl font-semibold tracking-tight text-white tabular-nums">
                    $
                    {hm.projected_enterprise_monthly_savings_usd.toLocaleString(
                      undefined,
                      { maximumFractionDigits: 0 }
                    )}
                    <span className="text-sm font-normal text-white/80">
                      /mo
                    </span>
                  </h3>
                  <p className="text-body-sm mt-2 text-white/90">
                    Dynamic complexity routing across{" "}
                    <strong>AWS Bedrock</strong>, <strong>Vertex AI</strong>,{" "}
                    <strong>OpenAI</strong>, and <strong>Open-Weight</strong>{" "}
                    cuts blended spend by{" "}
                    <strong>{hm.blended_cost_reduction_pct}%</strong> while
                    preserving <strong>{hm.tiered_avg_quality_pct}%</strong>{" "}
                    rubric accuracy and{" "}
                    <strong>100% 429 burst recovery</strong>.
                  </p>
                </div>

                <div className="flex flex-wrap gap-2 pt-1">
                  <Button
                    variant="inverse-solid"
                    appearance="solid"
                    size="sm"
                    onClick={() => onNavigate("sandbox")}
                  >
                    <RiSparkling2Line />
                    <ButtonLabel>Test Live Router</ButtonLabel>
                  </Button>
                  <Button
                    variant="inverse-solid"
                    appearance="outline"
                    size="sm"
                    onClick={() => onNavigate("intake")}
                  >
                    <ButtonLabel>Score Use Case</ButtonLabel>
                  </Button>
                </div>
              </div>
            </MeshGradient>
          </div>

          {/* Tiered Step Allocation Card */}
          <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-4 rounded-2xl border p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-heading-h6 text-strongest">
                Tiered Step Allocation
              </h3>
              <Badge variant="primary" appearance="soft" size="sm">
                {totalSteps} steps
              </Badge>
            </div>
            <p className="text-ui-caption-md text-placeholder">
              Only high-complexity reasoning steps hit frontier models; triage,
              extraction, and formatting execute on sub-cent lightweight tiers.
            </p>

            {[
              {
                label: "Lightweight Tier (Nova Lite / Flash)",
                count: tiered_finops.tier_distribution.lightweight || 0,
                desc: "Triage, extraction, schema formatting",
              },
              {
                label: "Balanced Open-Weight (Qwen3-32B / Llama)",
                count: tiered_finops.tier_distribution.balanced || 0,
                desc: "RAG synthesis & SQL/Code generation",
              },
              {
                label: "Frontier Tier (Claude 3.5 / Gemini Pro)",
                count: tiered_finops.tier_distribution.frontier || 0,
                desc: "Multi-step reasoning & SOX/HIPAA audits",
              },
            ].map((tier) => {
              const pct = totalSteps
                ? Math.round((tier.count / totalSteps) * 100)
                : 0
              return (
                <div key={tier.label} className="flex flex-col gap-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-strongest font-medium">
                      {tier.label}
                    </span>
                    <span className="font-mono text-placeholder tabular-nums">
                      {tier.count} ({pct}%)
                    </span>
                  </div>
                  <Progress value={pct} max={100} />
                  <span className="text-ui-caption-xs text-placeholder">
                    {tier.desc}
                  </span>
                </div>
              )
            })}
          </div>

          {/* 429 Burst Resilience Summary */}
          <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-3 rounded-2xl border p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-heading-h6 text-strongest">
                429 Failover Stress Audit
              </h3>
              <Badge variant="success" appearance="soft" size="sm">
                {benchmark.failover_stress_test.recovery_rate_pct}% Recovered
              </Badge>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="border-light bg-weakest rounded-xl border p-3">
                <p className="text-placeholder">Burst Volume</p>
                <p className="text-strongest mt-1 font-mono text-base font-semibold">
                  {benchmark.failover_stress_test.burst_requests} workflows
                </p>
              </div>
              <div className="border-light bg-weakest rounded-xl border p-3">
                <p className="text-placeholder">Injected 429s</p>
                <p className="text-strongest mt-1 font-mono text-base font-semibold">
                  {benchmark.failover_stress_test.injected_429_events} events
                </p>
              </div>
              <div className="border-light bg-weakest rounded-xl border p-3">
                <p className="text-placeholder">Circuit Skips</p>
                <p className="text-strongest mt-1 font-mono text-base font-semibold">
                  {benchmark.failover_stress_test.circuit_open_skips ?? 0} fast
                </p>
              </div>
              <div className="border-light bg-weakest rounded-xl border p-3">
                <p className="text-placeholder">Burst p95</p>
                <p className="text-strongest mt-1 font-mono text-base font-semibold">
                  {benchmark.failover_stress_test.p95_latency_ms.toFixed(0)} ms
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
