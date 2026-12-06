#!/usr/bin/env python3
"""Executable 50-task Multi-Provider Enterprise FinOps Router Benchmark.

Runs 50 realistic multi-step enterprise agent intake workflows across 5 categories
through the FinOpsRouter comparing:
  - All-Frontier Baseline
  - Tiered FinOps Router
  - Lightweight-Only
plus provider-specific Pareto comparisons (AWS Bedrock, Google Vertex AI, OpenAI)
and a 50-request HTTP 429 rate-limit burst failover stress test.

Writes measured outputs to benchmarks/results.json.
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.router import FinOpsRouter
from backend.app.schemas import (
    ProviderName,
    RouteRequest,
    RoutingPolicy,
    TaskCategory,
    WorkflowStep,
)


def percentile(sorted_values: List[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = (len(sorted_values) - 1) * pct
    lo = int(idx)
    hi = min(len(sorted_values) - 1, lo + 1)
    frac = idx - lo
    return round(sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac, 2)


# 50 realistic enterprise agent intake tasks (10 per category)
ENTERPRISE_TASKS: List[Dict[str, Any]] = [
    # --- 1. Extraction (10 tasks) ---
    {
        "task_id": "EXT-01",
        "title": "AP Invoice Line-Item Extraction",
        "business_unit": "Finance Ops",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 240_000,
        "input_tokens": 1150,
        "output_tokens": 260,
        "prompt": "Extract vendor tax ID, PO number, SKU line items, net terms, and subtotal into strict JSON schema.",
    },
    {
        "task_id": "EXT-02",
        "title": "MSA Auto-Renewal Clause Parser",
        "business_unit": "Legal & Procurement",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 45_000,
        "input_tokens": 2400,
        "output_tokens": 290,
        "prompt": "Extract notice window, renewal term, termination-for-convenience rights, and liability cap fields from MSA.",
    },
    {
        "task_id": "EXT-03",
        "title": "KYC Beneficial Ownership Parsing",
        "business_unit": "Risk & Compliance",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 85_000,
        "input_tokens": 1650,
        "output_tokens": 240,
        "prompt": "Parse corporate registry filings to extract beneficial owners >25%, jurisdiction, and incorporation dates.",
    },
    {
        "task_id": "EXT-04",
        "title": "SAP Purchase Order Schema Normalization",
        "business_unit": "Supply Chain",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 310_000,
        "input_tokens": 920,
        "output_tokens": 210,
        "prompt": "Normalize raw EDI-850 supplier payloads into canonical SAP S/4HANA purchase order JSON.",
    },
    {
        "task_id": "EXT-05",
        "title": "SEC 10-K Debt Maturity Table Extraction",
        "business_unit": "Audit & Assurance",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 22_000,
        "input_tokens": 2800,
        "output_tokens": 320,
        "prompt": "Extract five-year debt maturity schedules, weighted coupon rates, and covenant ratios into tabular JSON.",
    },
    {
        "task_id": "EXT-06",
        "title": "Pharmacovigilance Adverse Event Fields",
        "business_unit": "Life Sciences",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 64_000,
        "input_tokens": 1450,
        "output_tokens": 270,
        "prompt": "Extract MedDRA symptom terms, dosage, onset date, and reporter causality flag from safety intake narrative.",
    },
    {
        "task_id": "EXT-07",
        "title": "HR Offer Letter PII Redaction & Structuring",
        "business_unit": "Human Capital",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 55_000,
        "input_tokens": 1050,
        "output_tokens": 195,
        "prompt": "Redact SSN and home address while extracting job grade, start date, base salary, and bonus target.",
    },
    {
        "task_id": "EXT-08",
        "title": "Insurance FNOL Claim Intake Extraction",
        "business_unit": "Insurance Ops",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 190_000,
        "input_tokens": 1300,
        "output_tokens": 250,
        "prompt": "Extract policy number, loss timestamp, incident location, and vehicle VIN from call transcript.",
    },
    {
        "task_id": "EXT-09",
        "title": "Supplier ESG Scope-3 Certificate Parser",
        "business_unit": "Sustainability",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 38_000,
        "input_tokens": 1750,
        "output_tokens": 230,
        "prompt": "Extract verified tCO2e emissions, certification body, expiry date, and facility ISO code.",
    },
    {
        "task_id": "EXT-10",
        "title": "SOC 2 Type II Exception Extractor",
        "business_unit": "Cyber Risk",
        "category": TaskCategory.EXTRACTION,
        "monthly_volume": 18_000,
        "input_tokens": 2650,
        "output_tokens": 310,
        "prompt": "Parse third-party SOC 2 bridge letters to extract trust criteria IDs, exceptions, and management responses.",
    },
    # --- 2. Classification (10 tasks) ---
    {
        "task_id": "CLS-01",
        "title": "ServiceNow P1/P2 Incident Triage",
        "business_unit": "IT Operations",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 420_000,
        "input_tokens": 780,
        "output_tokens": 115,
        "prompt": "Classify incoming enterprise IT alert into severity P1-P4, owning resolver group, and SLA tier.",
    },
    {
        "task_id": "CLS-02",
        "title": "B2B Renewal Churn-Intent Tagging",
        "business_unit": "Commercial Ops",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 140_000,
        "input_tokens": 1100,
        "output_tokens": 130,
        "prompt": "Classify account call notes into Healthy, Expansion, Price-Sensitive, or High-Churn-Risk tags.",
    },
    {
        "task_id": "CLS-03",
        "title": "GDPR vs. CCPA Privacy Request Routing",
        "business_unit": "Privacy Office",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 95_000,
        "input_tokens": 860,
        "output_tokens": 120,
        "prompt": "Route consumer privacy intake ticket by statutory regime (GDPR/CCPA/CPRA) and verification workflow.",
    },
    {
        "task_id": "CLS-04",
        "title": "Corporate Expense GL-Account Classifier",
        "business_unit": "Finance Ops",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 510_000,
        "input_tokens": 640,
        "output_tokens": 95,
        "prompt": "Classify receipt merchant and memo into chart-of-accounts GL code and tax-deductibility bucket.",
    },
    {
        "task_id": "CLS-05",
        "title": "Phishing & BEC Email Triage Gate",
        "business_unit": "Cyber Security",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 380_000,
        "input_tokens": 980,
        "output_tokens": 125,
        "prompt": "Triage reported email headers and body as Benign, Credential-Harvest, BEC-Wire-Fraud, or Malware.",
    },
    {
        "task_id": "CLS-06",
        "title": "Procurement Clause Deviation Grader",
        "business_unit": "Legal & Procurement",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 72_000,
        "input_tokens": 1420,
        "output_tokens": 150,
        "prompt": "Classify redlined indemnity clause as Standard-Approve, Playbook-Fallback, or Legal-Escalation.",
    },
    {
        "task_id": "CLS-07",
        "title": "Earnings Transcript Sentiment & Topic Tag",
        "business_unit": "Strategy & M&A",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 65_000,
        "input_tokens": 1520,
        "output_tokens": 140,
        "prompt": "Label analyst Q&A segments by margin outlook, capex guidance, and AI adoption sentiment.",
    },
    {
        "task_id": "CLS-08",
        "title": "M&A Virtual Data Room Document Taxonomy",
        "business_unit": "Strategy & M&A",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 125_000,
        "input_tokens": 1080,
        "output_tokens": 110,
        "prompt": "Classify uploaded VDR PDF snippet into Tax, IP, Employment, Material-Contracts, or Litigation.",
    },
    {
        "task_id": "CLS-09",
        "title": "Regulatory Circular Impact Urgency Gate",
        "business_unit": "Risk & Compliance",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 48_000,
        "input_tokens": 1350,
        "output_tokens": 135,
        "prompt": "Classify Fed/OCC/SEC bulletin by affected business line and mandatory compliance deadline bucket.",
    },
    {
        "task_id": "CLS-10",
        "title": "Cloud FinOps Spend Spike Triage",
        "business_unit": "Cloud Platform",
        "category": TaskCategory.CLASSIFICATION,
        "monthly_volume": 210_000,
        "input_tokens": 890,
        "output_tokens": 120,
        "prompt": "Classify hourly AWS/GCP billing anomaly into Runaway-LLM-Loop, Idle-GPU, NAT-Egress, or Expected-Batch.",
    },
    # --- 3. RAG Synthesis (10 tasks) ---
    {
        "task_id": "RAG-01",
        "title": "Multi-State Sales Tax Nexus Advisor",
        "business_unit": "Tax Transformation",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 115_000,
        "input_tokens": 2950,
        "output_tokens": 440,
        "prompt": "Synthesize retrieved state nexus statutes to answer SaaS taxability with exact section citations.",
    },
    {
        "task_id": "RAG-02",
        "title": "SAP S/4HANA Cutover Runbook Copilot",
        "business_unit": "Enterprise Tech",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 88_000,
        "input_tokens": 2600,
        "output_tokens": 410,
        "prompt": "Synthesize cutover dependency steps and rollback triggers from retrieved deployment runbooks.",
    },
    {
        "task_id": "RAG-03",
        "title": "Employee Global Mobility Policy Q&A",
        "business_unit": "Human Capital",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 160_000,
        "input_tokens": 2250,
        "output_tokens": 360,
        "prompt": "Answer cross-border remote-work eligibility and tax-equalization questions citing HR policy passages.",
    },
    {
        "task_id": "RAG-04",
        "title": "Vendor SLA Credit Evidence Digest",
        "business_unit": "Legal & Procurement",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 34_000,
        "input_tokens": 3100,
        "output_tokens": 460,
        "prompt": "Synthesize outage incident logs and MSA SLA schedules to compute eligible service credits.",
    },
    {
        "task_id": "RAG-05",
        "title": "Zero-Trust Security Architecture Q&A",
        "business_unit": "Cyber Risk",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 92_000,
        "input_tokens": 2480,
        "output_tokens": 390,
        "prompt": "Synthesize internal IAM and Bedrock VPC PrivateLink standards to answer developer intake questions.",
    },
    {
        "task_id": "RAG-06",
        "title": "Clinical Trial Literature Synthesis",
        "business_unit": "Life Sciences",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 41_000,
        "input_tokens": 3400,
        "output_tokens": 510,
        "prompt": "Synthesize Phase-III oncology protocol endpoints across retrieved FDA guidance and peer papers.",
    },
    {
        "task_id": "RAG-07",
        "title": "Tariff & Customs HS-Code Impact Brief",
        "business_unit": "Supply Chain",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 58_000,
        "input_tokens": 2720,
        "output_tokens": 420,
        "prompt": "Synthesize updated trade tariff schedules and BOM sourcing docs to summarize landed-cost impact.",
    },
    {
        "task_id": "RAG-08",
        "title": "Wealth Advisory Quarterly Brief Generator",
        "business_unit": "Financial Services",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 74_000,
        "input_tokens": 2550,
        "output_tokens": 450,
        "prompt": "Synthesize approved CIO market commentary and client holdings into compliant quarterly summary.",
    },
    {
        "task_id": "RAG-09",
        "title": "Audit Workpaper Cross-Reference Copilot",
        "business_unit": "Audit & Assurance",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 63_000,
        "input_tokens": 3250,
        "output_tokens": 480,
        "prompt": "Synthesize prior-year audit workpapers and ASC 606 guidance to highlight revenue-recognition deltas.",
    },
    {
        "task_id": "RAG-10",
        "title": "Platform Engineering ADR Knowledge Search",
        "business_unit": "Cloud Platform",
        "category": TaskCategory.RAG_SYNTHESIS,
        "monthly_volume": 105_000,
        "input_tokens": 2180,
        "output_tokens": 350,
        "prompt": "Synthesize architectural decision records explaining event-bus partitioning and retry policies.",
    },
    # --- 4. Code & SQL Generation (10 tasks) ---
    {
        "task_id": "COD-01",
        "title": "Snowflake ASC-606 Deferred Revenue SQL",
        "business_unit": "Finance Ops",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 62_000,
        "input_tokens": 1850,
        "output_tokens": 460,
        "prompt": "Generate parameterized Snowflake SQL calculating monthly deferred revenue waterfall by contract SKU.",
    },
    {
        "task_id": "COD-02",
        "title": "dbt Incremental Customer LTV Model",
        "business_unit": "Data Engineering",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 79_000,
        "input_tokens": 1920,
        "output_tokens": 510,
        "prompt": "Write dbt incremental SQL model with merge strategy, late-arriving event window, and schema tests.",
    },
    {
        "task_id": "COD-03",
        "title": "PySpark CDC Deduplication Pipeline",
        "business_unit": "Data Engineering",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 54_000,
        "input_tokens": 2100,
        "output_tokens": 540,
        "prompt": "Generate PySpark Structured Streaming job deduplicating Debezium CDC records into Iceberg table.",
    },
    {
        "task_id": "COD-04",
        "title": "Terraform S3 + CloudFront OAC Module",
        "business_unit": "Cloud Platform",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 47_000,
        "input_tokens": 1750,
        "output_tokens": 520,
        "prompt": "Write Terraform module provisioning private S3 origin, CloudFront OAC, and TLS 1.2 policy.",
    },
    {
        "task_id": "COD-05",
        "title": "FastAPI Token-Bucket Rate Limiter",
        "business_unit": "AI Platform",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 68_000,
        "input_tokens": 1680,
        "output_tokens": 490,
        "prompt": "Write async FastAPI middleware enforcing per-tenant TPM/RPM token-bucket caps with Retry-After headers.",
    },
    {
        "task_id": "COD-06",
        "title": "BigQuery Cohort Retention Analytics SQL",
        "business_unit": "Commercial Ops",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 91_000,
        "input_tokens": 1620,
        "output_tokens": 410,
        "prompt": "Write BigQuery SQL computing 12-month net dollar retention cohorts partitioned by enterprise segment.",
    },
    {
        "task_id": "COD-07",
        "title": "Airflow Dynamic Task Mapping Refactor",
        "business_unit": "Data Engineering",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 39_000,
        "input_tokens": 2200,
        "output_tokens": 530,
        "prompt": "Refactor legacy Airflow loop DAG into TaskFlow dynamic task mapping with exponential retry backoff.",
    },
    {
        "task_id": "COD-08",
        "title": "OPA Rego Multi-Tenant RBAC Policy",
        "business_unit": "Cyber Security",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 51_000,
        "input_tokens": 1790,
        "output_tokens": 430,
        "prompt": "Author OPA Rego policy restricting frontier LLM model access by cost-center role and PII tag.",
    },
    {
        "task_id": "COD-09",
        "title": "OpenTelemetry Python Span Decorator",
        "business_unit": "AI Platform",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 44_000,
        "input_tokens": 1640,
        "output_tokens": 450,
        "prompt": "Generate reusable Python decorator emitting OpenTelemetry GenAI semantic attributes and cost metrics.",
    },
    {
        "task_id": "COD-10",
        "title": "DuckDB Parquet FinOps Cost Anomaly Query",
        "business_unit": "Cloud Platform",
        "category": TaskCategory.CODE_SQL,
        "monthly_volume": 73_000,
        "input_tokens": 1580,
        "output_tokens": 395,
        "prompt": "Write DuckDB SQL over CUR Parquet files computing rolling 7-day z-scores by AWS service and tag.",
    },
    # --- 5. Multi-Step Reasoning (10 tasks) ---
    {
        "task_id": "RSN-01",
        "title": "SOX ITGC Control Failure Root-Cause Audit",
        "business_unit": "Audit & Assurance",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 16_000,
        "input_tokens": 3600,
        "output_tokens": 740,
        "prompt": "Reconcile change-management tickets, IAM privilege logs, and compensating controls to assess SOX material weakness root cause.",
    },
    {
        "task_id": "RSN-02",
        "title": "Post-Merger Dual-ERP Consolidation Trade-Off",
        "business_unit": "Strategy & M&A",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 12_000,
        "input_tokens": 3850,
        "output_tokens": 790,
        "prompt": "Evaluate SAP vs. Oracle consolidation architecture trade-offs across 14 subsidiaries, TSA deadlines, and synergy capture.",
    },
    {
        "task_id": "RSN-03",
        "title": "Multi-Region GenAI Failover & Capacity Plan",
        "business_unit": "AI Platform",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 24_000,
        "input_tokens": 3350,
        "output_tokens": 720,
        "prompt": "Design multi-provider Bedrock/Vertex/OpenAI architecture with circuit-breaker failover, provisioned throughput sizing, and FinOps guardrails.",
    },
    {
        "task_id": "RSN-04",
        "title": "Cross-Border Transfer Pricing Counterfactual",
        "business_unit": "Tax Transformation",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 14_000,
        "input_tokens": 3700,
        "output_tokens": 760,
        "prompt": "Perform multi-hop OECD Pillar Two counterfactual analysis reconciling IP royalties and intercompany cost-sharing contradictions.",
    },
    {
        "task_id": "RSN-05",
        "title": "Mainframe Strangler-Fig Migration Sequence",
        "business_unit": "Enterprise Tech",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 19_000,
        "input_tokens": 3500,
        "output_tokens": 750,
        "prompt": "Construct risk-adjusted COBOL-to-cloud migration plan sequencing tightly coupled ledger modules with zero-downtime CDC dual writes.",
    },
    {
        "task_id": "RSN-06",
        "title": "HIPAA Multi-Hop PHI Blast-Radius Assessment",
        "business_unit": "Life Sciences",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 15_000,
        "input_tokens": 3450,
        "output_tokens": 710,
        "prompt": "Trace multi-hop data lineage across EHR exports, RAG vector indexes, and downstream caches to quantify HIPAA breach scope.",
    },
    {
        "task_id": "RSN-07",
        "title": "Dual-Sourcing Supply-Chain Shock Simulation",
        "business_unit": "Supply Chain",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 21_000,
        "input_tokens": 3300,
        "output_tokens": 690,
        "prompt": "Reason through port disruption counterfactuals, safety-stock buffers, and air-freight cost trade-offs for 8 critical SKUs.",
    },
    {
        "task_id": "RSN-08",
        "title": "Enterprise LLM Eval Statistical Power Design",
        "business_unit": "AI Transformation",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 27_000,
        "input_tokens": 3100,
        "output_tokens": 680,
        "prompt": "Design stratified LLM-as-judge vs. human-gold evaluation architecture to detect a 1.5% quality regression with 95% power.",
    },
    {
        "task_id": "RSN-09",
        "title": "Basel III Liquidity Stress Reconciliation",
        "business_unit": "Financial Services",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 13_000,
        "input_tokens": 3900,
        "output_tokens": 810,
        "prompt": "Reconcile HQLA haircuts, intraday repo outflows, and regulatory contradictions under 30-day severe liquidity stress.",
    },
    {
        "task_id": "RSN-10",
        "title": "Autonomous Agent Guardrails & HITL Matrix",
        "business_unit": "AI Transformation",
        "category": TaskCategory.MULTI_STEP_REASONING,
        "monthly_volume": 29_000,
        "input_tokens": 3250,
        "output_tokens": 730,
        "prompt": "Synthesize risk-tiered governance architecture defining autonomous execution boundaries, budget caps, and mandatory human approvals.",
    },
]


def build_task_steps(task: Dict[str, Any]) -> List[WorkflowStep]:
    """Construct a realistic 3-step agent workflow for each benchmark task."""
    cat: TaskCategory = task["category"]
    in_tok = int(task["input_tokens"])
    out_tok = int(task["output_tokens"])
    is_reasoning = cat == TaskCategory.MULTI_STEP_REASONING

    return [
        WorkflowStep(
            step_id=f"{task['task_id']}-S1",
            name="intake_triage_and_guardrail",
            category=TaskCategory.CLASSIFICATION,
            prompt=f"Triage request, classify intent, and verify schema constraints: {task['prompt']}",
            input_tokens=max(220, int(in_tok * 0.35)),
            expected_output_tokens=max(60, int(out_tok * 0.25)),
        ),
        WorkflowStep(
            step_id=f"{task['task_id']}-S2",
            name="core_execution_step",
            category=cat,
            prompt=task["prompt"],
            input_tokens=in_tok,
            expected_output_tokens=out_tok,
            requires_strict_reasoning=is_reasoning,
        ),
        WorkflowStep(
            step_id=f"{task['task_id']}-S3",
            name="post_format_and_citation_check",
            category=TaskCategory.EXTRACTION,
            prompt=f"Format validated JSON payload and audit metadata for: {task['title']}",
            input_tokens=max(250, int(in_tok * 0.30)),
            expected_output_tokens=max(80, int(out_tok * 0.30)),
        ),
    ]


def evaluate_policy(
    policy: RoutingPolicy,
    preferred_provider: Optional[ProviderName] = None,
    seed_offset: int = 0,
) -> Dict[str, Any]:
    router = FinOpsRouter()
    task_records: List[Dict[str, Any]] = []
    latencies: List[float] = []
    qualities: List[float] = []
    total_cost = 0.0
    total_in_tokens = 0
    total_out_tokens = 0
    tier_counts: Dict[str, int] = {"lightweight": 0, "balanced": 0, "frontier": 0}
    provider_counts: Dict[str, int] = {}

    for idx, task in enumerate(ENTERPRISE_TASKS):
        steps = build_task_steps(task)
        req = RouteRequest(
            workflow_id=f"bench-{task['task_id']}",
            prompt=task["prompt"],
            category=task["category"],
            policy=policy,
            preferred_provider=preferred_provider,
            budget_cap_usd=0.50,
            max_tokens=32_000,
            simulated_429_rate=0.0,
            seed=1000 + seed_offset + idx,
            steps=steps,
        )
        resp = router.route_workflow(req)
        total_cost += resp.total_cost_usd
        total_in_tokens += resp.total_input_tokens
        total_out_tokens += resp.total_output_tokens
        latencies.append(resp.total_latency_ms)
        qualities.append(resp.avg_quality_score)

        for s in resp.steps:
            tier_counts[s.assigned_tier] = tier_counts.get(s.assigned_tier, 0) + 1
            provider_counts[s.provider] = provider_counts.get(s.provider, 0) + 1

        core_span = resp.steps[1] if len(resp.steps) > 1 else resp.steps[0]
        task_records.append(
            {
                "task_id": task["task_id"],
                "title": task["title"],
                "business_unit": task["business_unit"],
                "category": task["category"].value,
                "monthly_volume": task["monthly_volume"],
                "core_tier": core_span.assigned_tier,
                "core_model": core_span.model_id,
                "core_provider": core_span.provider,
                "complexity_score": core_span.complexity_score,
                "cost_usd": round(resp.total_cost_usd, 6),
                "latency_ms": round(resp.total_latency_ms, 2),
                "quality_score": round(resp.avg_quality_score, 4),
                "total_tokens": resp.total_input_tokens + resp.total_output_tokens,
            }
        )

    sorted_lat = sorted(latencies)
    return {
        "policy": policy.value,
        "preferred_provider": preferred_provider.value if preferred_provider else "multi_provider",
        "task_count": len(ENTERPRISE_TASKS),
        "total_steps": len(ENTERPRISE_TASKS) * 3,
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_per_workflow_usd": round(total_cost / len(ENTERPRISE_TASKS), 6),
        "cost_per_1k_workflows_usd": round((total_cost / len(ENTERPRISE_TASKS)) * 1000.0, 3),
        "avg_latency_ms": round(statistics.mean(latencies), 2),
        "p50_latency_ms": percentile(sorted_lat, 0.50),
        "p95_latency_ms": percentile(sorted_lat, 0.95),
        "avg_quality_score": round(statistics.mean(qualities), 4),
        "min_quality_score": round(min(qualities), 4),
        "total_input_tokens": total_in_tokens,
        "total_output_tokens": total_out_tokens,
        "tier_distribution": tier_counts,
        "provider_distribution": provider_counts,
        "tasks": task_records,
    }


def run_benchmark() -> Dict[str, Any]:
    assert len(ENTERPRISE_TASKS) == 50, f"Expected 50 tasks, got {len(ENTERPRISE_TASKS)}"

    frontier = evaluate_policy(RoutingPolicy.ALL_FRONTIER, seed_offset=100)
    tiered = evaluate_policy(RoutingPolicy.TIERED_FINOPS, seed_offset=200)
    lightweight = evaluate_policy(RoutingPolicy.LIGHTWEIGHT_ONLY, seed_offset=300)

    # Provider-specific Pareto runs (AWS Bedrock, Google Vertex AI, OpenAI)
    provider_matrix: List[Dict[str, Any]] = []
    for prov_idx, prov in enumerate(
        (ProviderName.AWS_BEDROCK, ProviderName.GOOGLE_VERTEX, ProviderName.OPENAI)
    ):
        prov_frontier = evaluate_policy(
            RoutingPolicy.ALL_FRONTIER, preferred_provider=prov, seed_offset=400 + prov_idx * 10
        )
        prov_tiered = evaluate_policy(
            RoutingPolicy.TIERED_FINOPS, preferred_provider=prov, seed_offset=500 + prov_idx * 10
        )
        cost_red = round(
            ((prov_frontier["total_cost_usd"] - prov_tiered["total_cost_usd"])
             / prov_frontier["total_cost_usd"]) * 100.0,
            2,
        )
        p95_red = round(
            ((prov_frontier["p95_latency_ms"] - prov_tiered["p95_latency_ms"])
             / prov_frontier["p95_latency_ms"]) * 100.0,
            2,
        )
        qual_delta = round(
            (prov_tiered["avg_quality_score"] - prov_frontier["avg_quality_score"]) * 100.0,
            2,
        )
        provider_matrix.append(
            {
                "provider": prov.value,
                "frontier_cost_per_1k_usd": prov_frontier["cost_per_1k_workflows_usd"],
                "tiered_cost_per_1k_usd": prov_tiered["cost_per_1k_workflows_usd"],
                "cost_reduction_pct": cost_red,
                "frontier_p95_latency_ms": prov_frontier["p95_latency_ms"],
                "tiered_p95_latency_ms": prov_tiered["p95_latency_ms"],
                "p95_latency_reduction_pct": p95_red,
                "frontier_quality_pct": round(prov_frontier["avg_quality_score"] * 100.0, 2),
                "tiered_quality_pct": round(prov_tiered["avg_quality_score"] * 100.0, 2),
                "quality_delta_pct": qual_delta,
            }
        )

    # Category-level breakdown comparing Frontier vs Tiered vs Lightweight
    category_breakdown: List[Dict[str, Any]] = []
    for cat in TaskCategory:
        f_tasks = [t for t in frontier["tasks"] if t["category"] == cat.value]
        t_tasks = [t for t in tiered["tasks"] if t["category"] == cat.value]
        l_tasks = [t for t in lightweight["tasks"] if t["category"] == cat.value]

        f_cost = sum(t["cost_usd"] for t in f_tasks)
        t_cost = sum(t["cost_usd"] for t in t_tasks)
        l_cost = sum(t["cost_usd"] for t in l_tasks)

        f_qual = statistics.mean(t["quality_score"] for t in f_tasks)
        t_qual = statistics.mean(t["quality_score"] for t in t_tasks)
        l_qual = statistics.mean(t["quality_score"] for t in l_tasks)

        f_p95 = percentile(sorted(t["latency_ms"] for t in f_tasks), 0.95)
        t_p95 = percentile(sorted(t["latency_ms"] for t in t_tasks), 0.95)
        l_p95 = percentile(sorted(t["latency_ms"] for t in l_tasks), 0.95)

        category_breakdown.append(
            {
                "category": cat.value,
                "task_count": len(t_tasks),
                "frontier_cost_usd": round(f_cost, 6),
                "tiered_cost_usd": round(t_cost, 6),
                "lightweight_cost_usd": round(l_cost, 6),
                "cost_reduction_pct": round(((f_cost - t_cost) / f_cost) * 100.0, 2),
                "frontier_quality_pct": round(f_qual * 100.0, 2),
                "tiered_quality_pct": round(t_qual * 100.0, 2),
                "lightweight_quality_pct": round(l_qual * 100.0, 2),
                "quality_delta_pct": round((t_qual - f_qual) * 100.0, 2),
                "frontier_p95_ms": f_p95,
                "tiered_p95_ms": t_p95,
                "lightweight_p95_ms": l_p95,
            }
        )

    # 429 burst failover stress test (50 burst requests at 65% 429 injection)
    stress_router = FinOpsRouter()
    failover_stress = stress_router.run_failover_stress_test(
        burst_requests=50, simulated_429_rate=0.65
    )

    blended_cost_reduction_pct = round(
        ((frontier["total_cost_usd"] - tiered["total_cost_usd"])
         / frontier["total_cost_usd"]) * 100.0,
        2,
    )
    blended_p95_reduction_pct = round(
        ((frontier["p95_latency_ms"] - tiered["p95_latency_ms"])
         / frontier["p95_latency_ms"]) * 100.0,
        2,
    )
    blended_quality_delta_pct = round(
        (tiered["avg_quality_score"] - frontier["avg_quality_score"]) * 100.0,
        2,
    )
    lightweight_cost_reduction_pct = round(
        ((frontier["total_cost_usd"] - lightweight["total_cost_usd"])
         / frontier["total_cost_usd"]) * 100.0,
        2,
    )
    lightweight_quality_delta_pct = round(
        (lightweight["avg_quality_score"] - frontier["avg_quality_score"]) * 100.0,
        2,
    )

    # Merge task-level frontier baseline into the 50 task table rows for UI workbench
    frontier_by_id = {t["task_id"]: t for t in frontier["tasks"]}
    lightweight_by_id = {t["task_id"]: t for t in lightweight["tasks"]}
    enriched_tasks: List[Dict[str, Any]] = []
    for t in tiered["tasks"]:
        f_ref = frontier_by_id[t["task_id"]]
        l_ref = lightweight_by_id[t["task_id"]]
        savings_pct = round(
            ((f_ref["cost_usd"] - t["cost_usd"]) / max(f_ref["cost_usd"], 1e-9)) * 100.0,
            1,
        )
        monthly_savings_usd = round(
            (f_ref["cost_usd"] - t["cost_usd"]) * t["monthly_volume"], 2
        )
        enriched_tasks.append(
            {
                **t,
                "frontier_cost_usd": f_ref["cost_usd"],
                "lightweight_cost_usd": l_ref["cost_usd"],
                "frontier_quality_score": f_ref["quality_score"],
                "lightweight_quality_score": l_ref["quality_score"],
                "frontier_latency_ms": f_ref["latency_ms"],
                "cost_savings_pct": savings_pct,
                "projected_monthly_savings_usd": monthly_savings_usd,
            }
        )

    total_projected_monthly_savings = round(
        sum(t["projected_monthly_savings_usd"] for t in enriched_tasks), 2
    )

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "benchmark_version": "1.0.0",
        "task_count": len(ENTERPRISE_TASKS),
        "total_steps_evaluated": len(ENTERPRISE_TASKS) * 3,
        "headline_metrics": {
            "blended_cost_reduction_pct": blended_cost_reduction_pct,
            "p95_latency_reduction_pct": blended_p95_reduction_pct,
            "quality_delta_pct": blended_quality_delta_pct,
            "tiered_avg_quality_pct": round(tiered["avg_quality_score"] * 100.0, 2),
            "frontier_avg_quality_pct": round(frontier["avg_quality_score"] * 100.0, 2),
            "lightweight_avg_quality_pct": round(lightweight["avg_quality_score"] * 100.0, 2),
            "failover_429_recovery_rate_pct": failover_stress["recovery_rate_pct"],
            "injected_429_events_recovered": failover_stress["injected_429_events"],
            "projected_enterprise_monthly_savings_usd": total_projected_monthly_savings,
        },
        "policies": {
            "all_frontier": {k: v for k, v in frontier.items() if k != "tasks"},
            "tiered_finops": {
                **{k: v for k, v in tiered.items() if k != "tasks"},
                "cost_reduction_vs_frontier_pct": blended_cost_reduction_pct,
                "p95_latency_reduction_vs_frontier_pct": blended_p95_reduction_pct,
                "quality_delta_vs_frontier_pct": blended_quality_delta_pct,
            },
            "lightweight_only": {
                **{k: v for k, v in lightweight.items() if k != "tasks"},
                "cost_reduction_vs_frontier_pct": lightweight_cost_reduction_pct,
                "p95_latency_reduction_vs_frontier_pct": round(
                    ((frontier["p95_latency_ms"] - lightweight["p95_latency_ms"])
                     / frontier["p95_latency_ms"]) * 100.0,
                    2,
                ),
                "quality_delta_vs_frontier_pct": lightweight_quality_delta_pct,
            },
        },
        "provider_comparison": provider_matrix,
        "category_breakdown": category_breakdown,
        "failover_stress_test": failover_stress,
        "tasks": enriched_tasks,
    }

    out_path = REPO_ROOT / "benchmarks" / "results.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    results = run_benchmark()
    hm = results["headline_metrics"]
    print("=== 50-Task Multi-Provider FinOps Benchmark Complete ===")
    print(f"Blended Cost Reduction:   -{hm['blended_cost_reduction_pct']}% vs All-Frontier")
    print(f"p95 Latency Reduction:    -{hm['p95_latency_reduction_pct']}% vs All-Frontier")
    print(
        f"Quality Delta:            {hm['quality_delta_pct']:+.2f}% "
        f"({hm['tiered_avg_quality_pct']}% vs {hm['frontier_avg_quality_pct']}%)"
    )
    print(
        f"429 Burst Failover:       {hm['failover_429_recovery_rate_pct']}% "
        f"({hm['injected_429_events_recovered']} 429s recovered)"
    )
    print(
        f"Projected Monthly Savings: ${hm['projected_enterprise_monthly_savings_usd']:,.2f}/mo"
    )
