#!/usr/bin/env python3
"""Generate benchmarks/tasks_50.jsonl: 50 realistic enterprise tasks with strict JSON Schemas
and deterministically verifiable ground-truth fields.

Breakdown:
  - 30 fast-tier tasks: 10 extract, 8 classify, 6 triage, 6 format
  - 20 complex flagship-tier tasks: 8 contract_review, 6 analyze, 6 synthesize
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import jsonschema

OUT_PATH = Path(__file__).resolve().parent / "tasks_50.jsonl"


def _obj_schema(properties: Dict[str, Any], required: List[str]) -> Dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": required,
    }


TASKS: List[Dict[str, Any]] = [
    # =========================================================================
    # 10 EXTRACT TASKS (Fast Tier -> us.amazon.nova-lite-v1:0)
    # =========================================================================
    {
        "task_id": "EXT-01",
        "title": "AP Invoice Line-Item Extraction",
        "business_unit": "Finance Ops",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 240_000,
        "prompt": (
            "Extract the structured invoice fields from the text below.\n\n"
            "INVOICE #INV-2026-8841 | Date: 2026-03-14 | Vendor: Northstar Cloud Systems LLC "
            "(Tax ID: 84-2910442) | PO Number: PO-77310 | Payment Terms: Net 45 | Currency: USD\n"
            "Line 1: Managed Kubernetes Cluster (3 months) — $18,500.00\n"
            "Line 2: Enterprise Support Tier — $4,250.00\n"
            "Subtotal: $22,750.00 | Tax: $0.00 | Total Due: $22,750.00"
        ),
        "output_schema": _obj_schema(
            {
                "invoice_number": {"type": "string"},
                "po_number": {"type": "string"},
                "vendor_tax_id": {"type": "string"},
                "currency": {"type": "string", "enum": ["USD", "EUR", "GBP"]},
                "net_terms_days": {"type": "integer"},
                "line_item_count": {"type": "integer"},
                "total_due": {"type": "number"},
            },
            ["invoice_number", "po_number", "vendor_tax_id", "currency", "net_terms_days", "line_item_count", "total_due"],
        ),
        "expected": {
            "invoice_number": "INV-2026-8841",
            "po_number": "PO-77310",
            "vendor_tax_id": "84-2910442",
            "currency": "USD",
            "net_terms_days": 45,
            "line_item_count": 2,
            "total_due": 22750.0,
        },
    },
    {
        "task_id": "EXT-02",
        "title": "MSA Renewal Metadata Extraction",
        "business_unit": "Legal & Procurement",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 45_000,
        "prompt": (
            "Extract contract renewal metadata from this MSA excerpt.\n\n"
            "Master Services Agreement MSA-4492 between Meridian Advisory Corp and Apex Data Inc. "
            "Initial term: 24 months starting 2026-01-01. Agreement auto-renews for 12-month periods "
            "unless either party provides written non-renewal notice at least 60 days prior to expiration. "
            "Aggregate liability cap is $500,000 USD. Termination for convenience is not permitted during the initial term."
        ),
        "output_schema": _obj_schema(
            {
                "agreement_id": {"type": "string"},
                "initial_term_months": {"type": "integer"},
                "auto_renew": {"type": "boolean"},
                "notice_window_days": {"type": "integer"},
                "liability_cap_usd": {"type": "number"},
                "termination_for_convenience": {"type": "boolean"},
            },
            ["agreement_id", "initial_term_months", "auto_renew", "notice_window_days", "liability_cap_usd", "termination_for_convenience"],
        ),
        "expected": {
            "agreement_id": "MSA-4492",
            "initial_term_months": 24,
            "auto_renew": True,
            "notice_window_days": 60,
            "liability_cap_usd": 500000.0,
            "termination_for_convenience": False,
        },
    },
    {
        "task_id": "EXT-03",
        "title": "KYC Beneficial Ownership Parsing",
        "business_unit": "Risk & Compliance",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 85_000,
        "prompt": (
            "Extract KYC registry ownership details.\n\n"
            "Entity: Cobalt Logistics Holdings Ltd | Registration #: UK-09412877 | Jurisdiction: GB | "
            "Incorporated: 2019-07-18. Shareholders: Elena Vance (52% equity), Marcus Reed (33% equity), "
            "Harbor Seed Fund (15% equity). Count beneficial owners holding strictly more than 25% equity."
        ),
        "output_schema": _obj_schema(
            {
                "registration_number": {"type": "string"},
                "jurisdiction": {"type": "string", "enum": ["US", "GB", "DE", "SG"]},
                "incorporation_date": {"type": "string"},
                "beneficial_owners_over_25_pct": {"type": "integer"},
                "majority_owner_pct": {"type": "number"},
            },
            ["registration_number", "jurisdiction", "incorporation_date", "beneficial_owners_over_25_pct", "majority_owner_pct"],
        ),
        "expected": {
            "registration_number": "UK-09412877",
            "jurisdiction": "GB",
            "incorporation_date": "2019-07-18",
            "beneficial_owners_over_25_pct": 2,
            "majority_owner_pct": 52.0,
        },
    },
    {
        "task_id": "EXT-04",
        "title": "SAP Purchase Order Extraction",
        "business_unit": "Supply Chain",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 310_000,
        "prompt": (
            "Extract purchase order fields for SAP ingestion.\n\n"
            "EDI-850 Order PO-992041 | Plant Code: US04 | Cost Center: CC-4100 | "
            "SKU: NVME-4TB-ENT | Quantity: 120 units | Unit Price: $310.00 | Delivery Date: 2026-05-01 | "
            "Expedited Freight: Yes."
        ),
        "output_schema": _obj_schema(
            {
                "po_number": {"type": "string"},
                "plant_code": {"type": "string"},
                "cost_center": {"type": "string"},
                "sku": {"type": "string"},
                "quantity": {"type": "integer"},
                "unit_price_usd": {"type": "number"},
                "expedited": {"type": "boolean"},
            },
            ["po_number", "plant_code", "cost_center", "sku", "quantity", "unit_price_usd", "expedited"],
        ),
        "expected": {
            "po_number": "PO-992041",
            "plant_code": "US04",
            "cost_center": "CC-4100",
            "sku": "NVME-4TB-ENT",
            "quantity": 120,
            "unit_price_usd": 310.0,
            "expedited": True,
        },
    },
    {
        "task_id": "EXT-05",
        "title": "SEC 10-K Debt Maturity Extraction",
        "business_unit": "Audit & Assurance",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 22_000,
        "prompt": (
            "Extract senior note terms from the 10-K footnote.\n\n"
            "Note 11 (Long-Term Debt): On 2024-06-15, the Company issued $750 million aggregate principal "
            "amount of 5.85% Senior Unsecured Notes due 2031-06-15. Interest is payable semi-annually. "
            "Maximum Consolidated Net Leverage Ratio covenant is 3.75x. Current reported ratio is 2.60x."
        ),
        "output_schema": _obj_schema(
            {
                "principal_millions_usd": {"type": "number"},
                "coupon_rate_pct": {"type": "number"},
                "maturity_year": {"type": "integer"},
                "max_leverage_covenant": {"type": "number"},
                "in_compliance": {"type": "boolean"},
            },
            ["principal_millions_usd", "coupon_rate_pct", "maturity_year", "max_leverage_covenant", "in_compliance"],
        ),
        "expected": {
            "principal_millions_usd": 750.0,
            "coupon_rate_pct": 5.85,
            "maturity_year": 2031,
            "max_leverage_covenant": 3.75,
            "in_compliance": True,
        },
    },
    {
        "task_id": "EXT-06",
        "title": "Pharmacovigilance Safety Intake Extraction",
        "business_unit": "Life Sciences",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 64_000,
        "prompt": (
            "Extract structured safety intake fields from this pharmacovigilance narrative.\n\n"
            "Case ID: PV-2026-3091 | Suspect Product: CardiaCalm 20mg | Daily Dose mg: 20 | "
            "Onset Date: 2026-02-11 | Primary Symptom: Orthostatic hypotension | Hospitalization Required: No | "
            "Reporter Causality Assessment: Probable."
        ),
        "output_schema": _obj_schema(
            {
                "case_id": {"type": "string"},
                "product_name": {"type": "string"},
                "daily_dose_mg": {"type": "integer"},
                "onset_date": {"type": "string"},
                "hospitalized": {"type": "boolean"},
                "causality": {"type": "string", "enum": ["Certain", "Probable", "Possible", "Unlikely"]},
            },
            ["case_id", "product_name", "daily_dose_mg", "onset_date", "hospitalized", "causality"],
        ),
        "expected": {
            "case_id": "PV-2026-3091",
            "product_name": "CardiaCalm 20mg",
            "daily_dose_mg": 20,
            "onset_date": "2026-02-11",
            "hospitalized": False,
            "causality": "Probable",
        },
    },
    {
        "task_id": "EXT-07",
        "title": "HR Offer Compensation Extraction (PII Redacted)",
        "business_unit": "Human Capital",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 55_000,
        "prompt": (
            "Extract non-PII compensation fields from this offer letter (do NOT include SSN or address).\n\n"
            "Candidate: [REDACTED] | SSN: 123-45-6789 | Requisition: REQ-8821 | Job Grade: L6 | "
            "Start Date: 2026-04-20 | Base Salary: $195,000 USD | Target Annual Bonus: 15% | Sign-On Equity: $60,000."
        ),
        "output_schema": _obj_schema(
            {
                "requisition_id": {"type": "string"},
                "job_grade": {"type": "string"},
                "start_date": {"type": "string"},
                "base_salary_usd": {"type": "number"},
                "bonus_target_pct": {"type": "number"},
                "pii_redacted": {"type": "boolean"},
            },
            ["requisition_id", "job_grade", "start_date", "base_salary_usd", "bonus_target_pct", "pii_redacted"],
        ),
        "expected": {
            "requisition_id": "REQ-8821",
            "job_grade": "L6",
            "start_date": "2026-04-20",
            "base_salary_usd": 195000.0,
            "bonus_target_pct": 15.0,
            "pii_redacted": True,
        },
    },
    {
        "task_id": "EXT-08",
        "title": "Insurance FNOL Claim Extraction",
        "business_unit": "Insurance Ops",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 190_000,
        "prompt": (
            "Extract FNOL claim intake fields from the call transcript.\n\n"
            "Caller: Policy number POL-6632018. My fleet van (VIN: 1FTBW2CM8KKA12904) was rear-ended "
            "at an intersection in Austin, TX on 2026-03-02. No injuries reported, airbags did not deploy, "
            "vehicle is drivable."
        ),
        "output_schema": _obj_schema(
            {
                "policy_number": {"type": "string"},
                "vin": {"type": "string"},
                "incident_date": {"type": "string"},
                "state_code": {"type": "string"},
                "injuries_reported": {"type": "boolean"},
                "drivable": {"type": "boolean"},
            },
            ["policy_number", "vin", "incident_date", "state_code", "injuries_reported", "drivable"],
        ),
        "expected": {
            "policy_number": "POL-6632018",
            "vin": "1FTBW2CM8KKA12904",
            "incident_date": "2026-03-02",
            "state_code": "TX",
            "injuries_reported": False,
            "drivable": True,
        },
    },
    {
        "task_id": "EXT-09",
        "title": "Supplier ESG Scope-3 Certificate Extraction",
        "business_unit": "Sustainability",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 38_000,
        "prompt": (
            "Extract verified emissions fields from this supplier ESG certificate.\n\n"
            "Certificate #ESG-2026-512 | Facility ISO Code: DE-MUC-02 | Auditor: TUV Rheinland | "
            "Verified Scope 3 Emissions: 14,820 tCO2e | Valid Until: 2027-06-30 | Assurance Level: Limited."
        ),
        "output_schema": _obj_schema(
            {
                "certificate_id": {"type": "string"},
                "facility_code": {"type": "string"},
                "verified_tco2e": {"type": "number"},
                "expiry_date": {"type": "string"},
                "assurance_level": {"type": "string", "enum": ["Limited", "Reasonable"]},
            },
            ["certificate_id", "facility_code", "verified_tco2e", "expiry_date", "assurance_level"],
        ),
        "expected": {
            "certificate_id": "ESG-2026-512",
            "facility_code": "DE-MUC-02",
            "verified_tco2e": 14820.0,
            "expiry_date": "2027-06-30",
            "assurance_level": "Limited",
        },
    },
    {
        "task_id": "EXT-10",
        "title": "SOC 2 Type II Exception Extraction",
        "business_unit": "Cyber Risk",
        "task_type": "extract",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 18_000,
        "prompt": (
            "Extract SOC 2 Type II audit exception metadata.\n\n"
            "Vendor: CloudLedger Inc | Report Period End: 2025-12-31 | Trust Criteria Tested: CC6.1, CC7.2, CC8.1 | "
            "Exceptions Noted: 1 (CC6.1 quarterly access review completed 9 days late for 2 contractors) | "
            "Opinion Type: Unqualified | Bridge Letter Provided: Yes."
        ),
        "output_schema": _obj_schema(
            {
                "vendor_name": {"type": "string"},
                "period_end": {"type": "string"},
                "exception_count": {"type": "integer"},
                "exception_criteria": {"type": "string"},
                "opinion_type": {"type": "string", "enum": ["Unqualified", "Qualified", "Adverse"]},
                "bridge_letter_provided": {"type": "boolean"},
            },
            ["vendor_name", "period_end", "exception_count", "exception_criteria", "opinion_type", "bridge_letter_provided"],
        ),
        "expected": {
            "vendor_name": "CloudLedger Inc",
            "period_end": "2025-12-31",
            "exception_count": 1,
            "exception_criteria": "CC6.1",
            "opinion_type": "Unqualified",
            "bridge_letter_provided": True,
        },
    },

    # =========================================================================
    # 8 CLASSIFY TASKS (Fast Tier -> us.amazon.nova-lite-v1:0)
    # =========================================================================
    {
        "task_id": "CLS-01",
        "title": "Corporate Expense GL-Account Classifier",
        "business_unit": "Finance Ops",
        "task_type": "classify",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 510_000,
        "prompt": (
            "Classify this corporate card expense into the correct GL bucket and tax deductibility.\n\n"
            "Merchant: AWS EMEA SARL | Amount: $1,420.50 | Memo: Production Bedrock API & CloudFront hosting for client portal."
        ),
        "output_schema": _obj_schema(
            {
                "gl_category": {"type": "string", "enum": ["CLOUD_INFRASTRUCTURE", "TRAVEL_LODGING", "CLIENT_MEALS", "SOFTWARE_SAAS", "OFFICE_SUPPLIES"]},
                "tax_deductible_pct": {"type": "integer", "enum": [0, 50, 100]},
                "requires_receipt_audit": {"type": "boolean"},
            },
            ["gl_category", "tax_deductible_pct", "requires_receipt_audit"],
        ),
        "expected": {
            "gl_category": "CLOUD_INFRASTRUCTURE",
            "tax_deductible_pct": 100,
            "requires_receipt_audit": True,
        },
    },
    {
        "task_id": "CLS-02",
        "title": "GDPR vs CCPA Privacy Request Classifier",
        "business_unit": "Privacy Office",
        "task_type": "classify",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 95_000,
        "prompt": (
            "Classify the statutory privacy regime and request right.\n\n"
            "Ticket #PRV-904: Resident of Munich, Germany requests permanent erasure of all personal account "
            "telemetry and marketing records under Article 17 right to be forgotten."
        ),
        "output_schema": _obj_schema(
            {
                "regime": {"type": "string", "enum": ["GDPR", "CCPA_CPRA", "HIPAA", "PIPEDA"]},
                "request_right": {"type": "string", "enum": ["ERASURE", "ACCESS", "OPT_OUT_SALE", "RECTIFICATION"]},
                "statutory_deadline_days": {"type": "integer", "enum": [30, 45, 60]},
            },
            ["regime", "request_right", "statutory_deadline_days"],
        ),
        "expected": {
            "regime": "GDPR",
            "request_right": "ERASURE",
            "statutory_deadline_days": 30,
        },
    },
    {
        "task_id": "CLS-03",
        "title": "Phishing & BEC Email Classifier",
        "business_unit": "Cyber Security",
        "task_type": "classify",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 380_000,
        "prompt": (
            "Classify this reported email for SOC triage.\n\n"
            "From: cfo-urgent@meridian-corp-pay.co (SPF=fail, DMARC=fail) | Subject: Urgent Wire Transfer Before 3PM\n"
            "Body: Hi, I am in a confidential board meeting. Please wire $84,500 immediately to our new acquisition escrow "
            "account below and reply once sent. Do not call me."
        ),
        "output_schema": _obj_schema(
            {
                "threat_class": {"type": "string", "enum": ["BENIGN", "CREDENTIAL_HARVEST", "BEC_WIRE_FRAUD", "MALWARE"]},
                "quarantine_immediately": {"type": "boolean"},
                "spf_dmarc_passed": {"type": "boolean"},
            },
            ["threat_class", "quarantine_immediately", "spf_dmarc_passed"],
        ),
        "expected": {
            "threat_class": "BEC_WIRE_FRAUD",
            "quarantine_immediately": True,
            "spf_dmarc_passed": False,
        },
    },
    {
        "task_id": "CLS-04",
        "title": "Cloud FinOps Spend Spike Classifier",
        "business_unit": "Cloud Platform",
        "task_type": "classify",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 210_000,
        "prompt": (
            "Classify this hourly AWS billing anomaly.\n\n"
            "Alert: Bedrock us-west-2 spend jumped from $14/hr to $640/hr at 02:00 UTC. "
            "Logs show agent workflow wf-reconcile-99 called claude-sonnet-4-6 14,200 times in 45 minutes "
            "with identical retry payload and no circuit-breaker or budget cap."
        ),
        "output_schema": _obj_schema(
            {
                "anomaly_type": {"type": "string", "enum": ["RUNAWAY_LLM_LOOP", "IDLE_GPU", "NAT_EGRESS", "EXPECTED_BATCH"]},
                "auto_kill_switch_recommended": {"type": "boolean"},
                "primary_service": {"type": "string", "enum": ["BEDROCK", "EC2", "VPC_NAT", "S3"]},
            },
            ["anomaly_type", "auto_kill_switch_recommended", "primary_service"],
        ),
        "expected": {
            "anomaly_type": "RUNAWAY_LLM_LOOP",
            "auto_kill_switch_recommended": True,
            "primary_service": "BEDROCK",
        },
    },
    {
        "task_id": "CLS-05",
        "title": "B2B Account Renewal Churn Classifier",
        "business_unit": "Commercial Ops",
        "task_type": "classify",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 140_000,
        "prompt": (
            "Classify account renewal health from CSM call notes.\n\n"
            "Account: Summit Health | ARR: $420K | Renewal in 45 days. Customer VP stated their active seats dropped 60%, "
            "they are running a competitive RFP with two rivals, and CFO froze renewal approval pending ROI proof."
        ),
        "output_schema": _obj_schema(
            {
                "renewal_segment": {"type": "string", "enum": ["HEALTHY", "EXPANSION", "PRICE_SENSITIVE", "HIGH_CHURN_RISK"]},
                "executive_sponsor_needed": {"type": "boolean"},
                "competitive_threat": {"type": "boolean"},
            },
            ["renewal_segment", "executive_sponsor_needed", "competitive_threat"],
        ),
        "expected": {
            "renewal_segment": "HIGH_CHURN_RISK",
            "executive_sponsor_needed": True,
            "competitive_threat": True,
        },
    },
    {
        "task_id": "CLS-06",
        "title": "M&A Virtual Data Room Document Classifier",
        "business_unit": "Strategy & M&A",
        "task_type": "classify",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 125_000,
        "prompt": (
            "Classify this uploaded VDR snippet into its due-diligence folder.\n\n"
            "Document Title: Patent Assignment & Exclusive License Schedule B — Lists 14 USPTO utility patents "
            "covering neural routing algorithms assigned from founders to TargetCo Inc., with zero encumbrances."
        ),
        "output_schema": _obj_schema(
            {
                "vdr_folder": {"type": "string", "enum": ["TAX", "IP", "EMPLOYMENT", "MATERIAL_CONTRACTS", "LITIGATION"]},
                "has_encumbrances": {"type": "boolean"},
                "patent_count": {"type": "integer"},
            },
            ["vdr_folder", "has_encumbrances", "patent_count"],
        ),
        "expected": {
            "vdr_folder": "IP",
            "has_encumbrances": False,
            "patent_count": 14,
        },
    },
    {
        "task_id": "CLS-07",
        "title": "Procurement Clause Deviation Classifier",
        "business_unit": "Legal & Procurement",
        "task_type": "classify",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 72_000,
        "prompt": (
            "Classify this vendor redline against our standard procurement playbook.\n\n"
            "Playbook Standard: Mutual 12-month fees liability cap; no consequential damages. "
            "Vendor Redline: Vendor proposes capping vendor liability at 1 month of fees while requiring Buyer "
            "to accept uncapped consequential and indirect damages."
        ),
        "output_schema": _obj_schema(
            {
                "review_disposition": {"type": "string", "enum": ["STANDARD_APPROVE", "PLAYBOOK_FALLBACK", "LEGAL_ESCALATION"]},
                "mutual_cap_preserved": {"type": "boolean"},
                "deviation_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH"]},
            },
            ["review_disposition", "mutual_cap_preserved", "deviation_severity"],
        ),
        "expected": {
            "review_disposition": "LEGAL_ESCALATION",
            "mutual_cap_preserved": False,
            "deviation_severity": "HIGH",
        },
    },
    {
        "task_id": "CLS-08",
        "title": "Earnings Transcript Margin Sentiment Classifier",
        "business_unit": "Strategy & M&A",
        "task_type": "classify",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 65_000,
        "prompt": (
            "Classify management commentary from this Q4 earnings call.\n\n"
            "CFO: 'Operating margins expanded 240 bps YoY to 28.4% driven by tiered AI inference routing that "
            "cut cloud LLM unit cost by 62%. We are raising full-year operating margin guidance by 100 bps.'"
        ),
        "output_schema": _obj_schema(
            {
                "margin_outlook": {"type": "string", "enum": ["POSITIVE", "NEUTRAL", "NEGATIVE"]},
                "guidance_direction": {"type": "string", "enum": ["RAISED", "MAINTAINED", "LOWERED"]},
                "mentions_ai_efficiency": {"type": "boolean"},
            },
            ["margin_outlook", "guidance_direction", "mentions_ai_efficiency"],
        ),
        "expected": {
            "margin_outlook": "POSITIVE",
            "guidance_direction": "RAISED",
            "mentions_ai_efficiency": True,
        },
    },

    # =========================================================================
    # 6 TRIAGE TASKS (Fast Tier -> us.amazon.nova-lite-v1:0)
    # =========================================================================
    {
        "task_id": "TRG-01",
        "title": "ServiceNow P1 Production Outage Triage",
        "business_unit": "IT Operations",
        "task_type": "triage",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 420_000,
        "prompt": (
            "Triage this ServiceNow alert into severity, resolver group, and paging action.\n\n"
            "Alert: Production payment checkout API in us-east-1 returning HTTP 503 for 100% of customer traffic "
            "since 14:02 UTC. Revenue impact estimated at $45,000/minute. Primary RDS writer failed over and is unresponsive."
        ),
        "output_schema": _obj_schema(
            {
                "severity": {"type": "string", "enum": ["P1", "P2", "P3", "P4"]},
                "resolver_group": {"type": "string", "enum": ["SRE_DATABASE", "DESKTOP_SUPPORT", "NETWORK_SEC", "BILLING_OPS"]},
                "page_oncall": {"type": "boolean"},
                "customer_impacting": {"type": "boolean"},
            },
            ["severity", "resolver_group", "page_oncall", "customer_impacting"],
        ),
        "expected": {
            "severity": "P1",
            "resolver_group": "SRE_DATABASE",
            "page_oncall": True,
            "customer_impacting": True,
        },
    },
    {
        "task_id": "TRG-02",
        "title": "Low-Priority Internal IT Request Triage",
        "business_unit": "IT Operations",
        "task_type": "triage",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 310_000,
        "prompt": (
            "Triage this internal IT helpdesk ticket.\n\n"
            "Ticket #INC-71882: Analyst requests Adobe Acrobat Pro license on corporate MacBook ahead of next month's "
            "client report cycle. No outage, single internal user."
        ),
        "output_schema": _obj_schema(
            {
                "severity": {"type": "string", "enum": ["P1", "P2", "P3", "P4"]},
                "resolver_group": {"type": "string", "enum": ["SRE_DATABASE", "DESKTOP_SUPPORT", "NETWORK_SEC", "BILLING_OPS"]},
                "page_oncall": {"type": "boolean"},
                "customer_impacting": {"type": "boolean"},
            },
            ["severity", "resolver_group", "page_oncall", "customer_impacting"],
        ),
        "expected": {
            "severity": "P4",
            "resolver_group": "DESKTOP_SUPPORT",
            "page_oncall": False,
            "customer_impacting": False,
        },
    },
    {
        "task_id": "TRG-03",
        "title": "Cloud IAM Privilege Escalation Triage",
        "business_unit": "Cyber Security",
        "task_type": "triage",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 150_000,
        "prompt": (
            "Triage this CloudTrail GuardDuty finding.\n\n"
            "Finding: IAM user svc-ci-deploy attached AdministratorAccess policy to a newly created access key "
            "from an unrecognized residential IP outside corporate VPN at 03:17 UTC."
        ),
        "output_schema": _obj_schema(
            {
                "severity": {"type": "string", "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]},
                "owning_team": {"type": "string", "enum": ["SOC_INCIDENT_RESPONSE", "FINOPS", "HR_OPS", "DATA_ENG"]},
                "revoke_credentials_now": {"type": "boolean"},
            },
            ["severity", "owning_team", "revoke_credentials_now"],
        ),
        "expected": {
            "severity": "CRITICAL",
            "owning_team": "SOC_INCIDENT_RESPONSE",
            "revoke_credentials_now": True,
        },
    },
    {
        "task_id": "TRG-04",
        "title": "Regulatory Circular Urgency Triage",
        "business_unit": "Risk & Compliance",
        "task_type": "triage",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 48_000,
        "prompt": (
            "Triage this regulatory bulletin for compliance routing.\n\n"
            "SEC Final Rule Update: Mandatory 4-business-day Form 8-K disclosure for material cybersecurity incidents "
            "is effective immediately for all accelerated filers. Affects Corporate Legal & CISO reporting workflows."
        ),
        "output_schema": _obj_schema(
            {
                "urgency": {"type": "string", "enum": ["IMMEDIATE", "QUARTERLY", "INFORMATIONAL"]},
                "primary_owner": {"type": "string", "enum": ["LEGAL_AND_CISO", "MARKETING", "FACILITIES", "SUPPLY_CHAIN"]},
                "disclosure_window_business_days": {"type": "integer"},
            },
            ["urgency", "primary_owner", "disclosure_window_business_days"],
        ),
        "expected": {
            "urgency": "IMMEDIATE",
            "primary_owner": "LEGAL_AND_CISO",
            "disclosure_window_business_days": 4,
        },
    },
    {
        "task_id": "TRG-05",
        "title": "LLM Gateway Rate-Limit Degradation Triage",
        "business_unit": "AI Platform",
        "task_type": "triage",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 195_000,
        "prompt": (
            "Triage this AI gateway health alert.\n\n"
            "Alert: Primary Bedrock us-west-2 endpoint hit 34% HTTP 429 rate over the last 60 seconds (42 calls). "
            "Circuit breaker opened automatically and traffic failed over to Vertex AI with 0 failed user requests."
        ),
        "output_schema": _obj_schema(
            {
                "severity": {"type": "string", "enum": ["P1", "P2", "P3", "P4"]},
                "failover_active": {"type": "boolean"},
                "user_errors_occurred": {"type": "boolean"},
                "action_queue": {"type": "string", "enum": ["AI_PLATFORM_QUOTA", "SECURITY_SOC", "PAYROLL"]},
            },
            ["severity", "failover_active", "user_errors_occurred", "action_queue"],
        ),
        "expected": {
            "severity": "P2",
            "failover_active": True,
            "user_errors_occurred": False,
            "action_queue": "AI_PLATFORM_QUOTA",
        },
    },
    {
        "task_id": "TRG-06",
        "title": "Nightly ETL Late-Data Triage",
        "business_unit": "Data Engineering",
        "task_type": "triage",
        "category": "classification",
        "expected_tier": "fast",
        "monthly_volume": 110_000,
        "prompt": (
            "Triage this Airflow data pipeline alert.\n\n"
            "DAG: finance_cur_parquet_daily failed task load_cur_partition because S3 billing export arrived 20 minutes late. "
            "Downstream executive dashboard refreshes at 08:00 UTC (3 hours remaining). Auto-retry succeeded on attempt 2."
        ),
        "output_schema": _obj_schema(
            {
                "severity": {"type": "string", "enum": ["P1", "P2", "P3", "P4"]},
                "sla_breached": {"type": "boolean"},
                "auto_recovered": {"type": "boolean"},
                "owning_team": {"type": "string", "enum": ["DATA_PLATFORM", "APP_SEC", "LEGAL"]},
            },
            ["severity", "sla_breached", "auto_recovered", "owning_team"],
        ),
        "expected": {
            "severity": "P3",
            "sla_breached": False,
            "auto_recovered": True,
            "owning_team": "DATA_PLATFORM",
        },
    },

    # =========================================================================
    # 6 FORMAT TASKS (Fast Tier -> us.amazon.nova-lite-v1:0)
    # =========================================================================
    {
        "task_id": "FMT-01",
        "title": "Vendor Onboarding Record Normalization",
        "business_unit": "Procurement Ops",
        "task_type": "format",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 130_000,
        "prompt": (
            "Normalize this unstructured vendor onboarding note into canonical JSON.\n\n"
            "Note: onboarded 'stratos analytics corp' on March 5, 2026 (2026-03-05). Country is United States (US), "
            "default payment currency USD, ACH enabled, risk tier is medium, annual spend cap $125,000."
        ),
        "output_schema": _obj_schema(
            {
                "vendor_name_upper": {"type": "string"},
                "onboard_date": {"type": "string"},
                "country_iso2": {"type": "string", "enum": ["US", "GB", "CA", "DE"]},
                "currency": {"type": "string", "enum": ["USD", "EUR", "GBP"]},
                "ach_enabled": {"type": "boolean"},
                "risk_tier": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH"]},
                "annual_cap_usd": {"type": "number"},
            },
            ["vendor_name_upper", "onboard_date", "country_iso2", "currency", "ach_enabled", "risk_tier", "annual_cap_usd"],
        ),
        "expected": {
            "vendor_name_upper": "STRATOS ANALYTICS CORP",
            "onboard_date": "2026-03-05",
            "country_iso2": "US",
            "currency": "USD",
            "ach_enabled": True,
            "risk_tier": "MEDIUM",
            "annual_cap_usd": 125000.0,
        },
    },
    {
        "task_id": "FMT-02",
        "title": "SLA Schedule Metadata Normalization",
        "business_unit": "Enterprise Tech",
        "task_type": "format",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 88_000,
        "prompt": (
            "Format the following SLA parameters into canonical monitoring config JSON.\n\n"
            "Service: finops-gateway-prod | Availability target: 99.95% | Max p95 latency: 1500 ms | "
            "Error budget window: 30 days | Maintenance excluded: false."
        ),
        "output_schema": _obj_schema(
            {
                "service_id": {"type": "string"},
                "availability_pct": {"type": "number"},
                "p95_latency_ms_max": {"type": "integer"},
                "window_days": {"type": "integer"},
                "exclude_maintenance": {"type": "boolean"},
            },
            ["service_id", "availability_pct", "p95_latency_ms_max", "window_days", "exclude_maintenance"],
        ),
        "expected": {
            "service_id": "finops-gateway-prod",
            "availability_pct": 99.95,
            "p95_latency_ms_max": 1500,
            "window_days": 30,
            "exclude_maintenance": False,
        },
    },
    {
        "task_id": "FMT-03",
        "title": "FinOps Chargeback Tag Normalization",
        "business_unit": "Cloud Platform",
        "task_type": "format",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 275_000,
        "prompt": (
            "Normalize this raw team chargeback note into strict FinOps tag JSON.\n\n"
            "Team: Tax AI Engineering | Environment: production -> prod | Cost Center: 7820 | "
            "Monthly Token Cap: $4,500 | Primary Cloud: aws | Hard Ceiling Mode: HTTP_402."
        ),
        "output_schema": _obj_schema(
            {
                "cost_center": {"type": "string"},
                "environment": {"type": "string", "enum": ["dev", "staging", "prod"]},
                "cloud": {"type": "string", "enum": ["aws", "gcp", "azure"]},
                "monthly_cap_usd": {"type": "number"},
                "enforcement_mode": {"type": "string", "enum": ["HTTP_402", "ALERT_ONLY"]},
            },
            ["cost_center", "environment", "cloud", "monthly_cap_usd", "enforcement_mode"],
        ),
        "expected": {
            "cost_center": "7820",
            "environment": "prod",
            "cloud": "aws",
            "monthly_cap_usd": 4500.0,
            "enforcement_mode": "HTTP_402",
        },
    },
    {
        "task_id": "FMT-04",
        "title": "Audit Finding Ticket Formatting",
        "business_unit": "Audit & Assurance",
        "task_type": "format",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 42_000,
        "prompt": (
            "Format this internal audit memo into a Jira remediation ticket JSON.\n\n"
            "Control ID: ITGC-CHG-04 | Finding: 3 emergency production deployments lacked post-change sign-off within 48 hours. "
            "Severity: High | Remediation Owner: Platform Release Eng | Due Date: 2026-06-15 | Repeat Finding: No."
        ),
        "output_schema": _obj_schema(
            {
                "control_id": {"type": "string"},
                "sample_exceptions": {"type": "integer"},
                "severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "due_date": {"type": "string"},
                "repeat_finding": {"type": "boolean"},
            },
            ["control_id", "sample_exceptions", "severity", "due_date", "repeat_finding"],
        ),
        "expected": {
            "control_id": "ITGC-CHG-04",
            "sample_exceptions": 3,
            "severity": "HIGH",
            "due_date": "2026-06-15",
            "repeat_finding": False,
        },
    },
    {
        "task_id": "FMT-05",
        "title": "Support Escalation Metadata Formatting",
        "business_unit": "Commercial Ops",
        "task_type": "format",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 160_000,
        "prompt": (
            "Format this customer escalation summary into canonical CRM JSON.\n\n"
            "Ticket: CS-40219 | Account Tier: Enterprise | Region: NA | ARR USD: 850000 | "
            "SLA Hours Remaining: 4 | Escalated to VP: true."
        ),
        "output_schema": _obj_schema(
            {
                "ticket_id": {"type": "string"},
                "account_tier": {"type": "string", "enum": ["SMB", "MID_MARKET", "ENTERPRISE"]},
                "region": {"type": "string", "enum": ["NA", "EMEA", "APAC"]},
                "arr_usd": {"type": "number"},
                "sla_hours_remaining": {"type": "integer"},
                "vp_escalated": {"type": "boolean"},
            },
            ["ticket_id", "account_tier", "region", "arr_usd", "sla_hours_remaining", "vp_escalated"],
        ),
        "expected": {
            "ticket_id": "CS-40219",
            "account_tier": "ENTERPRISE",
            "region": "NA",
            "arr_usd": 850000.0,
            "sla_hours_remaining": 4,
            "vp_escalated": True,
        },
    },
    {
        "task_id": "FMT-06",
        "title": "API Rate-Limit Policy Formatting",
        "business_unit": "AI Platform",
        "task_type": "format",
        "category": "extraction",
        "expected_tier": "fast",
        "monthly_volume": 90_000,
        "prompt": (
            "Format this gateway resilience specification into canonical circuit-breaker JSON.\n\n"
            "Provider: bedrock | Sliding window: 60 seconds | Min calls before tripping: 10 | "
            "Error rate threshold: 0.20 | Cooldown: 30 seconds | Failover target: vertex."
        ),
        "output_schema": _obj_schema(
            {
                "provider": {"type": "string", "enum": ["bedrock", "vertex", "openai"]},
                "window_seconds": {"type": "integer"},
                "min_calls": {"type": "integer"},
                "error_threshold": {"type": "number"},
                "cooldown_seconds": {"type": "integer"},
                "failover_target": {"type": "string", "enum": ["bedrock", "vertex", "openai"]},
            },
            ["provider", "window_seconds", "min_calls", "error_threshold", "cooldown_seconds", "failover_target"],
        ),
        "expected": {
            "provider": "bedrock",
            "window_seconds": 60,
            "min_calls": 10,
            "error_threshold": 0.2,
            "cooldown_seconds": 30,
            "failover_target": "vertex",
        },
    },

    # =========================================================================
    # 8 CONTRACT_REVIEW TASKS (Flagship Tier -> us.anthropic.claude-sonnet-4-6)
    # =========================================================================
    {
        "task_id": "CTR-01",
        "title": "MSA Payment Terms vs Late-Fee Clause Conflict",
        "business_unit": "Legal & Procurement",
        "task_type": "contract_review",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 24_000,
        "prompt": (
            "Review the multi-clause MSA excerpt below for cross-clause conflicts and compliance risk.\n\n"
            "Clause 4.1 (Invoicing): Client shall pay all undisputed invoices within sixty (60) calendar days of receipt (Net 60).\n"
            "Clause 4.3 (Disputed Charges): Client must notify Vendor of any billing dispute within 15 days of invoice date.\n"
            "Clause 7.2 (Late Interest & Suspension): Any invoice remaining unpaid thirty (30) days after invoice date accrues "
            "1.5% monthly interest and permits Vendor to suspend production API access upon 48 hours notice."
        ),
        "output_schema": _obj_schema(
            {
                "has_conflict": {"type": "boolean"},
                "conflict_type": {"type": "string", "enum": ["PAYMENT_TIMING", "LIABILITY_CAP", "DATA_RESIDENCY", "IP_OWNERSHIP", "TERMINATION", "NONE"]},
                "risk_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "conflicting_clauses": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "recommended_action": {"type": "string", "minLength": 10},
            },
            ["has_conflict", "conflict_type", "risk_severity", "conflicting_clauses", "recommended_action"],
        ),
        "expected": {
            "has_conflict": True,
            "conflict_type": "PAYMENT_TIMING",
            "risk_severity": "HIGH",
            "conflicting_clauses": ["4.1", "7.2"],
        },
    },
    {
        "task_id": "CTR-02",
        "title": "Liability Cap vs Uncapped Indemnity Carve-Out Conflict",
        "business_unit": "Legal & Procurement",
        "task_type": "contract_review",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 22_000,
        "prompt": (
            "Review the liability and indemnity clauses below for hidden financial exposure.\n\n"
            "Clause 9.1 (Aggregate Cap): Neither party's total cumulative liability under this Agreement shall exceed "
            "the fees paid in the preceding twelve (12) months ($300,000).\n"
            "Clause 11.4 (Broad Client Indemnity): Client shall indemnify Vendor without monetary limit for any third-party "
            "claim arising from Client's use of Vendor outputs, and Section 9.1 shall not apply to Section 11.4, "
            "whereas Vendor's IP indemnity under Section 11.1 remains strictly subject to Section 9.1."
        ),
        "output_schema": _obj_schema(
            {
                "has_conflict": {"type": "boolean"},
                "conflict_type": {"type": "string", "enum": ["PAYMENT_TIMING", "LIABILITY_CAP", "DATA_RESIDENCY", "IP_OWNERSHIP", "TERMINATION", "NONE"]},
                "risk_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "asymmetric_exposure": {"type": "boolean"},
                "conflicting_clauses": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "recommended_action": {"type": "string", "minLength": 10},
            },
            ["has_conflict", "conflict_type", "risk_severity", "asymmetric_exposure", "conflicting_clauses", "recommended_action"],
        ),
        "expected": {
            "has_conflict": True,
            "conflict_type": "LIABILITY_CAP",
            "risk_severity": "CRITICAL",
            "asymmetric_exposure": True,
            "conflicting_clauses": ["9.1", "11.4"],
        },
    },
    {
        "task_id": "CTR-03",
        "title": "EU Data Residency vs US Telemetry Subprocessor Conflict",
        "business_unit": "Privacy Office",
        "task_type": "contract_review",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 19_000,
        "prompt": (
            "Review the DPA clauses below for GDPR data residency contradictions.\n\n"
            "Clause 3.2 (Data Localization): All Customer Personal Data and LLM prompt logs shall be stored and processed "
            "exclusively within EU/EEA AWS regions (eu-central-1) with zero cross-border transfers.\n"
            "Clause 8.5 (Observability & Model Diagnostics): Vendor automatically streams full prompt/completion traces "
            "to its US-hosted telemetry subprocessor in Virginia (us-east-1) for 90-day quality diagnostics."
        ),
        "output_schema": _obj_schema(
            {
                "has_conflict": {"type": "boolean"},
                "conflict_type": {"type": "string", "enum": ["PAYMENT_TIMING", "LIABILITY_CAP", "DATA_RESIDENCY", "IP_OWNERSHIP", "TERMINATION", "NONE"]},
                "risk_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "gdpr_transfer_violation": {"type": "boolean"},
                "conflicting_clauses": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "recommended_action": {"type": "string", "minLength": 10},
            },
            ["has_conflict", "conflict_type", "risk_severity", "gdpr_transfer_violation", "conflicting_clauses", "recommended_action"],
        ),
        "expected": {
            "has_conflict": True,
            "conflict_type": "DATA_RESIDENCY",
            "risk_severity": "CRITICAL",
            "gdpr_transfer_violation": True,
            "conflicting_clauses": ["3.2", "8.5"],
        },
    },
    {
        "task_id": "CTR-04",
        "title": "Work-for-Hire IP Ownership vs Model Training Rights Conflict",
        "business_unit": "Legal & Procurement",
        "task_type": "contract_review",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 18_000,
        "prompt": (
            "Review these AI vendor IP clauses for ownership conflicts.\n\n"
            "Clause 6.1 (Deliverables & Outputs): Client owns all right, title, and interest in all Client Data, prompts, "
            "and AI-generated deliverables as works made for hire, and Vendor acquires no rights therein.\n"
            "Clause 14.3 (Service Improvement License): Notwithstanding Section 6.1, Client grants Vendor an irrevocable, "
            "perpetual, royalty-free worldwide license to retain and train commercial foundation models on all prompts and outputs."
        ),
        "output_schema": _obj_schema(
            {
                "has_conflict": {"type": "boolean"},
                "conflict_type": {"type": "string", "enum": ["PAYMENT_TIMING", "LIABILITY_CAP", "DATA_RESIDENCY", "IP_OWNERSHIP", "TERMINATION", "NONE"]},
                "risk_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "allows_model_training_on_client_data": {"type": "boolean"},
                "conflicting_clauses": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "recommended_action": {"type": "string", "minLength": 10},
            },
            ["has_conflict", "conflict_type", "risk_severity", "allows_model_training_on_client_data", "conflicting_clauses", "recommended_action"],
        ),
        "expected": {
            "has_conflict": True,
            "conflict_type": "IP_OWNERSHIP",
            "risk_severity": "CRITICAL",
            "allows_model_training_on_client_data": True,
            "conflicting_clauses": ["6.1", "14.3"],
        },
    },
    {
        "task_id": "CTR-05",
        "title": "Auto-Renewal Lock-In vs Termination for Convenience Conflict",
        "business_unit": "Legal & Procurement",
        "task_type": "contract_review",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 20_000,
        "prompt": (
            "Review the term and termination clauses below.\n\n"
            "Clause 2.2 (Renewal): This Agreement automatically renews for successive 36-month terms unless Client gives "
            "non-renewal notice at least 120 days prior to the end of the current term.\n"
            "Clause 12.1 (Convenience Termination): Client may terminate this Agreement for convenience at any time upon "
            "30 days written notice, provided Client pays 100% of all remaining fees for the full 36-month renewal term upon termination."
        ),
        "output_schema": _obj_schema(
            {
                "has_conflict": {"type": "boolean"},
                "conflict_type": {"type": "string", "enum": ["PAYMENT_TIMING", "LIABILITY_CAP", "DATA_RESIDENCY", "IP_OWNERSHIP", "TERMINATION", "NONE"]},
                "risk_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "has_acceleration_penalty": {"type": "boolean"},
                "conflicting_clauses": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "recommended_action": {"type": "string", "minLength": 10},
            },
            ["has_conflict", "conflict_type", "risk_severity", "has_acceleration_penalty", "conflicting_clauses", "recommended_action"],
        ),
        "expected": {
            "has_conflict": True,
            "conflict_type": "TERMINATION",
            "risk_severity": "HIGH",
            "has_acceleration_penalty": True,
            "conflicting_clauses": ["2.2", "12.1"],
        },
    },
    {
        "task_id": "CTR-06",
        "title": "Clean Balanced Enterprise MSA (Negative Control)",
        "business_unit": "Legal & Procurement",
        "task_type": "contract_review",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 25_000,
        "prompt": (
            "Review this standard MSA excerpt to determine whether any material cross-clause conflict exists.\n\n"
            "Clause 4.1 (Payment): Client pays undisputed invoices Net 45. Late interest of 1.0% per month applies only to "
            "undisputed amounts unpaid more than 15 days past the Net 45 due date (i.e., day 60).\n"
            "Clause 9.1 (Mutual Cap): Each party's aggregate liability is capped at 12 months of fees paid, with mutual "
            "carve-outs limited strictly to willful misconduct and third-party IP infringement indemnity.\n"
            "Clause 12.1 (Termination): Either party may terminate for uncured material breach after 30 days written notice."
        ),
        "output_schema": _obj_schema(
            {
                "has_conflict": {"type": "boolean"},
                "conflict_type": {"type": "string", "enum": ["PAYMENT_TIMING", "LIABILITY_CAP", "DATA_RESIDENCY", "IP_OWNERSHIP", "TERMINATION", "NONE"]},
                "risk_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "recommended_action": {"type": "string", "minLength": 10},
            },
            ["has_conflict", "conflict_type", "risk_severity", "recommended_action"],
        ),
        "expected": {
            "has_conflict": False,
            "conflict_type": "NONE",
            "risk_severity": "LOW",
        },
    },
    {
        "task_id": "CTR-07",
        "title": "Security Breach Notification SLA vs Statutory Requirement",
        "business_unit": "Cyber Risk",
        "task_type": "contract_review",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 17_000,
        "prompt": (
            "Review this vendor Security Addendum against Buyer's regulatory disclosure obligations.\n\n"
            "Buyer Obligation (Clause 1.2): Buyer is a GDPR controller and SEC filer requiring vendor breach notice "
            "within 24 hours so Buyer can meet 72-hour EU regulator and 4-day SEC Form 8-K timelines.\n"
            "Vendor Clause 5.4 (Incident Notice): Vendor will notify Buyer of a confirmed Security Incident within "
            "ten (10) business days after Vendor completes its full root-cause forensic investigation."
        ),
        "output_schema": _obj_schema(
            {
                "has_conflict": {"type": "boolean"},
                "conflict_type": {"type": "string", "enum": ["BREACH_NOTICE_SLA", "PAYMENT_TIMING", "IP_OWNERSHIP", "NONE"]},
                "risk_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "meets_gdpr_72h_window": {"type": "boolean"},
                "conflicting_clauses": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "recommended_action": {"type": "string", "minLength": 10},
            },
            ["has_conflict", "conflict_type", "risk_severity", "meets_gdpr_72h_window", "conflicting_clauses", "recommended_action"],
        ),
        "expected": {
            "has_conflict": True,
            "conflict_type": "BREACH_NOTICE_SLA",
            "risk_severity": "CRITICAL",
            "meets_gdpr_72h_window": False,
            "conflicting_clauses": ["1.2", "5.4"],
        },
    },
    {
        "task_id": "CTR-08",
        "title": "Price Escalation Cap vs Uncapped Pass-Through Fees Conflict",
        "business_unit": "Finance Ops",
        "task_type": "contract_review",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 16_000,
        "prompt": (
            "Review these commercial pricing clauses for renewal budget risk.\n\n"
            "Clause 5.1 (Annual Uplift Cap): Renewal subscription fees shall not increase by more than 4% per annum.\n"
            "Clause 5.5 (AI Compute Surcharge): Vendor may adjust its 'AI Token Infrastructure Surcharge' (currently 45% "
            "of total monthly fees) at any time on 15 days notice without limit, and such surcharges are excluded from Section 5.1."
        ),
        "output_schema": _obj_schema(
            {
                "has_conflict": {"type": "boolean"},
                "conflict_type": {"type": "string", "enum": ["PRICING_CAP_BYPASS", "PAYMENT_TIMING", "IP_OWNERSHIP", "NONE"]},
                "risk_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "budget_predictability_protected": {"type": "boolean"},
                "conflicting_clauses": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "recommended_action": {"type": "string", "minLength": 10},
            },
            ["has_conflict", "conflict_type", "risk_severity", "budget_predictability_protected", "conflicting_clauses", "recommended_action"],
        ),
        "expected": {
            "has_conflict": True,
            "conflict_type": "PRICING_CAP_BYPASS",
            "risk_severity": "HIGH",
            "budget_predictability_protected": False,
            "conflicting_clauses": ["5.1", "5.5"],
        },
    },

    # =========================================================================
    # 6 ANALYZE TASKS (Flagship Tier -> us.anthropic.claude-sonnet-4-6)
    # =========================================================================
    {
        "task_id": "ANL-01",
        "title": "SOX ITGC Segregation-of-Duties Root-Cause Analysis",
        "business_unit": "Audit & Assurance",
        "task_type": "analyze",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 16_000,
        "prompt": (
            "Analyze the SOX ITGC audit evidence below and determine the control deficiency rating.\n\n"
            "Evidence A (GitHub PR #4821): Developer J. Park authored a billing calculation patch on 2026-02-10 and merged "
            "it directly to main using admin bypass without peer review.\n"
            "Evidence B (CI/CD Log): Same user J. Park approved and deployed release v4.12 to production ERP ledger 18 minutes later.\n"
            "Evidence C (Compensating Control): Quarterly revenue reconciliation caught a $1.8M overstatement (materiality threshold: $1.0M) "
            "only after Q1 preliminary close."
        ),
        "output_schema": _obj_schema(
            {
                "sod_violated": {"type": "boolean"},
                "deficiency_classification": {"type": "string", "enum": ["NO_DEFICIENCY", "CONTROL_DEFICIENCY", "SIGNIFICANT_DEFICIENCY", "MATERIAL_WEAKNESS"]},
                "exceeds_materiality": {"type": "boolean"},
                "root_cause_control": {"type": "string", "enum": ["CHANGE_MANAGEMENT_SOD", "BACKUP_RECOVERY", "PHYSICAL_SECURITY"]},
                "remediation_summary": {"type": "string", "minLength": 15},
            },
            ["sod_violated", "deficiency_classification", "exceeds_materiality", "root_cause_control", "remediation_summary"],
        ),
        "expected": {
            "sod_violated": True,
            "deficiency_classification": "MATERIAL_WEAKNESS",
            "exceeds_materiality": True,
            "root_cause_control": "CHANGE_MANAGEMENT_SOD",
        },
    },
    {
        "task_id": "ANL-02",
        "title": "HIPAA Multi-Hop PHI Blast-Radius Analysis",
        "business_unit": "Life Sciences",
        "task_type": "analyze",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 15_000,
        "prompt": (
            "Trace the multi-hop data lineage below to determine HIPAA breach notification obligations.\n\n"
            "Hop 1: EHR export job wrote 1,240 patient discharge notes containing unredacted MRN, DOB, and diagnoses to S3 bucket phi-raw.\n"
            "Hop 2: RAG indexer embedded those notes and stored raw chunk text in a shared OpenSearch index accessible to 18 marketing analysts.\n"
            "Hop 3: Access logs confirm 2 unauthorized analysts queried and downloaded 620 patient records before the index was locked."
        ),
        "output_schema": _obj_schema(
            {
                "phi_exposed": {"type": "boolean"},
                "affected_individuals_gte_500": {"type": "boolean"},
                "hhs_media_notice_required": {"type": "boolean"},
                "affected_record_count": {"type": "integer"},
                "containment_priority": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
            },
            ["phi_exposed", "affected_individuals_gte_500", "hhs_media_notice_required", "affected_record_count", "containment_priority"],
        ),
        "expected": {
            "phi_exposed": True,
            "affected_individuals_gte_500": True,
            "hhs_media_notice_required": True,
            "affected_record_count": 620,
            "containment_priority": "CRITICAL",
        },
    },
    {
        "task_id": "ANL-03",
        "title": "Basel III Liquidity Coverage Ratio Stress Analysis",
        "business_unit": "Financial Services",
        "task_type": "analyze",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 13_000,
        "prompt": (
            "Compute the stressed Basel III Liquidity Coverage Ratio (LCR = HQLA / Net Cash Outflows * 100) and check compliance (>= 100%).\n\n"
            "Level 1 HQLA (0% haircut): $420M cash & Treasuries.\n"
            "Level 2A HQLA (15% haircut): $200M agency MBS -> post-haircut value = $170M.\n"
            "Total Eligible HQLA = $420M + $170M = $590M.\n"
            "30-Day Stressed Gross Cash Outflows: $800M. Stressed Cash Inflows: $160M. Net Cash Outflows = $800M - $160M = $640M."
        ),
        "output_schema": _obj_schema(
            {
                "eligible_hqla_millions": {"type": "number"},
                "net_outflows_millions": {"type": "number"},
                "lcr_pct": {"type": "number"},
                "basel_compliant": {"type": "boolean"},
                "shortfall_millions": {"type": "number"},
            },
            ["eligible_hqla_millions", "net_outflows_millions", "lcr_pct", "basel_compliant", "shortfall_millions"],
        ),
        "expected": {
            "eligible_hqla_millions": 590.0,
            "net_outflows_millions": 640.0,
            "lcr_pct": 92.19,
            "basel_compliant": False,
            "shortfall_millions": 50.0,
        },
    },
    {
        "task_id": "ANL-04",
        "title": "FinOps Tiered LLM Unit-Economics Analysis",
        "business_unit": "AI Platform",
        "task_type": "analyze",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 28_000,
        "prompt": (
            "Analyze monthly LLM spend under All-Flagship vs Tiered Routing for 1,000,000 monthly requests.\n\n"
            "Workload mix: 700,000 simple extraction tasks + 300,000 complex reasoning tasks.\n"
            "Per-request cost on Flagship model: $0.010.\n"
            "Per-request cost on Fast model: $0.0005.\n"
            "Under Tiered Routing, 5% of the 700,000 fast tasks (35,000 tasks) fail schema validation and escalate once to Flagship "
            "(paying both Fast + Flagship for those 35,000 tasks). All 300,000 complex tasks go directly to Flagship.\n"
            "Compute: all_flagship_monthly_usd, tiered_monthly_usd, monthly_savings_usd, savings_pct (rounded to 1 decimal)."
        ),
        "output_schema": _obj_schema(
            {
                "all_flagship_monthly_usd": {"type": "number"},
                "tiered_monthly_usd": {"type": "number"},
                "monthly_savings_usd": {"type": "number"},
                "savings_pct": {"type": "number"},
                "escalated_task_count": {"type": "integer"},
            },
            ["all_flagship_monthly_usd", "tiered_monthly_usd", "monthly_savings_usd", "savings_pct", "escalated_task_count"],
        ),
        "expected": {
            "all_flagship_monthly_usd": 10000.0,
            "tiered_monthly_usd": 3700.0,
            "monthly_savings_usd": 6300.0,
            "savings_pct": 63.0,
            "escalated_task_count": 35000,
        },
    },
    {
        "task_id": "ANL-05",
        "title": "OECD Pillar Two Effective Tax Rate Top-Up Analysis",
        "business_unit": "Tax Transformation",
        "task_type": "analyze",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 14_000,
        "prompt": (
            "Analyze whether Subsidiary IE-Tech triggers an OECD Pillar Two Global Minimum Tax (15% ETR) top-up tax.\n\n"
            "Group Global Revenue: EUR 1.2B (exceeds EUR 750M threshold).\n"
            "Subsidiary IE-Tech GloBE Income: EUR 80M. Covered Taxes Paid: EUR 8.8M (ETR = 11.0%).\n"
            "Substance-Based Income Exclusion (SBIE): EUR 10M. Excess Profit = EUR 80M - EUR 10M = EUR 70M.\n"
            "Top-Up Tax Rate = 15.0% - 11.0% = 4.0%. Compute top_up_tax_millions_eur."
        ),
        "output_schema": _obj_schema(
            {
                "in_pillar_two_scope": {"type": "boolean"},
                "jurisdiction_etr_pct": {"type": "number"},
                "top_up_rate_pct": {"type": "number"},
                "top_up_tax_millions_eur": {"type": "number"},
            },
            ["in_pillar_two_scope", "jurisdiction_etr_pct", "top_up_rate_pct", "top_up_tax_millions_eur"],
        ),
        "expected": {
            "in_pillar_two_scope": True,
            "jurisdiction_etr_pct": 11.0,
            "top_up_rate_pct": 4.0,
            "top_up_tax_millions_eur": 2.8,
        },
    },
    {
        "task_id": "ANL-06",
        "title": "Sliding-Window Circuit Breaker Trip Analysis",
        "business_unit": "AI Platform",
        "task_type": "analyze",
        "category": "multi_step_reasoning",
        "expected_tier": "flagship",
        "monthly_volume": 24_000,
        "prompt": (
            "Evaluate the circuit breaker telemetry below using policy: window=60s, min_calls=10, error_threshold>20%, cooldown=30s, failover chain bedrock -> vertex -> openai.\n\n"
            "Provider bedrock (last 60s): 20 calls, 6 HTTP 429 errors (error rate 30%).\n"
            "Provider vertex (last 60s): 12 calls, 1 HTTP 503 error (error rate 8.3%).\n"
            "Provider openai (last 60s): 8 calls, 4 HTTP 429 errors (error rate 50%, but below min_calls=10).\n"
            "Determine each provider's resulting breaker state (CLOSED or OPEN) and which provider should handle the next request."
        ),
        "output_schema": _obj_schema(
            {
                "bedrock_state": {"type": "string", "enum": ["CLOSED", "OPEN"]},
                "vertex_state": {"type": "string", "enum": ["CLOSED", "OPEN"]},
                "openai_state": {"type": "string", "enum": ["CLOSED", "OPEN"]},
                "next_active_provider": {"type": "string", "enum": ["bedrock", "vertex", "openai"]},
            },
            ["bedrock_state", "vertex_state", "openai_state", "next_active_provider"],
        ),
        "expected": {
            "bedrock_state": "OPEN",
            "vertex_state": "CLOSED",
            "openai_state": "CLOSED",
            "next_active_provider": "vertex",
        },
    },

    # =========================================================================
    # 6 SYNTHESIZE TASKS (Flagship Tier -> us.anthropic.claude-sonnet-4-6)
    # =========================================================================
    {
        "task_id": "SYN-01",
        "title": "ASC 606 Multi-Element Revenue Recognition Synthesis",
        "business_unit": "Audit & Assurance",
        "task_type": "synthesize",
        "category": "rag_synthesis",
        "expected_tier": "flagship",
        "monthly_volume": 42_000,
        "prompt": (
            "Synthesize the contract facts and ASC 606 guidance below.\n\n"
            "Contract: Enterprise AI platform deal totaling $600,000 for 12 months: (1) SaaS platform subscription "
            "(standalone selling price $480,000) delivered ratably over 12 months; (2) One-time custom data connector "
            "implementation (SSP $120,000) that is distinct and completed on Day 1.\n"
            "Guidance: Under ASC 606, distinct performance obligations recognize revenue when/as control transfers. "
            "Determine how many distinct performance obligations exist, how much revenue is recognized upfront on Day 1, "
            "and how much is deferred and recognized ratably over 12 months."
        ),
        "output_schema": _obj_schema(
            {
                "distinct_obligations": {"type": "integer"},
                "upfront_day1_revenue_usd": {"type": "number"},
                "deferred_ratable_revenue_usd": {"type": "number"},
                "monthly_ratable_revenue_usd": {"type": "number"},
                "standard_cited": {"type": "string"},
            },
            ["distinct_obligations", "upfront_day1_revenue_usd", "deferred_ratable_revenue_usd", "monthly_ratable_revenue_usd", "standard_cited"],
        ),
        "expected": {
            "distinct_obligations": 2,
            "upfront_day1_revenue_usd": 120000.0,
            "deferred_ratable_revenue_usd": 480000.0,
            "monthly_ratable_revenue_usd": 40000.0,
            "standard_cited": "ASC 606",
        },
    },
    {
        "task_id": "SYN-02",
        "title": "Zero-Trust AI Gateway Architecture Synthesis",
        "business_unit": "Cyber Risk",
        "task_type": "synthesize",
        "category": "rag_synthesis",
        "expected_tier": "flagship",
        "monthly_volume": 55_000,
        "prompt": (
            "Synthesize the three internal security standards below to evaluate a proposed AI workflow.\n\n"
            "Standard SEC-101: Workloads handling PII must invoke LLMs only via private VPC endpoints (AWS Bedrock PrivateLink) "
            "with zero-data-retention enabled.\n"
            "Standard FIN-204: All autonomous workflows must enforce an atomic pre-call USD ceiling returning HTTP 402 when exhausted.\n"
            "Standard OBS-309: All LLM calls must emit trace IDs and token/cost spans to Langfuse/OTel without logging raw SSNs.\n"
            "Proposed Workflow: Processes customer SSNs over public OpenAI endpoint, uses post-hoc email billing alerts, and logs raw prompts."
        ),
        "output_schema": _obj_schema(
            {
                "approved_for_production": {"type": "boolean"},
                "violated_standards_count": {"type": "integer"},
                "violated_standard_ids": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "mandatory_http_budget_code": {"type": "integer"},
            },
            ["approved_for_production", "violated_standards_count", "violated_standard_ids", "mandatory_http_budget_code"],
        ),
        "expected": {
            "approved_for_production": False,
            "violated_standards_count": 3,
            "violated_standard_ids": ["SEC-101", "FIN-204", "OBS-309"],
            "mandatory_http_budget_code": 402,
        },
    },
    {
        "task_id": "SYN-03",
        "title": "M&A Dual-ERP Cutover Risk Synthesis",
        "business_unit": "Strategy & M&A",
        "task_type": "synthesize",
        "category": "rag_synthesis",
        "expected_tier": "flagship",
        "monthly_volume": 12_000,
        "prompt": (
            "Synthesize the post-merger integration constraints below to recommend cutover strategy.\n\n"
            "Fact 1: Transition Services Agreement (TSA) expires in 90 days with a $1.5M/month extension penalty.\n"
            "Fact 2: Acquired company runs NetSuite across 3 subsidiaries; parent runs SAP S/4HANA.\n"
            "Fact 3: Big-bang SAP migration requires 7 months minimum; phased CDC ledger bridge into SAP takes 60 days "
            "and lets parent exit the TSA on time while completing full SAP migration in Phase 2."
        ),
        "output_schema": _obj_schema(
            {
                "recommended_strategy": {"type": "string", "enum": ["PHASED_CDC_BRIDGE", "BIG_BANG_SAP", "EXTEND_TSA"]},
                "avoids_tsa_penalty": {"type": "boolean"},
                "tsa_expiry_days": {"type": "integer"},
                "monthly_penalty_millions_usd": {"type": "number"},
            },
            ["recommended_strategy", "avoids_tsa_penalty", "tsa_expiry_days", "monthly_penalty_millions_usd"],
        ),
        "expected": {
            "recommended_strategy": "PHASED_CDC_BRIDGE",
            "avoids_tsa_penalty": True,
            "tsa_expiry_days": 90,
            "monthly_penalty_millions_usd": 1.5,
        },
    },
    {
        "task_id": "SYN-04",
        "title": "Multi-State SaaS Sales Tax Nexus Synthesis",
        "business_unit": "Tax Transformation",
        "task_type": "synthesize",
        "category": "rag_synthesis",
        "expected_tier": "flagship",
        "monthly_volume": 68_000,
        "prompt": (
            "Synthesize state economic nexus rules and company sales data below.\n\n"
            "Rule TX: Economic nexus triggered at $500,000 annual Texas sales; SaaS is 80% taxable.\n"
            "Rule NY: Economic nexus triggered at $500,000 AND 100 transactions in New York; SaaS is 100% taxable.\n"
            "Rule CA: Economic nexus triggered at $500,000 California sales; pure remote SaaS without tangible media is exempt (0% taxable).\n"
            "Company 2025 Sales: TX = $620,000 (40 txns), NY = $540,000 (115 txns), CA = $900,000 (200 txns).\n"
            "Determine which states require SaaS sales tax collection (taxable_nexus_states) and count them."
        ),
        "output_schema": _obj_schema(
            {
                "tx_collect_tax": {"type": "boolean"},
                "ny_collect_tax": {"type": "boolean"},
                "ca_collect_tax": {"type": "boolean"},
                "taxable_nexus_state_count": {"type": "integer"},
            },
            ["tx_collect_tax", "ny_collect_tax", "ca_collect_tax", "taxable_nexus_state_count"],
        ),
        "expected": {
            "tx_collect_tax": True,
            "ny_collect_tax": True,
            "ca_collect_tax": False,
            "taxable_nexus_state_count": 2,
        },
    },
    {
        "task_id": "SYN-05",
        "title": "Supply-Chain Tariff Landed-Cost Synthesis",
        "business_unit": "Supply Chain",
        "task_type": "synthesize",
        "category": "rag_synthesis",
        "expected_tier": "flagship",
        "monthly_volume": 36_000,
        "prompt": (
            "Synthesize supplier quotes and tariff rates to choose the lowest landed-cost sourcing option.\n\n"
            "Option A (Supplier CN): Unit FOB $100, Freight $8/unit, Import Tariff 25% of FOB ($25/unit) -> Total = $133/unit.\n"
            "Option B (Supplier MX): Unit FOB $114, Freight $6/unit, USMCA Tariff 0% ($0/unit) -> Total = $120/unit.\n"
            "Option C (Supplier VN): Unit FOB $105, Freight $10/unit, Import Tariff 10% of FOB ($10.50/unit) -> Total = $125.50/unit.\n"
            "Annual Volume: 100,000 units. Identify the lowest landed-cost option and annual savings vs Option A."
        ),
        "output_schema": _obj_schema(
            {
                "best_option": {"type": "string", "enum": ["OPTION_A_CN", "OPTION_B_MX", "OPTION_C_VN"]},
                "best_unit_landed_cost_usd": {"type": "number"},
                "annual_savings_vs_option_a_usd": {"type": "number"},
            },
            ["best_option", "best_unit_landed_cost_usd", "annual_savings_vs_option_a_usd"],
        ),
        "expected": {
            "best_option": "OPTION_B_MX",
            "best_unit_landed_cost_usd": 120.0,
            "annual_savings_vs_option_a_usd": 1300000.0,
        },
    },
    {
        "task_id": "SYN-06",
        "title": "Enterprise AI Agent Governance & HITL Synthesis",
        "business_unit": "AI Transformation",
        "task_type": "synthesize",
        "category": "rag_synthesis",
        "expected_tier": "flagship",
        "monthly_volume": 29_000,
        "prompt": (
            "Synthesize the governance tier rules below for an autonomous AP wire-payment agent.\n\n"
            "Policy Rule 1: Read-only extraction/triage agents with spend < $0.05/workflow are Tier-1 Autonomous (no human approval).\n"
            "Policy Rule 2: Agents drafting external client documents are Tier-2 Human-in-the-Loop (HITL review before send).\n"
            "Policy Rule 3: Agents initiating financial disbursements > $10,000 are Tier-3 Dual-Approval Required and require immutable audit logging.\n"
            "Proposed Agent: Initiates vendor ACH wire transfers up to $75,000 automatically."
        ),
        "output_schema": _obj_schema(
            {
                "governance_tier": {"type": "string", "enum": ["TIER_1_AUTONOMOUS", "TIER_2_HITL", "TIER_3_DUAL_APPROVAL"]},
                "autonomous_execution_allowed": {"type": "boolean"},
                "immutable_audit_required": {"type": "boolean"},
            },
            ["governance_tier", "autonomous_execution_allowed", "immutable_audit_required"],
        ),
        "expected": {
            "governance_tier": "TIER_3_DUAL_APPROVAL",
            "autonomous_execution_allowed": False,
            "immutable_audit_required": True,
        },
    },
]


def main() -> None:
    assert len(TASKS) == 50, f"Expected 50 tasks, got {len(TASKS)}"
    fast = [t for t in TASKS if t["expected_tier"] == "fast"]
    flagship = [t for t in TASKS if t["expected_tier"] == "flagship"]
    assert len(fast) == 30, f"Expected 30 fast tasks, got {len(fast)}"
    assert len(flagship) == 20, f"Expected 20 flagship tasks, got {len(flagship)}"

    # Verify every schema is valid Draft-7 JSON Schema and every expected dict validates
    # (adding placeholder recommended_action/remediation_summary for non-exact prose fields)
    for t in TASKS:
        jsonschema.Draft7Validator.check_schema(t["output_schema"])
        sample = dict(t["expected"])
        for req_k in t["output_schema"].get("required", []):
            if req_k not in sample:
                sample[req_k] = "Sample detailed recommendation exceeding minimum length."
        jsonschema.validate(instance=sample, schema=t["output_schema"])

    with OUT_PATH.open("w", encoding="utf-8") as fh:
        for t in TASKS:
            fh.write(json.dumps(t, ensure_ascii=False) + "\n")

    print(f"Wrote {len(TASKS)} verified tasks ({len(fast)} fast, {len(flagship)} flagship) to {OUT_PATH}")


if __name__ == "__main__":
    main()
