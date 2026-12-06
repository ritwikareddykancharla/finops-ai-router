import * as React from "react"
import {
  RiCheckFill,
  RiDownloadLine,
  RiSearch2Line,
  RiShieldCheckLine,
  RiSparkling2Line,
} from "@create-ui/assets/icons"

import {
  CATEGORY_LABELS,
  PROVIDER_LABELS,
  simulateIntakeClient,
  type BenchmarkTask,
  type IntakeAssessment,
  type TaskCategory,
} from "@/data/finopsTypes"
import { Badge } from "@/components/ui/badge"
import { Button, ButtonLabel } from "@/components/ui/button"
import { Chip } from "@/components/ui/chip"
import { Input } from "@/components/ui/input"
import {
  InputGroup,
  InputGroupControl,
  InputGroupSlot,
} from "@/components/ui/input-group"
import { Progress } from "@/components/ui/progress"
import { Switch } from "@/components/ui/switch"
import { Table } from "@/components/ui/table"
import { toast } from "@/components/ui/toast"

const CATEGORY_FILTERS: ("all" | TaskCategory)[] = [
  "all",
  "extraction",
  "classification",
  "rag_synthesis",
  "code_sql",
  "multi_step_reasoning",
]

export function IntakeWorkbenchView({
  tasks,
}: {
  tasks: BenchmarkTask[]
}) {
  const [query, setQuery] = React.useState("")
  const [catFilter, setCatFilter] = React.useState<"all" | TaskCategory>("all")

  // Intake Feasibility Scorer state
  const [useCaseName, setUseCaseName] = React.useState(
    "Global Tax Provisioning Workpaper Copilot"
  )
  const [businessUnit, setBusinessUnit] = React.useState("Tax Transformation")
  const [intakeCat, setIntakeCat] =
    React.useState<TaskCategory>("rag_synthesis")
  const [monthlyReqs, setMonthlyReqs] = React.useState(150000)
  const [latencySla, setLatencySla] = React.useState(1800)
  const [containsPii, setContainsPii] = React.useState(true)
  const [hasEval, setHasEval] = React.useState(true)
  const [scoring, setScoring] = React.useState(false)
  const [assessment, setAssessment] = React.useState<IntakeAssessment>(() =>
    simulateIntakeClient({
      use_case_name: "Global Tax Provisioning Workpaper Copilot",
      business_unit: "Tax Transformation",
      category: "rag_synthesis",
      monthly_requests: 150000,
      latency_sla_ms: 1800,
      contains_pii: true,
      existing_eval_dataset: true,
    })
  )

  const filtered = React.useMemo(() => {
    const q = query.trim().toLowerCase()
    return tasks.filter((t) => {
      const matchCat = catFilter === "all" || t.category === catFilter
      const matchQuery =
        !q ||
        t.title.toLowerCase().includes(q) ||
        t.task_id.toLowerCase().includes(q) ||
        t.business_unit.toLowerCase().includes(q) ||
        t.core_model.toLowerCase().includes(q)
      return matchCat && matchQuery
    })
  }, [tasks, query, catFilter])

  const filteredSavings = React.useMemo(
    () =>
      filtered.reduce((acc, t) => acc + t.projected_monthly_savings_usd, 0),
    [filtered]
  )

  const handleScoreIntake = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!useCaseName.trim()) return
    setScoring(true)
    try {
      const res = await fetch("/api/intake", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          use_case_name: useCaseName.trim(),
          business_unit: businessUnit.trim() || "AI Transformation",
          category: intakeCat,
          monthly_requests: monthlyReqs,
          latency_sla_ms: latencySla,
          contains_pii: containsPii,
          requires_audit_trail: true,
          existing_eval_dataset: hasEval,
        }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = (await res.json()) as IntakeAssessment
      setAssessment(data)
      toast({
        variant: "success",
        appearance: "soft",
        icon: <RiCheckFill />,
        title: `Intake scored: ${data.feasibility_score}/100 (${data.readiness_tier})`,
        description: `Est. $${data.estimated_monthly_savings_usd.toLocaleString()}/mo savings via ${data.recommended_primary_model}.`,
        progress: true,
      })
    } catch {
      const fallback = simulateIntakeClient({
        use_case_name: useCaseName.trim(),
        business_unit: businessUnit.trim() || "AI Transformation",
        category: intakeCat,
        monthly_requests: monthlyReqs,
        latency_sla_ms: latencySla,
        contains_pii: containsPii,
        existing_eval_dataset: hasEval,
      })
      setAssessment(fallback)
      toast({
        variant: "info",
        appearance: "soft",
        icon: <RiSparkling2Line />,
        title: `Intake scored: ${fallback.feasibility_score}/100 (${fallback.readiness_tier})`,
        description: `Est. $${fallback.estimated_monthly_savings_usd.toLocaleString()}/mo savings (${fallback.estimated_savings_pct}%).`,
        progress: true,
      })
    } finally {
      setScoring(false)
    }
  }

  const handleExportCsv = () => {
    const headers = [
      "task_id",
      "title",
      "business_unit",
      "category",
      "core_tier",
      "core_model",
      "cost_usd",
      "frontier_cost_usd",
      "cost_savings_pct",
      "quality_score",
      "projected_monthly_savings_usd",
    ]
    const rows = filtered.map((t) =>
      [
        t.task_id,
        `"${t.title.replace(/"/g, '""')}"`,
        `"${t.business_unit}"`,
        t.category,
        t.core_tier,
        t.core_model,
        t.cost_usd,
        t.frontier_cost_usd,
        t.cost_savings_pct,
        t.quality_score,
        t.projected_monthly_savings_usd,
      ].join(",")
    )
    const blob = new Blob([[headers.join(","), ...rows].join("\n")], {
      type: "text/csv;charset=utf-8;",
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url
    a.download = "finops-50-task-intake-benchmark.csv"
    a.click()
    URL.revokeObjectURL(url)
    toast({
      variant: "success",
      appearance: "soft",
      icon: <RiCheckFill />,
      title: "Intake CSV exported",
      description: `Downloaded ${filtered.length} benchmarked enterprise tasks.`,
      progress: true,
    })
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Interactive Enterprise Use-Case Intake Feasibility Scorer */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <form
          onSubmit={handleScoreIntake}
          className="border-light bg-static shadow-neutral-xs flex flex-col gap-4 rounded-2xl border p-6 xl:col-span-6"
        >
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-heading-h6 text-strongest">
                Enterprise Agent Intake Scorer
              </h2>
              <p className="text-ui-caption-md text-placeholder mt-0.5">
                Evaluate new AI use cases for FinOps ROI, SLA compliance, and wave prioritization
              </p>
            </div>
            <Badge variant="primary" appearance="soft" size="sm">
              POST /api/intake
            </Badge>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label className="text-ui-caption-md text-strongest font-medium">
                Use-Case Name
              </label>
              <Input
                value={useCaseName}
                onChange={(e) => setUseCaseName(e.target.value)}
                placeholder="e.g., Contract Clause Deviation Agent"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-ui-caption-md text-strongest font-medium">
                Business Unit
              </label>
              <Input
                value={businessUnit}
                onChange={(e) => setBusinessUnit(e.target.value)}
                placeholder="e.g., Audit & Assurance"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-ui-caption-md text-strongest font-medium">
                Task Class
              </label>
              <select
                value={intakeCat}
                onChange={(e) => setIntakeCat(e.target.value as TaskCategory)}
                className="border-light bg-static text-body-sm text-strongest h-9 rounded-lg border px-2.5 outline-none focus:border-primary-base"
              >
                {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-ui-caption-md text-strongest font-medium">
                Monthly Requests
              </label>
              <Input
                type="number"
                min={100}
                step={5000}
                value={monthlyReqs}
                onChange={(e) => setMonthlyReqs(Number(e.target.value) || 10000)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-ui-caption-md text-strongest font-medium">
                p95 Latency SLA (ms)
              </label>
              <Input
                type="number"
                min={250}
                step={100}
                value={latencySla}
                onChange={(e) => setLatencySla(Number(e.target.value) || 1500)}
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-6 pt-1">
            <label className="flex items-center gap-2 text-xs text-strongest cursor-pointer">
              <Switch
                checked={containsPii}
                onCheckedChange={setContainsPii}
              />
              Contains PII / Regulated Data
            </label>
            <label className="flex items-center gap-2 text-xs text-strongest cursor-pointer">
              <Switch checked={hasEval} onCheckedChange={setHasEval} />
              Golden Eval Dataset Ready
            </label>
          </div>

          <Button
            type="submit"
            variant="primary"
            appearance="solid"
            size="sm"
            disabled={scoring}
            className="w-fit"
          >
            <RiShieldCheckLine />
            <ButtonLabel>
              {scoring ? "Scoring Feasibility..." : "Score Enterprise Use Case"}
            </ButtonLabel>
          </Button>
        </form>

        {/* Assessment Output Card */}
        <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-4 rounded-2xl border p-6 xl:col-span-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-ui-caption-xs text-placeholder uppercase">
                {assessment.business_unit} · {assessment.implementation_wave}
              </p>
              <h3 className="text-heading-h6 text-strongest mt-0.5">
                {assessment.use_case_name}
              </h3>
            </div>
            <div className="flex items-center gap-2">
              <Badge
                variant={
                  assessment.feasibility_score >= 82
                    ? "success"
                    : assessment.feasibility_score >= 68
                      ? "info"
                      : "warning"
                }
                appearance="soft"
                size="sm"
              >
                {assessment.readiness_tier}
              </Badge>
              <Badge variant="primary" appearance="solid" size="sm">
                {assessment.feasibility_score}/100
              </Badge>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3 text-xs">
            <div className="border-light bg-weakest rounded-xl border p-3">
              <p className="text-placeholder">Est. Monthly Savings</p>
              <p className="text-success-base mt-1 font-mono text-base font-semibold tabular-nums">
                ${assessment.estimated_monthly_savings_usd.toLocaleString()}
              </p>
              <p className="text-placeholder mt-0.5 font-mono text-[11px]">
                -{assessment.estimated_savings_pct}% vs Frontier
              </p>
            </div>
            <div className="border-light bg-weakest rounded-xl border p-3">
              <p className="text-placeholder">Primary Route</p>
              <p className="text-strongest mt-1 font-mono text-xs font-semibold break-all">
                {assessment.recommended_primary_model}
              </p>
              <p className="text-placeholder mt-0.5 font-mono text-[11px]">
                Fallback: {assessment.recommended_fallback_model}
              </p>
            </div>
            <div className="border-light bg-weakest rounded-xl border p-3">
              <p className="text-placeholder">Projected p95</p>
              <p className="text-strongest mt-1 font-mono text-base font-semibold tabular-nums">
                {assessment.estimated_p95_latency_ms.toFixed(0)} ms
              </p>
              <p
                className={`mt-0.5 font-mono text-[11px] ${
                  assessment.sla_compliant
                    ? "text-success-base"
                    : "text-error-base"
                }`}
              >
                {assessment.sla_compliant ? "SLA Compliant" : "Exceeds SLA"}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
            <div className="flex flex-col gap-1.5">
              <span className="text-strongest font-semibold">
                Required Governance Controls
              </span>
              <ul className="text-body flex flex-col gap-1 list-disc pl-4">
                {assessment.governance_controls.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </div>
            <div className="flex flex-col gap-1.5">
              <span className="text-strongest font-semibold">Risk Flags</span>
              {assessment.risk_flags.length > 0 ? (
                <ul className="text-warning-strong flex flex-col gap-1 list-disc pl-4">
                  {assessment.risk_flags.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-success-base">
                  Zero blocking risk flags — cleared for Wave 1 rollout.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* 50-Task Benchmark Filter Toolbar + Create UI Pro Table */}
      <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-4 rounded-2xl border p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="w-full max-w-sm">
            <InputGroup size="sm">
              <InputGroupSlot>
                <RiSearch2Line />
                <InputGroupControl
                  type="search"
                  placeholder="Search 50 enterprise tasks, BU, or model..."
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  aria-label="Search benchmark tasks"
                />
              </InputGroupSlot>
            </InputGroup>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-ui-caption-md text-placeholder tabular-nums">
              Showing <strong className="text-strongest">{filtered.length}</strong>{" "}
              / {tasks.length} tasks · Monthly Savings{" "}
              <strong className="text-success-base font-mono">
                $
                {filteredSavings.toLocaleString(undefined, {
                  maximumFractionDigits: 0,
                })}
              </strong>
            </span>
            <Button
              variant="neutral-light"
              appearance="outline"
              size="sm"
              onClick={handleExportCsv}
            >
              <RiDownloadLine />
              <ButtonLabel>Export CSV</ButtonLabel>
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {CATEGORY_FILTERS.map((cat) => (
            <Chip
              key={cat}
              selected={catFilter === cat}
              onClick={() => setCatFilter(cat)}
            >
              {cat === "all" ? "All Categories (50)" : CATEGORY_LABELS[cat]}
            </Chip>
          ))}
        </div>

        <div className="overflow-x-auto">
          <Table.Container resizable={false} className="min-w-[920px]">
            <Table aria-label="50 enterprise agent benchmark tasks">
              <Table.Header>
                <Table.Column id="task" isRowHeader>
                  Task &amp; Business Unit
                </Table.Column>
                <Table.Column id="category">Category</Table.Column>
                <Table.Column id="route">Routed Model &amp; Tier</Table.Column>
                <Table.Column id="complexity">Complexity</Table.Column>
                <Table.Column id="quality" numeric>
                  Quality
                </Table.Column>
                <Table.Column id="savings" numeric>
                  Cost Savings
                </Table.Column>
                <Table.Column id="monthly" numeric>
                  Monthly ROI
                </Table.Column>
              </Table.Header>
              <Table.Body items={filtered}>
                {(row) => (
                  <Table.Row id={row.task_id}>
                    <Table.Cell>
                      <div className="flex flex-col">
                        <span className="text-body-sm text-strongest font-medium">
                          <span className="font-mono text-primary-base mr-1.5 text-xs">
                            {row.task_id}
                          </span>
                          {row.title}
                        </span>
                        <span className="text-ui-caption-xs text-placeholder">
                          {row.business_unit} ·{" "}
                          {row.monthly_volume.toLocaleString()} req/mo
                        </span>
                      </div>
                    </Table.Cell>
                    <Table.Cell>
                      <Badge variant="neutral" appearance="soft" size="sm">
                        {CATEGORY_LABELS[row.category]}
                      </Badge>
                    </Table.Cell>
                    <Table.Cell>
                      <div className="flex flex-col gap-0.5">
                        <div className="flex items-center gap-1.5">
                          <Badge
                            size="sm"
                            appearance="soft"
                            variant={
                              row.core_tier === "lightweight"
                                ? "success"
                                : row.core_tier === "balanced"
                                  ? "info"
                                  : "primary"
                            }
                          >
                            {row.core_tier}
                          </Badge>
                          <span className="font-mono text-xs text-strongest">
                            {row.core_model}
                          </span>
                        </div>
                        <span className="text-ui-caption-xs text-placeholder">
                          {PROVIDER_LABELS[row.core_provider]} ·{" "}
                          {row.latency_ms.toFixed(0)} ms
                        </span>
                      </div>
                    </Table.Cell>
                    <Table.Cell>
                      <div className="flex w-24 items-center gap-2">
                        <Progress
                          value={Math.round(row.complexity_score * 100)}
                          max={100}
                        />
                        <span className="font-mono text-ui-caption-xs text-body tabular-nums">
                          {row.complexity_score.toFixed(2)}
                        </span>
                      </div>
                    </Table.Cell>
                    <Table.Cell numeric>
                      <span className="font-mono text-body-sm text-strongest tabular-nums">
                        {(row.quality_score * 100).toFixed(1)}%
                      </span>
                    </Table.Cell>
                    <Table.Cell numeric>
                      <Badge variant="success" appearance="soft" size="sm">
                        -{row.cost_savings_pct.toFixed(1)}%
                      </Badge>
                    </Table.Cell>
                    <Table.Cell numeric>
                      <span className="font-mono text-body-sm text-strongest font-semibold tabular-nums">
                        $
                        {row.projected_monthly_savings_usd.toLocaleString(
                          undefined,
                          { maximumFractionDigits: 0 }
                        )}
                      </span>
                    </Table.Cell>
                  </Table.Row>
                )}
              </Table.Body>
            </Table>
          </Table.Container>
        </div>
      </div>
    </div>
  )
}
