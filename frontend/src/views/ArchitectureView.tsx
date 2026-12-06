import * as React from "react"
import {
  RiCloudLine,
  RiCodeSSlashLine,
  RiDatabase2Line,
  RiGitBranchLine,
  RiServerLine,
  RiShieldCheckLine,
} from "@create-ui/assets/icons"

import { Badge } from "@/components/ui/badge"
import { Table } from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

const TERRAFORM_RESOURCES = [
  {
    id: "tf-1",
    resource: "aws_cloudfront_distribution.web",
    service: "Amazon CloudFront + OAC",
    purpose: "TLS 1.2+ edge distribution routing `/` to private S3 SPA and `/api/*` to Lambda Function URL",
    guardrail: "SigV4 OAC signed origin; zero public S3 access",
  },
  {
    id: "tf-2",
    resource: "aws_s3_bucket.frontend",
    service: "Amazon S3 (Private)",
    purpose: "Hosts built Ocean Create UI Pro static assets (`frontend/dist/`)",
    guardrail: "BlockPublicAcls + RestrictPublicBuckets + AES256",
  },
  {
    id: "tf-3",
    resource: "aws_lambda_function.finops_api",
    service: "AWS Lambda (Python 3.12)",
    purpose: "Zero-bloat stdlib + boto3 `/api/*` origin serving routing, intake, benchmark, and failover endpoints",
    guardrail: "256 MB memory, 30s timeout, least-privilege IAM",
  },
  {
    id: "tf-4",
    resource: "aws_dynamodb_table.workflow_budgets",
    service: "Amazon DynamoDB (PAY_PER_REQUEST)",
    purpose: "Hard per-workflow USD & token spend ledger + TTL audit records",
    guardrail: "Point-in-time recovery + KMS server-side encryption",
  },
  {
    id: "tf-5",
    resource: "aws_iam_role_policy.bedrock_converse",
    service: "AWS IAM Policy",
    purpose: "Scoped `bedrock:Converse`, `bedrock:InvokeModel`, and DynamoDB budget read/write",
    guardrail: "Zero wildcard admin privileges",
  },
]

export function ArchitectureView() {
  return (
    <div className="border-light bg-static shadow-neutral-xs flex flex-col gap-5 rounded-2xl border p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-heading-h6 text-strongest">
            System Architecture, Failover Sequence &amp; Terraform IaC
          </h2>
          <p className="text-ui-caption-md text-placeholder mt-0.5">
            Production AWS edge + multi-provider FinOps control plane documented in{" "}
            <code className="font-mono text-primary-base">ARCHITECTURE.md</code>{" "}
            and <code className="font-mono text-primary-base">infra/terraform/</code>
          </p>
        </div>
        <Badge variant="primary" appearance="soft" size="sm">
          AWS · Vertex · OpenAI · vLLM
        </Badge>
      </div>

      <Tabs defaultValue="context" variant="horizontal-button" size="sm">
        <TabsList>
          <TabsTrigger value="context" leading={<RiCloudLine />}>
            Business Context
          </TabsTrigger>
          <TabsTrigger value="sequence" leading={<RiGitBranchLine />}>
            429 Failover Sequence
          </TabsTrigger>
          <TabsTrigger value="dataflow" leading={<RiDatabase2Line />}>
            Data-Flow &amp; OTel
          </TabsTrigger>
          <TabsTrigger value="terraform" leading={<RiServerLine />}>
            Terraform IaC Map
          </TabsTrigger>
        </TabsList>

        {/* Tab 1: Business Context Diagram */}
        <TabsContent value="context">
          <div className="border-light bg-weakest overflow-x-auto rounded-2xl border p-5">
            <svg
              viewBox="0 0 880 310"
              className="w-full min-w-[720px]"
              role="img"
              aria-label="Business context architecture diagram"
            >
              <defs>
                <marker
                  id="arrow-ocean"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#0284c7" />
                </marker>
              </defs>

              {/* Layer 1: Enterprise Users */}
              <rect x="16" y="92" width="155" height="122" rx="14" fill="var(--color-static)" stroke="#0284c7" strokeWidth="1.5" />
              <text x="93" y="122" textAnchor="middle" className="fill-strongest text-[12px] font-semibold">Enterprise Intake</text>
              <text x="93" y="142" textAnchor="middle" className="fill-placeholder text-[10px]">AI Transformation BU</text>
              <text x="93" y="160" textAnchor="middle" className="fill-placeholder text-[10px]">FinOps &amp; Platform Eng</text>
              <text x="93" y="182" textAnchor="middle" className="fill-primary-base font-mono text-[10px]">Ocean Create UI SPA</text>

              {/* Arrow 1 -> 2 */}
              <line x1="171" y1="153" x2="218" y2="153" stroke="#0284c7" strokeWidth="1.8" markerEnd="url(#arrow-ocean)" />

              {/* Layer 2: CloudFront + Lambda */}
              <rect x="224" y="40" width="175" height="224" rx="14" fill="var(--color-static)" stroke="#2563eb" strokeWidth="1.5" />
              <text x="311" y="68" textAnchor="middle" className="fill-strongest text-[12px] font-semibold">AWS Edge + API</text>
              <rect x="240" y="84" width="143" height="48" rx="9" fill="var(--color-primary-weakest)" stroke="#0284c7" strokeWidth="1" />
              <text x="311" y="105" textAnchor="middle" className="fill-strongest text-[10.5px] font-medium">CloudFront + OAC</text>
              <text x="311" y="121" textAnchor="middle" className="fill-placeholder font-mono text-[9.5px]">/ → S3 · /api/* → Lambda</text>

              <rect x="240" y="148" width="143" height="98" rx="9" fill="var(--color-weakest)" stroke="var(--color-light)" strokeWidth="1" />
              <text x="311" y="170" textAnchor="middle" className="fill-strongest text-[10.5px] font-medium">FinOps Router Core</text>
              <text x="311" y="188" textAnchor="middle" className="fill-placeholder text-[9.5px]">1. Complexity Classifier</text>
              <text x="311" y="204" textAnchor="middle" className="fill-placeholder text-[9.5px]">2. USD/Token Cap Gate</text>
              <text x="311" y="220" textAnchor="middle" className="fill-placeholder text-[9.5px]">3. 429 Circuit Breaker</text>
              <text x="311" y="236" textAnchor="middle" className="fill-primary-base font-mono text-[9px]">FastAPI + Lambda Handler</text>

              {/* Arrows 2 -> 3 */}
              <line x1="399" y1="88" x2="454" y2="54" stroke="#0284c7" strokeWidth="1.6" markerEnd="url(#arrow-ocean)" />
              <line x1="399" y1="130" x2="454" y2="118" stroke="#0284c7" strokeWidth="1.6" markerEnd="url(#arrow-ocean)" />
              <line x1="399" y1="176" x2="454" y2="182" stroke="#0284c7" strokeWidth="1.6" markerEnd="url(#arrow-ocean)" />
              <line x1="399" y1="220" x2="454" y2="246" stroke="#0284c7" strokeWidth="1.6" markerEnd="url(#arrow-ocean)" />

              {/* Layer 3: 4 Model Providers */}
              {[
                { y: 24, title: "AWS Bedrock", sub: "Claude 3.5 Sonnet · Nova Lite", color: "#2563eb" },
                { y: 90, title: "Google Vertex AI", sub: "Gemini 2.5 Pro · Gemini 2.5 Flash", color: "#0d9488" },
                { y: 156, title: "OpenAI Enterprise", sub: "GPT-4.1 · GPT-4.1 Mini", color: "#0284c7" },
                { y: 222, title: "Open-Weight VPC", sub: "Qwen3-32B · Llama 3.3 70B Standby", color: "#0ea5e9" },
              ].map((p) => (
                <g key={p.title}>
                  <rect x="460" y={p.y} width="190" height="54" rx="11" fill="var(--color-static)" stroke={p.color} strokeWidth="1.4" />
                  <text x="555" y={p.y + 23} textAnchor="middle" className="fill-strongest text-[11px] font-semibold">{p.title}</text>
                  <text x="555" y={p.y + 40} textAnchor="middle" className="fill-placeholder font-mono text-[9.5px]">{p.sub}</text>
                </g>
              ))}

              {/* Arrows 3 -> 4 */}
              <line x1="650" y1="120" x2="698" y2="120" stroke="#0d9488" strokeWidth="1.6" markerEnd="url(#arrow-ocean)" />
              <line x1="650" y1="190" x2="698" y2="210" stroke="#0d9488" strokeWidth="1.6" markerEnd="url(#arrow-ocean)" />

              {/* Layer 4: Governance & Telemetry */}
              <rect x="704" y="54" width="160" height="94" rx="12" fill="var(--color-static)" stroke="#0d9488" strokeWidth="1.4" />
              <text x="784" y="80" textAnchor="middle" className="fill-strongest text-[11px] font-semibold">OTel + LangFuse</text>
              <text x="784" y="99" textAnchor="middle" className="fill-placeholder text-[9.5px]">W3C Trace &amp; Span IDs</text>
              <text x="784" y="116" textAnchor="middle" className="fill-placeholder text-[9.5px]">gen_ai.* Cost &amp; Quality</text>
              <text x="784" y="133" textAnchor="middle" className="fill-primary-base font-mono text-[9.5px]">OTLP JSON Export</text>

              <rect x="704" y="170" width="160" height="90" rx="12" fill="var(--color-static)" stroke="#2563eb" strokeWidth="1.4" />
              <text x="784" y="196" textAnchor="middle" className="fill-strongest text-[11px] font-semibold">DynamoDB Ledger</text>
              <text x="784" y="215" textAnchor="middle" className="fill-placeholder text-[9.5px]">Per-Workflow USD Cap</text>
              <text x="784" y="232" textAnchor="middle" className="fill-placeholder text-[9.5px]">Token Quota State</text>
              <text x="784" y="248" textAnchor="middle" className="fill-primary-base font-mono text-[9.5px]">PAY_PER_REQUEST</text>
            </svg>
          </div>
        </TabsContent>

        {/* Tab 2: Failover Sequence */}
        <TabsContent value="sequence">
          <div className="border-light bg-weakest flex flex-col gap-3 rounded-2xl border p-5">
            <h3 className="text-body-md text-strongest font-semibold">
              Multi-Provider Circuit-Breaker 429 Failover Sequence
            </h3>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
              {[
                {
                  step: "01",
                  title: "Step Complexity Score",
                  detail: "Scores prompt + category + token volume into Lightweight (<0.50), Balanced (0.50–0.74), or Frontier (>=0.74).",
                },
                {
                  step: "02",
                  title: "Hard USD Budget Gate",
                  detail: "Checks remaining workflow USD cap. Safely downgrades candidate chain if primary exceeds cap.",
                },
                {
                  step: "03",
                  title: "HTTP 429 & Backoff",
                  detail: "Primary provider returns 429. Router waits jittered exponential backoff (65ms * 2^k) and retries once.",
                },
                {
                  step: "04",
                  title: "Circuit Breaker OPEN",
                  detail: "2 consecutive 429s trip provider circuit OPEN (15s cooldown). Traffic immediately routes to healthy peer.",
                },
                {
                  step: "05",
                  title: "Standby & OTel Emit",
                  detail: "Provisioned open-weight standby guarantees 100% burst recovery; emits OTel/LangFuse span with failover trail.",
                },
              ].map((item) => (
                <div
                  key={item.step}
                  className="border-light bg-static flex flex-col gap-2 rounded-xl border p-4"
                >
                  <span className="font-mono text-xs font-semibold text-primary-base">
                    STEP {item.step}
                  </span>
                  <span className="text-body-sm text-strongest font-semibold">
                    {item.title}
                  </span>
                  <p className="text-ui-caption-xs text-body leading-relaxed">
                    {item.detail}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </TabsContent>

        {/* Tab 3: Data Flow & OTel Schema */}
        <TabsContent value="dataflow">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="border-light bg-weakest flex flex-col gap-3 rounded-2xl border p-5">
              <div className="flex items-center gap-2">
                <RiShieldCheckLine className="size-4 text-primary-base" />
                <h3 className="text-body-md text-strongest font-semibold">
                  End-to-End FinOps Control Data-Flow
                </h3>
              </div>
              <ol className="text-body-sm flex flex-col gap-2.5 pl-4 list-decimal">
                <li>
                  <strong>Intake Payload Normalization:</strong> Decomposes each
                  enterprise task into 3 measurable spans (triage → core
                  execution → schema formatting).
                </li>
                <li>
                  <strong>Pareto Policy Resolution:</strong> Matches step tier
                  to the lowest-cost provider satisfying quality &amp; PII
                  residency requirements.
                </li>
                <li>
                  <strong>Live Bedrock / Simulation Execution:</strong> Calls
                  AWS Bedrock Converse API when{" "}
                  <code className="font-mono text-xs">FINOPS_LIVE_BEDROCK=1</code>,
                  or deterministic latency/cost simulator otherwise.
                </li>
                <li>
                  <strong>Telemetry &amp; Eval Sink:</strong> Persists W3C
                  trace spans with{" "}
                  <code className="font-mono text-xs">gen_ai.*</code> and{" "}
                  <code className="font-mono text-xs">finops.*</code> attributes
                  ready for OTLP collectors and LangFuse.
                </li>
              </ol>
            </div>

            <div className="border-light bg-weakest flex flex-col gap-2 rounded-2xl border p-5">
              <div className="flex items-center gap-2">
                <RiCodeSSlashLine className="size-4 text-primary-base" />
                <h3 className="text-body-md text-strongest font-semibold">
                  Emitted OTel + LangFuse Span Contract
                </h3>
              </div>
              <pre className="bg-static border-light text-strong overflow-x-auto rounded-xl border p-3.5 font-mono text-xs leading-relaxed">
{`{
  "traceId": "9f2c8d1a4e7b6c0f3a2d8e5b1c4f9a7e",
  "spanId": "4b8e1c2f9a3d7e05",
  "attributes": {
    "gen_ai.system": "aws_bedrock",
    "gen_ai.request.model": "amazon.nova-lite-v1:0",
    "gen_ai.usage.input_tokens": 1150,
    "gen_ai.usage.output_tokens": 258,
    "finops.routing.tier": "lightweight",
    "finops.cost.usd": 0.0001309,
    "finops.fallback.triggered": false,
    "finops.circuit_breaker.state": "CLOSED",
    "eval.quality.score": 0.9562
  }
}`}
              </pre>
            </div>
          </div>
        </TabsContent>

        {/* Tab 4: Terraform Resource Map */}
        <TabsContent value="terraform">
          <div className="overflow-x-auto">
            <Table.Container resizable={false} className="min-w-[700px]">
              <Table aria-label="Terraform infrastructure resources">
                <Table.Header>
                  <Table.Column id="resource" isRowHeader>
                    Terraform Resource
                  </Table.Column>
                  <Table.Column id="service">AWS Service</Table.Column>
                  <Table.Column id="purpose">Role in FinOps Stack</Table.Column>
                  <Table.Column id="guardrail">Security / FinOps Guardrail</Table.Column>
                </Table.Header>
                <Table.Body items={TERRAFORM_RESOURCES}>
                  {(row) => (
                    <Table.Row id={row.id}>
                      <Table.Cell>
                        <code className="font-mono text-xs text-primary-base font-medium">
                          {row.resource}
                        </code>
                      </Table.Cell>
                      <Table.Cell>
                        <Badge variant="info" appearance="soft" size="sm">
                          {row.service}
                        </Badge>
                      </Table.Cell>
                      <Table.Cell>
                        <span className="text-body-sm text-body">
                          {row.purpose}
                        </span>
                      </Table.Cell>
                      <Table.Cell>
                        <span className="text-ui-caption-xs text-strongest">
                          {row.guardrail}
                        </span>
                      </Table.Cell>
                    </Table.Row>
                  )}
                </Table.Body>
              </Table>
            </Table.Container>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  )
}
