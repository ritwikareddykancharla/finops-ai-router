import * as React from "react"
import {
  RiArrowRightSLine,
  RiCpuLine,
  RiDashboard2Line,
  RiGitBranchLine,
  RiMoonLine,
  RiShieldCheckLine,
  RiSidebarFoldLine,
  RiSidebarUnfoldLine,
  RiSparkling2Line,
  RiSunLine,
  RiTableLine,
} from "@create-ui/assets/icons"

import {
  INITIAL_BENCHMARK,
  OCEAN_THEME,
  type BenchmarkResults,
} from "@/data/finopsTypes"
import { ArchitectureView } from "@/views/ArchitectureView"
import { IntakeWorkbenchView } from "@/views/IntakeWorkbenchView"
import { OverviewView } from "@/views/OverviewView"
import { RouterSandboxView } from "@/views/RouterSandboxView"
import { Badge } from "@/components/ui/badge"
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"
import { Button, ButtonLabel } from "@/components/ui/button"
import {
  Sidebar,
  SidebarBrand,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { Toaster, toast } from "@/components/ui/toast"

type NavView = "overview" | "sandbox" | "intake" | "architecture"

const VIEW_META: Record<
  NavView,
  { title: string; breadcrumb: string; subtitle: string }
> = {
  overview: {
    title: "Pareto Benchmark & FinOps Overview",
    breadcrumb: "Benchmark Overview",
    subtitle:
      "50-task multi-provider evaluation across AWS Bedrock, Google Vertex AI, OpenAI & Open-Weight",
  },
  sandbox: {
    title: "Live FinOps Router Sandbox",
    breadcrumb: "Live Router Sandbox",
    subtitle:
      "Interactive step complexity routing, hard USD budget guardrails, and 429 circuit-breaker failover",
  },
  intake: {
    title: "Enterprise Agent Use-Case Intake Workbench",
    breadcrumb: "Use-Case Intake",
    subtitle:
      "50 benchmarked enterprise workloads + live feasibility scorer for AI Transformation prioritization",
  },
  architecture: {
    title: "Architecture, Failover Sequence & Terraform IaC",
    breadcrumb: "Architecture & IaC",
    subtitle:
      "CloudFront OAC + Lambda Function URL + DynamoDB budget ledger + OpenTelemetry/LangFuse spans",
  },
}

function FinOpsBrandMark() {
  return (
    <div
      className="flex size-8 items-center justify-center rounded-xl text-white shadow-sm"
      style={{ background: OCEAN_THEME.promoGradient }}
    >
      <RiSparkling2Line className="size-4" />
    </div>
  )
}

export function App() {
  const [dark, setDark] = React.useState(false)
  const [activeView, setActiveView] = React.useState<NavView>("overview")
  const [benchmark, setBenchmark] =
    React.useState<BenchmarkResults>(INITIAL_BENCHMARK)
  const [apiOnline, setApiOnline] = React.useState(false)

  // Lock Create UI Pro Ocean theme on <html> and sync light/dark mode
  React.useEffect(() => {
    document.documentElement.dataset.theme = "ocean"
  }, [])

  React.useEffect(() => {
    document.documentElement.classList.toggle("dark", dark)
  }, [dark])

  // Attempt live /api/health & /api/benchmark sync (graceful fallback to bundled results.json)
  React.useEffect(() => {
    let active = true
    ;(async () => {
      try {
        const [healthRes, benchRes] = await Promise.all([
          fetch("/api/health"),
          fetch("/api/benchmark"),
        ])
        if (!active) return
        if (healthRes.ok) {
          setApiOnline(true)
        }
        if (benchRes.ok) {
          const data = (await benchRes.json()) as BenchmarkResults
          if (data?.headline_metrics) {
            setBenchmark(data)
          }
        }
      } catch {
        // Standalone static preview uses bundled measured benchmarks/results.json
      }
    })()
    return () => {
      active = false
    }
  }, [])

  const meta = VIEW_META[activeView]
  const hm = benchmark.headline_metrics

  const handleToggleDark = () => {
    setDark((prev) => {
      const next = !prev
      toast({
        variant: "info",
        appearance: "soft",
        title: next ? "Ocean Dark mode active" : "Ocean Light mode active",
        description: "Cobalt · Sky · Mint semantic tokens updated.",
        progress: true,
      })
      return next
    })
  }

  return (
    <div className="bg-weakest text-body flex min-h-screen font-body antialiased">
      {/* Collapsible Create UI Pro Sidebar */}
      <aside className="sticky top-0 h-screen shrink-0">
        <Sidebar className="h-full">
          <SidebarHeader>
            <SidebarBrand
              logo={<FinOpsBrandMark />}
              logoClassName="bg-transparent p-component-none"
              title="FinOps Router"
              subtitle="Multi-Provider AI"
            />
            <SidebarTrigger aria-label="Toggle sidebar">
              <RiSidebarFoldLine className="group-data-[state=collapsed]/sidebar:hidden" />
              <RiSidebarUnfoldLine className="hidden group-data-[state=collapsed]/sidebar:block" />
            </SidebarTrigger>
          </SidebarHeader>

          <SidebarContent>
            <SidebarGroup>
              <SidebarGroupLabel>Control Plane</SidebarGroupLabel>
              <SidebarMenu
                value={activeView}
                onValueChange={(v) => setActiveView(v as NavView)}
              >
                <SidebarMenuItem>
                  <SidebarMenuButton
                    value="overview"
                    tooltip="Pareto Overview"
                    leading={<RiDashboard2Line />}
                    trailing={<RiArrowRightSLine />}
                    label="Pareto Overview"
                  />
                </SidebarMenuItem>

                <SidebarMenuItem>
                  <SidebarMenuButton
                    value="sandbox"
                    tooltip="Live Router Sandbox"
                    leading={<RiCpuLine />}
                    trailing={<RiArrowRightSLine />}
                    label="Live Router Sandbox"
                  >
                    <Badge variant="primary" appearance="soft" size="xs">
                      Live
                    </Badge>
                  </SidebarMenuButton>
                </SidebarMenuItem>

                <SidebarMenuItem>
                  <SidebarMenuButton
                    value="intake"
                    tooltip="Use-Case Intake"
                    leading={<RiTableLine />}
                    trailing={<RiArrowRightSLine />}
                    label="Use-Case Intake"
                  >
                    <Badge numberOnly variant="info" appearance="soft" size="xs">
                      {benchmark.task_count}
                    </Badge>
                  </SidebarMenuButton>
                </SidebarMenuItem>

                <SidebarMenuItem>
                  <SidebarMenuButton
                    value="architecture"
                    tooltip="Architecture & IaC"
                    leading={<RiGitBranchLine />}
                    trailing={<RiArrowRightSLine />}
                    label="Architecture & IaC"
                  />
                </SidebarMenuItem>
              </SidebarMenu>
            </SidebarGroup>

            <SidebarGroup className="mt-4 group-data-[state=collapsed]/sidebar:hidden">
              <SidebarGroupLabel>Live Benchmark Summary</SidebarGroupLabel>
              <div className="border-light bg-weakest mx-2 flex flex-col gap-2 rounded-xl border p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-placeholder">Blended Cost</span>
                  <span className="font-mono font-semibold text-success-base">
                    -{hm.blended_cost_reduction_pct.toFixed(1)}%
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-placeholder">p95 Latency</span>
                  <span className="font-mono font-semibold text-primary-base">
                    -{hm.p95_latency_reduction_pct.toFixed(1)}%
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-placeholder">Quality Score</span>
                  <span className="font-mono font-semibold text-strongest">
                    {hm.tiered_avg_quality_pct.toFixed(2)}%
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-placeholder">429 Recovery</span>
                  <span className="font-mono font-semibold text-success-base">
                    {hm.failover_429_recovery_rate_pct.toFixed(0)}%
                  </span>
                </div>
              </div>
            </SidebarGroup>
          </SidebarContent>

          <SidebarFooter>
            <div className="flex items-center justify-between gap-2 px-1 group-data-[state=collapsed]/sidebar:justify-center">
              <div className="flex items-center gap-2 group-data-[state=collapsed]/sidebar:hidden">
                <RiShieldCheckLine className="size-4 text-primary-base" />
                <div className="flex flex-col">
                  <span className="text-ui-caption-xs text-strongest font-semibold">
                    Ocean Theme
                  </span>
                  <span className="text-[10px] text-placeholder">
                    Bedrock · Vertex · OpenAI
                  </span>
                </div>
              </div>
              <Badge
                variant={apiOnline ? "success" : "primary"}
                appearance="soft"
                size="sm"
                className="group-data-[state=collapsed]/sidebar:hidden"
              >
                {apiOnline ? "API Live" : "Verified"}
              </Badge>
            </div>
          </SidebarFooter>
        </Sidebar>
      </aside>

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar with Breadcrumb + Status + Theme Mode Toggle */}
        <header className="border-light bg-static/90 sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b px-6 py-3.5 backdrop-blur-md">
          <div className="flex flex-col gap-1">
            <Breadcrumb variant="neutral" appearance="ghost" separator="slash">
              <BreadcrumbItem
                href="#overview"
                onClick={(e) => {
                  e.preventDefault()
                  setActiveView("overview")
                }}
              >
                FinOps AI Router
              </BreadcrumbItem>
              <BreadcrumbSeparator />
              <BreadcrumbItem href={`#${activeView}`} current>
                {meta.breadcrumb}
              </BreadcrumbItem>
            </Breadcrumb>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="primary" appearance="soft" size="sm">
              Ocean · Cobalt · Sky · Mint
            </Badge>
            <Badge
              variant={apiOnline ? "success" : "info"}
              appearance="soft"
              size="sm"
            >
              {apiOnline ? "Lambda / FastAPI Connected" : "Measured Benchmark Mode"}
            </Badge>
            <Button
              variant="neutral-light"
              appearance="outline"
              size="sm"
              onClick={handleToggleDark}
              aria-label="Toggle light or dark mode"
            >
              {dark ? <RiSunLine /> : <RiMoonLine />}
              <ButtonLabel>{dark ? "Light" : "Dark"}</ButtonLabel>
            </Button>
          </div>
        </header>

        {/* Page Heading + Active View */}
        <main className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col gap-6 p-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h1 className="text-heading-h5 text-strongest">{meta.title}</h1>
              <p className="text-body-sm text-placeholder mt-1">
                {meta.subtitle}
              </p>
            </div>
            {activeView !== "sandbox" ? (
              <Button
                variant="primary"
                appearance="solid"
                size="sm"
                onClick={() => setActiveView("sandbox")}
              >
                <RiCpuLine />
                <ButtonLabel>Open Live Router Sandbox</ButtonLabel>
              </Button>
            ) : null}
          </div>

          {activeView === "overview" ? (
            <OverviewView benchmark={benchmark} onNavigate={setActiveView} />
          ) : null}
          {activeView === "sandbox" ? (
            <RouterSandboxView apiOnline={apiOnline} />
          ) : null}
          {activeView === "intake" ? (
            <IntakeWorkbenchView tasks={benchmark.tasks} />
          ) : null}
          {activeView === "architecture" ? <ArchitectureView /> : null}
        </main>
      </div>

      <Toaster position="bottom-right" />
    </div>
  )
}

export default App
