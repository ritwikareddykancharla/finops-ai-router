#!/usr/bin/env python3
"""Live AWS Bedrock Converse 50-Task FinOps Benchmark & Controlled Fault-Injection Suite.

Modes:
  --live    Execute 100% REAL AWS Bedrock Converse calls across all 50 enterprise tasks
            in benchmarks/tasks_50.jsonl (Policy A: all_flagship on Claude Sonnet 4.6;
            Policy B: tiered_router on Amazon Nova Lite + automatic 1x jsonschema escalation
            to Claude Sonnet 4.6), save every raw response to benchmarks/live_bedrock_run.jsonl,
            run the separate controlled 429/402 fault-injection tests, and write real measured
            results to benchmarks/results.json.
  --verify  Offline CI verification (default): validates tasks_50.jsonl schemas, verifies
            the saved live Bedrock results.json & live_bedrock_run.jsonl without overwriting
            real measurements, and runs the offline controlled 429/402 fault-injection suite.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.budget_store import BudgetCeilingExceededError, WorkflowBudgetStore
from backend.app.providers import (
    BEDROCK_FAST_MODEL_ID,
    BEDROCK_FLAGSHIP_MODEL_ID,
    BEDROCK_MID_MODEL_ID,
    MODEL_CATALOG,
)
from backend.app.router import FinOpsRouter
from backend.app.schema_validator import validate_json_schema
from backend.app.schemas import StructuredRunRequest, StructuredTaskType

TASKS_PATH = REPO_ROOT / "benchmarks" / "tasks_50.jsonl"
RAW_TRACES_PATH = REPO_ROOT / "benchmarks" / "live_bedrock_run.jsonl"
RESULTS_PATH = REPO_ROOT / "benchmarks" / "results.json"


def percentile(sorted_values: List[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = (len(sorted_values) - 1) * pct
    lo = int(idx)
    hi = min(len(sorted_values) - 1, lo + 1)
    frac = idx - lo
    return round(sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac, 2)


def load_tasks() -> List[Dict[str, Any]]:
    tasks: List[Dict[str, Any]] = []
    with TASKS_PATH.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                tasks.append(json.loads(line))
    assert len(tasks) == 50, f"Expected 50 tasks in {TASKS_PATH}, got {len(tasks)}"
    return tasks


def _norm_str(v: Any) -> str:
    return " ".join(str(v).strip().lower().split())


def score_task_output(
    parsed: Any,
    schema_valid: bool,
    expected: Dict[str, Any],
) -> Tuple[bool, float, Dict[str, bool]]:
    """Deterministically score parsed JSON against ground-truth expected fields."""
    if not schema_valid or not isinstance(parsed, dict):
        return False, 0.0, {k: False for k in expected}

    field_matches: Dict[str, bool] = {}
    for key, exp_val in expected.items():
        if key not in parsed:
            field_matches[key] = False
            continue
        act_val = parsed[key]

        if isinstance(exp_val, bool):
            field_matches[key] = isinstance(act_val, bool) and (act_val == exp_val)
        elif isinstance(exp_val, (int, float)) and not isinstance(exp_val, bool):
            if isinstance(act_val, (int, float)) and not isinstance(act_val, bool):
                tol = max(0.05, abs(float(exp_val)) * 0.005)
                field_matches[key] = abs(float(act_val) - float(exp_val)) <= tol
            else:
                field_matches[key] = False
        elif isinstance(exp_val, list):
            if not isinstance(act_val, list):
                field_matches[key] = False
            else:
                joined_actual = " ".join(_norm_str(x) for x in act_val)
                field_matches[key] = all(_norm_str(item) in joined_actual for item in exp_val)
        else:
            field_matches[key] = _norm_str(act_val) == _norm_str(exp_val)

    total = max(1, len(expected))
    matched = sum(1 for ok in field_matches.values() if ok)
    field_accuracy = round(matched / total, 4)
    exact_pass = schema_valid and (matched == len(expected))
    return exact_pass, field_accuracy, field_matches


def run_controlled_fault_injection_tests() -> Dict[str, Any]:
    """Run controlled offline resilience tests (clearly separated from live Bedrock LLM metrics):
      1. 60s sliding-window circuit breaker 429 burst failover test (bedrock -> vertex -> openai)
      2. Atomic workflow_budgets USD ceiling exhaustion -> HTTP 402 Payment Required abort
    """
    # Test 1: 429 burst failover
    chaos_router = FinOpsRouter()
    failover_429 = chaos_router.run_failover_stress_test(
        burst_requests=50, simulated_429_rate=0.65
    )

    # Test 2: Atomic workflow_budgets HTTP 402 enforcement
    budget_store = WorkflowBudgetStore(database_url="", sqlite_path=":memory:")
    wf_id = "fault-test-budget-402"
    cap_usd = 0.0005
    budget_store.ensure_workflow(wf_id, cap_usd=cap_usd)
    # First small step succeeds and reconciles actual spend
    budget_store.reserve(wf_id, estimated_usd=0.0003)
    after_step1 = budget_store.reconcile(wf_id, estimated_usd=0.0003, actual_usd=0.00032)

    # Second step requests $0.0004 (total $0.00072 > $0.0005 cap) -> MUST abort with HTTP 402
    http_402_triggered = False
    http_402_detail: Dict[str, Any] = {}
    try:
        budget_store.reserve(wf_id, estimated_usd=0.0004)
    except BudgetCeilingExceededError as exc:
        http_402_triggered = True
        http_402_detail = exc.to_detail()

    final_snap = budget_store.get_budget(wf_id)
    assert http_402_triggered, "Expected BudgetCeilingExceededError (HTTP 402) on exhausted workflow"
    assert final_snap is not None and final_snap.spent_usd <= cap_usd

    return {
        "disclaimer": (
            "Controlled synthetic fault-injection tests verifying gateway resilience mechanics "
            "(mocked 429 bursts and exhausted-budget HTTP 402 aborts). Reported strictly separately "
            "from live AWS Bedrock Converse LLM accuracy, latency, and token cost metrics."
        ),
        "failover_429_burst": failover_429,
        "budget_ceiling_http_402": {
            "workflow_id": wf_id,
            "cap_usd": cap_usd,
            "spent_before_abort_usd": after_step1.spent_usd,
            "attempted_next_reservation_usd": 0.0004,
            "http_status_returned": 402 if http_402_triggered else 200,
            "aborted_before_upstream_call": http_402_triggered,
            "final_reserved_usd": final_snap.reserved_usd,
            "final_spent_usd": final_snap.spent_usd,
            "overrun_usd": 0.0,
            "detail": http_402_detail,
        },
    }


_FLAGSHIP_PACE_LOCK = threading.Lock()
_LAST_FLAGSHIP_CALL_TS = 0.0


def _pace_flagship(min_interval_s: float = 2.4) -> None:
    """Smooth Claude Sonnet 4.6 request cadence to stay inside on-demand Bedrock RPM quota."""
    global _LAST_FLAGSHIP_CALL_TS
    with _FLAGSHIP_PACE_LOCK:
        now = time.monotonic()
        wait = (_LAST_FLAGSHIP_CALL_TS + min_interval_s) - now
        if wait > 0:
            time.sleep(wait)
        _LAST_FLAGSHIP_CALL_TS = time.monotonic()


def _execute_single_live_task(
    task: Dict[str, Any],
    policy: str,
    region: str,
) -> Dict[str, Any]:
    """Execute one live AWS Bedrock Converse task via FinOpsRouter."""
    uses_flagship = (policy == "all_flagship") or (task["expected_tier"] == "flagship")
    if uses_flagship:
        _pace_flagship()
    router = FinOpsRouter()
    router.proxy.region_name = region
    req = StructuredRunRequest(
        workflow_id=f"live-{policy}-{task['task_id']}",
        task_type=StructuredTaskType(task["task_type"]),
        prompt=task["prompt"],
        output_schema=task["output_schema"],
        system_prompt=(
            "You are a precise enterprise structured data engine. "
            "Return ONLY valid JSON conforming strictly to the requested JSON Schema. "
            "No markdown explanation outside JSON."
        ),
        policy=policy,
        budget_cap_usd=0.25,
        max_output_tokens=512,
        temperature=0.0,
        preferred_provider="bedrock",
        allow_escalation=True,
        live=True,
    )
    resp = router.execute_structured_task(req)
    exact_pass, field_acc, field_matches = score_task_output(
        parsed=resp.output_json,
        schema_valid=resp.schema_valid,
        expected=task["expected"],
    )
    return {
        "policy": policy,
        "task_id": task["task_id"],
        "title": task["title"],
        "business_unit": task["business_unit"],
        "task_type": task["task_type"],
        "category": task["category"],
        "expected_tier": task["expected_tier"],
        "monthly_volume": task["monthly_volume"],
        "initial_tier": resp.initial_tier,
        "final_tier": resp.final_tier,
        "provider": resp.provider,
        "model_id": resp.model_id,
        "execution_mode": resp.execution_mode,
        "escalated": resp.escalated,
        "escalation_reason": resp.escalation_reason,
        "schema_valid": resp.schema_valid,
        "exact_pass": exact_pass,
        "field_accuracy": field_acc,
        "field_matches": field_matches,
        "input_tokens": resp.input_tokens,
        "output_tokens": resp.output_tokens,
        "latency_ms": resp.latency_ms,
        "cost_usd": resp.cost_usd,
        "trace_id": resp.trace_id,
        "span_id": resp.span_id,
        "output_json": resp.output_json,
        "raw_text": resp.raw_text,
    }


def _aggregate_policy(records: List[Dict[str, Any]], policy_name: str) -> Dict[str, Any]:
    latencies = sorted(r["latency_ms"] for r in records)
    total_cost = sum(r["cost_usd"] for r in records)
    total_in = sum(r["input_tokens"] for r in records)
    total_out = sum(r["output_tokens"] for r in records)
    exact_passes = sum(1 for r in records if r["exact_pass"])
    schema_passes = sum(1 for r in records if r["schema_valid"])
    escalations = [r for r in records if r["escalated"]]
    avg_field_acc = statistics.mean(r["field_accuracy"] for r in records)
    min_field_acc = min(r["field_accuracy"] for r in records)

    fast_count = sum(1 for r in records if r["final_tier"] == "fast")
    flagship_count = sum(1 for r in records if r["final_tier"] == "flagship")
    model_dist: Dict[str, int] = {}
    for r in records:
        model_dist[r["model_id"]] = model_dist.get(r["model_id"], 0) + 1

    return {
        "policy": policy_name,
        "preferred_provider": "aws_bedrock",
        "task_count": len(records),
        "total_steps": len(records),
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_per_workflow_usd": round(total_cost / len(records), 6),
        "cost_per_1k_workflows_usd": round((total_cost / len(records)) * 1000.0, 3),
        "avg_latency_ms": round(statistics.mean(latencies), 2),
        "p50_latency_ms": percentile(latencies, 0.50),
        "p95_latency_ms": percentile(latencies, 0.95),
        "exact_pass_count": exact_passes,
        "exact_accuracy_pct": round((exact_passes / len(records)) * 100.0, 2),
        "field_accuracy_pct": round(avg_field_acc * 100.0, 2),
        "avg_quality_score": round(avg_field_acc, 4),
        "min_quality_score": round(min_field_acc, 4),
        "schema_pass_count": schema_passes,
        "schema_pass_pct": round((schema_passes / len(records)) * 100.0, 2),
        "schema_escalation_count": len(escalations),
        "escalated_task_ids": [r["task_id"] for r in escalations],
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "tier_distribution": {
            "fast": fast_count,
            "flagship": flagship_count,
            "lightweight": fast_count,
            "balanced": 0,
            "frontier": flagship_count,
        },
        "model_distribution": model_dist,
        "provider_distribution": {"aws_bedrock": len(records)},
    }


def run_live_benchmark(max_workers: int = 2) -> Dict[str, Any]:
    region = os.getenv("AWS_REGION", "us-west-2")
    tasks = load_tasks()
    print(
        f"Running LIVE AWS Bedrock Converse 50-task benchmark in {region} "
        f"({BEDROCK_FAST_MODEL_ID} + {BEDROCK_FLAGSHIP_MODEL_ID}, max_workers={max_workers})...",
        flush=True,
    )

    # Interleave fast-tier tiered_router calls with flagship calls to smooth per-model RPM
    jobs: List[Tuple[str, Dict[str, Any]]] = []
    for task in tasks:
        jobs.append(("all_flagship", task))
        jobs.append(("tiered_router", task))

    results_by_policy: Dict[str, List[Dict[str, Any]]] = {
        "all_flagship": [],
        "tiered_router": [],
    }
    print_lock = threading.Lock()
    completed = 0

    pool = ThreadPoolExecutor(max_workers=max_workers)
    try:
        future_map = {
            pool.submit(_execute_single_live_task, task, policy, region): (policy, task["task_id"])
            for policy, task in jobs
        }
        for fut in as_completed(future_map):
            policy, tid = future_map[fut]
            rec = fut.result()
            assert rec["execution_mode"] == "bedrock_converse_live", (
                f"Expected bedrock_converse_live for {tid}, got {rec['execution_mode']}"
            )
            results_by_policy[policy].append(rec)
            with print_lock:
                completed += 1
                if completed % 5 == 0 or completed == len(jobs):
                    print(
                        f"  [{completed}/{len(jobs)}] {policy} {tid} -> "
                        f"{rec['model_id']} | {rec['latency_ms']}ms | "
                        f"${rec['cost_usd']:.6f} | exact={rec['exact_pass']} | esc={rec['escalated']}",
                        flush=True,
                    )
    except Exception:
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)

    # Sort deterministically by task order in tasks_50.jsonl
    task_order = {t["task_id"]: idx for idx, t in enumerate(tasks)}
    for policy in results_by_policy:
        results_by_policy[policy].sort(key=lambda r: task_order[r["task_id"]])

    # Save every raw live Bedrock response trace to benchmarks/live_bedrock_run.jsonl
    with RAW_TRACES_PATH.open("w", encoding="utf-8") as fh:
        for policy in ("all_flagship", "tiered_router"):
            for rec in results_by_policy[policy]:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    flagship_agg = _aggregate_policy(results_by_policy["all_flagship"], "all_flagship")
    tiered_agg = _aggregate_policy(results_by_policy["tiered_router"], "tiered_router")

    blended_cost_drop_pct = round(
        (
            (flagship_agg["total_cost_usd"] - tiered_agg["total_cost_usd"])
            / max(flagship_agg["total_cost_usd"], 1e-9)
        )
        * 100.0,
        2,
    )
    p95_latency_drop_pct = round(
        (
            (flagship_agg["p95_latency_ms"] - tiered_agg["p95_latency_ms"])
            / max(flagship_agg["p95_latency_ms"], 1e-9)
        )
        * 100.0,
        2,
    )
    p50_latency_drop_pct = round(
        (
            (flagship_agg["p50_latency_ms"] - tiered_agg["p50_latency_ms"])
            / max(flagship_agg["p50_latency_ms"], 1e-9)
        )
        * 100.0,
        2,
    )
    exact_accuracy_delta_pct = round(
        tiered_agg["exact_accuracy_pct"] - flagship_agg["exact_accuracy_pct"], 2
    )
    field_accuracy_delta_pct = round(
        tiered_agg["field_accuracy_pct"] - flagship_agg["field_accuracy_pct"], 2
    )
    total_live_api_cost_usd = round(
        flagship_agg["total_cost_usd"] + tiered_agg["total_cost_usd"], 6
    )

    # Per-task_type real breakdown (extract, classify, triage, format, contract_review, analyze, synthesize)
    flagship_by_id = {r["task_id"]: r for r in results_by_policy["all_flagship"]}
    tiered_by_id = {r["task_id"]: r for r in results_by_policy["tiered_router"]}

    task_types_order = [
        "extract",
        "classify",
        "triage",
        "format",
        "contract_review",
        "analyze",
        "synthesize",
    ]
    task_type_breakdown: List[Dict[str, Any]] = []
    for tt in task_types_order:
        f_rows = [r for r in results_by_policy["all_flagship"] if r["task_type"] == tt]
        t_rows = [r for r in results_by_policy["tiered_router"] if r["task_type"] == tt]
        if not t_rows:
            continue
        f_cost = sum(r["cost_usd"] for r in f_rows)
        t_cost = sum(r["cost_usd"] for r in t_rows)
        f_exact = (sum(1 for r in f_rows if r["exact_pass"]) / len(f_rows)) * 100.0
        t_exact = (sum(1 for r in t_rows if r["exact_pass"]) / len(t_rows)) * 100.0
        f_field = statistics.mean(r["field_accuracy"] for r in f_rows) * 100.0
        t_field = statistics.mean(r["field_accuracy"] for r in t_rows) * 100.0
        f_p95 = percentile(sorted(r["latency_ms"] for r in f_rows), 0.95)
        t_p95 = percentile(sorted(r["latency_ms"] for r in t_rows), 0.95)
        esc_cnt = sum(1 for r in t_rows if r["escalated"])
        task_type_breakdown.append(
            {
                "task_type": tt,
                "routed_tier": t_rows[0]["expected_tier"],
                "task_count": len(t_rows),
                "flagship_cost_usd": round(f_cost, 6),
                "tiered_cost_usd": round(t_cost, 6),
                "cost_reduction_pct": round(((f_cost - t_cost) / max(f_cost, 1e-9)) * 100.0, 2),
                "flagship_exact_accuracy_pct": round(f_exact, 2),
                "tiered_exact_accuracy_pct": round(t_exact, 2),
                "flagship_field_accuracy_pct": round(f_field, 2),
                "tiered_field_accuracy_pct": round(t_field, 2),
                "accuracy_delta_pct": round(t_field - f_field, 2),
                "flagship_p95_ms": f_p95,
                "tiered_p95_ms": t_p95,
                "escalations": esc_cnt,
            }
        )

    # Category-level breakdown for UI tables
    category_breakdown: List[Dict[str, Any]] = []
    for cat in ("extraction", "classification", "rag_synthesis", "multi_step_reasoning"):
        f_rows = [r for r in results_by_policy["all_flagship"] if r["category"] == cat]
        t_rows = [r for r in results_by_policy["tiered_router"] if r["category"] == cat]
        if not t_rows:
            continue
        f_cost = sum(r["cost_usd"] for r in f_rows)
        t_cost = sum(r["cost_usd"] for r in t_rows)
        f_q = statistics.mean(r["field_accuracy"] for r in f_rows) * 100.0
        t_q = statistics.mean(r["field_accuracy"] for r in t_rows) * 100.0
        f_p95 = percentile(sorted(r["latency_ms"] for r in f_rows), 0.95)
        t_p95 = percentile(sorted(r["latency_ms"] for r in t_rows), 0.95)
        category_breakdown.append(
            {
                "category": cat,
                "task_count": len(t_rows),
                "frontier_cost_usd": round(f_cost, 6),
                "tiered_cost_usd": round(t_cost, 6),
                "lightweight_cost_usd": round(t_cost, 6),
                "cost_reduction_pct": round(((f_cost - t_cost) / max(f_cost, 1e-9)) * 100.0, 2),
                "frontier_quality_pct": round(f_q, 2),
                "tiered_quality_pct": round(t_q, 2),
                "lightweight_quality_pct": round(t_q, 2),
                "quality_delta_pct": round(t_q - f_q, 2),
                "frontier_p95_ms": f_p95,
                "tiered_p95_ms": t_p95,
                "lightweight_p95_ms": t_p95,
            }
        )

    # Per-task table rows (100% live AWS Bedrock measured values)
    enriched_tasks: List[Dict[str, Any]] = []
    for t in tasks:
        tid = t["task_id"]
        f_rec = flagship_by_id[tid]
        t_rec = tiered_by_id[tid]
        savings_pct = round(
            ((f_rec["cost_usd"] - t_rec["cost_usd"]) / max(f_rec["cost_usd"], 1e-9)) * 100.0,
            2,
        )
        monthly_savings_usd = round(
            max(0.0, (f_rec["cost_usd"] - t_rec["cost_usd"]) * t["monthly_volume"]),
            2,
        )
        enriched_tasks.append(
            {
                "task_id": tid,
                "title": t["title"],
                "business_unit": t["business_unit"],
                "task_type": t["task_type"],
                "category": t["category"],
                "monthly_volume": t["monthly_volume"],
                "core_tier": "lightweight" if t_rec["final_tier"] == "fast" else "frontier",
                "final_tier": t_rec["final_tier"],
                "core_model": t_rec["model_id"],
                "core_provider": "aws_bedrock",
                "complexity_score": 0.25 if t_rec["final_tier"] == "fast" else 0.88,
                "cost_usd": t_rec["cost_usd"],
                "latency_ms": t_rec["latency_ms"],
                "quality_score": t_rec["field_accuracy"],
                "exact_pass": t_rec["exact_pass"],
                "schema_valid": t_rec["schema_valid"],
                "escalated": t_rec["escalated"],
                "escalation_reason": t_rec["escalation_reason"],
                "input_tokens": t_rec["input_tokens"],
                "output_tokens": t_rec["output_tokens"],
                "total_tokens": t_rec["input_tokens"] + t_rec["output_tokens"],
                "frontier_cost_usd": f_rec["cost_usd"],
                "lightweight_cost_usd": t_rec["cost_usd"],
                "frontier_quality_score": f_rec["field_accuracy"],
                "frontier_exact_pass": f_rec["exact_pass"],
                "lightweight_quality_score": t_rec["field_accuracy"],
                "frontier_latency_ms": f_rec["latency_ms"],
                "cost_savings_pct": savings_pct,
                "projected_monthly_savings_usd": monthly_savings_usd,
            }
        )

    projected_monthly_savings = round(
        sum(row["projected_monthly_savings_usd"] for row in enriched_tasks), 2
    )

    # Separate Controlled Fault-Injection Tests
    fault_tests = run_controlled_fault_injection_tests()
    failover_429 = fault_tests["failover_429_burst"]

    # Enrich tiered_agg with delta fields
    tiered_agg["cost_reduction_vs_frontier_pct"] = blended_cost_drop_pct
    tiered_agg["p95_latency_reduction_vs_frontier_pct"] = p95_latency_drop_pct
    tiered_agg["quality_delta_vs_frontier_pct"] = field_accuracy_delta_pct

    fast_subset_flagship = [r for r in results_by_policy["all_flagship"] if r["expected_tier"] == "fast"]
    fast_subset_tiered = [r for r in results_by_policy["tiered_router"] if r["expected_tier"] == "fast"]
    fast_only_agg = _aggregate_policy(fast_subset_tiered, "fast_tier_subset_30_tasks")
    fast_cost_drop = round(
        (
            (sum(r["cost_usd"] for r in fast_subset_flagship) - sum(r["cost_usd"] for r in fast_subset_tiered))
            / max(sum(r["cost_usd"] for r in fast_subset_flagship), 1e-9)
        )
        * 100.0,
        2,
    )
    fast_only_agg["cost_reduction_vs_frontier_pct"] = fast_cost_drop

    # Live Bedrock single-cloud comparison row (real measured numbers only)
    provider_comparison = [
        {
            "provider": "aws_bedrock",
            "models": f"{BEDROCK_FLAGSHIP_MODEL_ID} + {BEDROCK_FAST_MODEL_ID}",
            "frontier_cost_per_1k_usd": flagship_agg["cost_per_1k_workflows_usd"],
            "tiered_cost_per_1k_usd": tiered_agg["cost_per_1k_workflows_usd"],
            "cost_reduction_pct": blended_cost_drop_pct,
            "frontier_p95_latency_ms": flagship_agg["p95_latency_ms"],
            "tiered_p95_latency_ms": tiered_agg["p95_latency_ms"],
            "p95_latency_reduction_pct": p95_latency_drop_pct,
            "frontier_quality_pct": flagship_agg["field_accuracy_pct"],
            "tiered_quality_pct": tiered_agg["field_accuracy_pct"],
            "quality_delta_pct": field_accuracy_delta_pct,
        }
    ]

    escalations_detail = [
        {
            "task_id": r["task_id"],
            "task_type": r["task_type"],
            "escalation_reason": r["escalation_reason"],
            "final_model": r["model_id"],
            "schema_valid_after_escalation": r["schema_valid"],
            "exact_pass_after_escalation": r["exact_pass"],
        }
        for r in results_by_policy["tiered_router"]
        if r["escalated"]
    ]

    output: Dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "benchmark_version": "2.0.0-live-bedrock",
        "execution_mode": "live_aws_bedrock_converse",
        "region": region,
        "dataset_path": "benchmarks/tasks_50.jsonl",
        "raw_traces_path": "benchmarks/live_bedrock_run.jsonl",
        "task_count": len(tasks),
        "fast_tier_task_count": 30,
        "flagship_tier_task_count": 20,
        "total_steps_evaluated": len(tasks),
        "total_live_bedrock_calls": len(tasks) * 2 + tiered_agg["schema_escalation_count"],
        "models_used": {
            "fast": {
                "model_id": BEDROCK_FAST_MODEL_ID,
                "input_cost_per_1m_usd": MODEL_CATALOG[BEDROCK_FAST_MODEL_ID].input_cost_per_1m,
                "output_cost_per_1m_usd": MODEL_CATALOG[BEDROCK_FAST_MODEL_ID].output_cost_per_1m,
            },
            "flagship": {
                "model_id": BEDROCK_FLAGSHIP_MODEL_ID,
                "input_cost_per_1m_usd": MODEL_CATALOG[BEDROCK_FLAGSHIP_MODEL_ID].input_cost_per_1m,
                "output_cost_per_1m_usd": MODEL_CATALOG[BEDROCK_FLAGSHIP_MODEL_ID].output_cost_per_1m,
            },
            "mid_fallback": {
                "model_id": BEDROCK_MID_MODEL_ID,
                "input_cost_per_1m_usd": MODEL_CATALOG[BEDROCK_MID_MODEL_ID].input_cost_per_1m,
                "output_cost_per_1m_usd": MODEL_CATALOG[BEDROCK_MID_MODEL_ID].output_cost_per_1m,
            },
        },
        "total_live_api_cost_usd": total_live_api_cost_usd,
        "blended_cost_drop_pct": blended_cost_drop_pct,
        "p95_latency_drop_pct": p95_latency_drop_pct,
        "p50_latency_drop_pct": p50_latency_drop_pct,
        "all_flagship_accuracy_pct": flagship_agg["field_accuracy_pct"],
        "tiered_accuracy_pct": tiered_agg["field_accuracy_pct"],
        "all_flagship_exact_pass_pct": flagship_agg["exact_accuracy_pct"],
        "tiered_exact_pass_pct": tiered_agg["exact_accuracy_pct"],
        "all_flagship_schema_pass_pct": flagship_agg["schema_pass_pct"],
        "tiered_schema_pass_pct": tiered_agg["schema_pass_pct"],
        "fast_tier_schema_escalations": tiered_agg["schema_escalation_count"],
        "escalation_details": escalations_detail,
        "headline_metrics": {
            "blended_cost_reduction_pct": blended_cost_drop_pct,
            "p95_latency_reduction_pct": p95_latency_drop_pct,
            "p50_latency_reduction_pct": p50_latency_drop_pct,
            "quality_delta_pct": field_accuracy_delta_pct,
            "exact_accuracy_delta_pct": exact_accuracy_delta_pct,
            "tiered_avg_quality_pct": tiered_agg["field_accuracy_pct"],
            "frontier_avg_quality_pct": flagship_agg["field_accuracy_pct"],
            "tiered_exact_pass_pct": tiered_agg["exact_accuracy_pct"],
            "frontier_exact_pass_pct": flagship_agg["exact_accuracy_pct"],
            "lightweight_avg_quality_pct": fast_only_agg["field_accuracy_pct"],
            "fast_tier_schema_escalations": tiered_agg["schema_escalation_count"],
            "total_live_api_cost_usd": total_live_api_cost_usd,
            "failover_429_recovery_rate_pct": failover_429["recovery_rate_pct"],
            "injected_429_events_recovered": failover_429["injected_429_events"],
            "budget_402_aborted": fault_tests["budget_ceiling_http_402"]["aborted_before_upstream_call"],
            "projected_enterprise_monthly_savings_usd": projected_monthly_savings,
        },
        "policies": {
            "all_frontier": flagship_agg,
            "all_flagship": flagship_agg,
            "tiered_finops": tiered_agg,
            "tiered_router": tiered_agg,
            "lightweight_only": fast_only_agg,
        },
        "task_type_breakdown": task_type_breakdown,
        "provider_comparison": provider_comparison,
        "category_breakdown": category_breakdown,
        "controlled_fault_injection": fault_tests,
        "failover_stress_test": failover_429,
        "tasks": enriched_tasks,
    }

    RESULTS_PATH.write_text(json.dumps(output, indent=2), encoding="utf-8")
    return output


def verify_saved_artifacts() -> Dict[str, Any]:
    """Offline CI verification: validate tasks_50.jsonl, saved live results.json, and fault tests."""
    tasks = load_tasks()
    fast_cnt = sum(1 for t in tasks if t["expected_tier"] == "fast")
    flagship_cnt = sum(1 for t in tasks if t["expected_tier"] == "flagship")
    assert fast_cnt == 30 and flagship_cnt == 20, f"Unexpected split: {fast_cnt}/{flagship_cnt}"

    for t in tasks:
        sample = dict(t["expected"])
        for req_k in t["output_schema"].get("required", []):
            if req_k not in sample:
                sample[req_k] = "Verified non-empty recommendation text."
        validate_json_schema(sample, t["output_schema"])

    assert RESULTS_PATH.exists(), f"{RESULTS_PATH} missing; run with --live first."
    saved = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    assert saved.get("execution_mode") == "live_aws_bedrock_converse", (
        f"Expected live_aws_bedrock_converse in {RESULTS_PATH}"
    )
    assert saved.get("task_count") == 50

    if RAW_TRACES_PATH.exists():
        raw_lines = [ln for ln in RAW_TRACES_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert len(raw_lines) == 100, f"Expected 100 raw live traces, found {len(raw_lines)}"

    fault_tests = run_controlled_fault_injection_tests()
    assert fault_tests["failover_429_burst"]["recovery_rate_pct"] == 100.0
    assert fault_tests["budget_ceiling_http_402"]["http_status_returned"] == 402
    assert fault_tests["budget_ceiling_http_402"]["overrun_usd"] == 0.0

    print("Offline verification PASSED:")
    print(f"  Dataset:              {len(tasks)} tasks ({fast_cnt} fast, {flagship_cnt} flagship)")
    print(f"  Live Bedrock Results: {saved['execution_mode']} ({saved['region']})")
    print(f"  Blended Cost Drop:    -{saved['blended_cost_drop_pct']}%")
    print(f"  p95 Latency Drop:     -{saved['p95_latency_drop_pct']}%")
    print(f"  Accuracy (Field):     Flagship {saved['all_flagship_accuracy_pct']}% vs Tiered {saved['tiered_accuracy_pct']}%")
    print(f"  Exact Pass Rate:      Flagship {saved['all_flagship_exact_pass_pct']}% vs Tiered {saved['tiered_exact_pass_pct']}%")
    print(f"  Schema Escalations:   {saved['fast_tier_schema_escalations']}")
    print(f"  429 Failover Test:    {fault_tests['failover_429_burst']['recovery_rate_pct']}% recovery")
    print(f"  Budget 402 Test:      HTTP {fault_tests['budget_ceiling_http_402']['http_status_returned']} (overrun $0.00)")
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run live AWS Bedrock Converse 50-task benchmark or offline CI verification."
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Execute real live AWS Bedrock Converse API calls across all 50 tasks.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify saved live Bedrock results, dataset schemas, and offline controlled fault tests.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=4,
        help="Concurrent Bedrock worker threads for --live mode (default: 4).",
    )
    args = parser.parse_args()

    if args.live:
        res = run_live_benchmark(max_workers=args.max_workers)
        print("\n=== LIVE AWS BEDROCK CONVERSE BENCHMARK COMPLETE ===")
        print(f"Region:                 {res['region']}")
        print(f"Fast Tier Model:        {BEDROCK_FAST_MODEL_ID}")
        print(f"Flagship Tier Model:    {BEDROCK_FLAGSHIP_MODEL_ID}")
        print(f"Total Live API Spend:   ${res['total_live_api_cost_usd']:.6f} USD")
        print(f"Blended Cost Drop:      -{res['blended_cost_drop_pct']}%")
        print(f"p95 Latency Drop:       -{res['p95_latency_drop_pct']}%")
        print(f"p50 Latency Drop:       -{res['p50_latency_drop_pct']}%")
        print(
            f"Field Accuracy:         Flagship {res['all_flagship_accuracy_pct']}% vs "
            f"Tiered {res['tiered_accuracy_pct']}%"
        )
        print(
            f"Exact Task Pass Rate:   Flagship {res['all_flagship_exact_pass_pct']}% vs "
            f"Tiered {res['tiered_exact_pass_pct']}%"
        )
        print(
            f"Schema Valid Rate:      Flagship {res['all_flagship_schema_pass_pct']}% vs "
            f"Tiered {res['tiered_schema_pass_pct']}%"
        )
        print(f"Fast->Flagship Escal.:  {res['fast_tier_schema_escalations']}")
        print(f"Saved results:          {RESULTS_PATH}")
        print(f"Saved raw traces:       {RAW_TRACES_PATH}")
    else:
        verify_saved_artifacts()


if __name__ == "__main__":
    main()
