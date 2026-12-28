"""Paired experiment runner and auditable CSV/JSONL export for SmartEV."""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from smartev.agents import CrewConfig
from smartev.evaluation import (
    AggregateMetrics,
    CaseEvaluationRecord,
    compute_aggregate_metrics,
    evaluate_case,
    load_evaluation_cases,
    prepare_paired_workflows,
)
from smartev.judge import build_judge_prompt, call_gemini_judge, run_judge
from smartev.workflows import WorkflowDefinition, WorkflowRunResult, run_workflow


@dataclass(frozen=True)
class ExperimentRun:
    """Complete paired experiment run with raw records and aggregate summaries."""

    experiment_id: str
    timestamp_utc: str
    config: CrewConfig
    raw_records: list[dict[str, Any]]
    case_records: list[CaseEvaluationRecord]
    aggregate_by_arm: dict[str, AggregateMetrics]


def dry_run_experiment(
    cases_path: str | Path = "data/evaluation_cases.json",
    config: CrewConfig | None = None,
    case_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Return a pre-run plan and call-count estimate without calling any model."""
    cfg = config or CrewConfig()
    cases = load_evaluation_cases(cases_path)
    if case_ids is not None:
        wanted = set(case_ids)
        cases = [c for c in cases if c.case_id in wanted]
        if not cases:
            raise ValueError(f"No matching cases found for case_ids={case_ids}.")
    num_cases = len(cases)
    return {
        "mode": "dry_run",
        "cases_count": num_cases,
        "case_ids": [c.case_id for c in cases],
        "arms": ["multi_agent", "single_agent"],
        "total_workflow_runs": num_cases * 2,
        "estimated_min_workflow_task_calls": num_cases * 5 + num_cases * 1,
        "estimated_judge_calls": num_cases * 2,
        "note": "Retries and tool-use iterations may add additional workflow calls. Live Gemini runs require explicit opt-in.",
        "model": cfg.model,
        "temperature": cfg.temperature,
    }


def run_paired_experiment(
    cases_path: str | Path = "data/evaluation_cases.json",
    config: CrewConfig | None = None,
    runner: Callable[[WorkflowDefinition, Any], Any] | None = None,
    judge_fn: Callable[[str], Any] | None = None,
    experiment_id: str | None = None,
    case_ids: list[str] | None = None,
) -> ExperimentRun:
    """Run selected benchmark cases through both arms and compute deterministic metrics."""
    cfg = config or CrewConfig()
    exp_id = experiment_id or f"exp-{uuid.uuid4().hex[:8]}"
    ts_utc = datetime.now(timezone.utc).isoformat()
    cases = load_evaluation_cases(cases_path)
    if case_ids is not None:
        wanted = set(case_ids)
        cases = [c for c in cases if c.case_id in wanted]
        if not cases:
            raise ValueError(f"No matching cases found for case_ids={case_ids}.")

    raw_records: list[dict[str, Any]] = []
    case_records: list[CaseEvaluationRecord] = []

    for case in cases:
        multi_wf, single_wf = prepare_paired_workflows(case, config=cfg)
        for wf in (multi_wf, single_wf):
            start = time.perf_counter()
            wf_result: WorkflowRunResult = run_workflow(wf, case.scenario, runner=runner)
            latency = max(0.0, round(time.perf_counter() - start, 6))

            judge_res = None
            if judge_fn is not None and wf_result.status != "error":
                prompt = build_judge_prompt(
                    case_id=case.case_id,
                    user_request_text=case.user_request_text,
                    expected_status=case.expected_status,
                    ground_truth_rationale=case.rationale,
                    run_result=wf_result,
                    scenario=case.scenario,
                )
                judge_res = run_judge(prompt, judge_fn)

            eval_rec = evaluate_case(
                case=case,
                run_result=wf_result,
                judge_result=judge_res,
                latency_seconds=latency,
                total_tokens=wf_result.total_tokens,
            )
            case_records.append(eval_rec)

            raw_records.append(
                {
                    "experiment_id": exp_id,
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "case_id": case.case_id,
                    "category": case.category,
                    "arm": wf.arm,
                    "user_request_text": case.user_request_text,
                    "scenario_id": case.scenario.scenario_id,
                    "schema_version": case.scenario.schema_version,
                    "model": cfg.model,
                    "temperature": cfg.temperature,
                    "agent_trace": wf_result.agent_trace,
                    "workflow_status": wf_result.status,
                    "disposition": wf_result.disposition,
                    "recommendation": asdict(wf_result.recommendation) if wf_result.recommendation else None,
                    "validation": asdict(wf_result.validation) if wf_result.validation else None,
                    "latency_seconds": latency,
                    "total_tokens": wf_result.total_tokens,
                    "judge_result": judge_res.model_dump() if judge_res else None,
                    "error_message": wf_result.error_message,
                }
            )

    aggregate_by_arm = {
        "multi_agent": compute_aggregate_metrics([r for r in case_records if r.arm == "multi_agent"]),
        "single_agent": compute_aggregate_metrics([r for r in case_records if r.arm == "single_agent"]),
    }

    return ExperimentRun(
        experiment_id=exp_id,
        timestamp_utc=ts_utc,
        config=cfg,
        raw_records=raw_records,
        case_records=case_records,
        aggregate_by_arm=aggregate_by_arm,
    )


def export_experiment_results(experiment: ExperimentRun, output_dir: str | Path) -> dict[str, Path]:
    """Export raw JSONL, per-case CSV, and aggregate summary CSV."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    raw_path = out / f"raw_{experiment.experiment_id}.jsonl"
    with raw_path.open("w", encoding="utf-8") as handle:
        for row in experiment.raw_records:
            handle.write(json.dumps(row) + "\n")

    per_case_path = out / f"per_case_{experiment.experiment_id}.csv"
    if experiment.case_records:
        fieldnames = list(asdict(experiment.case_records[0]).keys())
        with per_case_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for rec in experiment.case_records:
                row = asdict(rec)
                writer.writerow({k: ("" if v is None else v) for k, v in row.items()})

    summary_path = out / f"summary_{experiment.experiment_id}.csv"
    summary_fields = ["arm"] + list(asdict(next(iter(experiment.aggregate_by_arm.values()))).keys())
    with summary_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=summary_fields)
        writer.writeheader()
        for arm_name, metrics in experiment.aggregate_by_arm.items():
            row = {"arm": arm_name, **asdict(metrics)}
            writer.writerow({k: ("" if v is None else v) for k, v in row.items()})

    return {"raw_jsonl": raw_path, "per_case_csv": per_case_path, "summary_csv": summary_path}


def main(argv: list[str] | None = None) -> int:
    """Safe CLI entry point defaulting to dry-run."""
    parser = argparse.ArgumentParser(description="SmartEV Paired Experiment Runner")
    parser.add_argument("--cases", default="data/evaluation_cases.json")
    parser.add_argument("--case-id", action="append", dest="case_ids", help="Filter to specific case_id(s).")
    parser.add_argument("--live", action="store_true", help="Opt in to live Gemini execution.")
    parser.add_argument("--confirm-live-costs", action="store_true", help="Confirm API cost authorization.")
    parser.add_argument("--output-dir", default="results/smoke")
    args = parser.parse_args(argv)

    plan = dry_run_experiment(cases_path=args.cases, case_ids=args.case_ids)
    if not (args.live and args.confirm_live_costs):
        print(json.dumps(plan, indent=2))
        return 0

    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("GEMINI_API_KEY is required for live execution.")

    cfg = CrewConfig()
    exp = run_paired_experiment(
        cases_path=args.cases,
        config=cfg,
        judge_fn=lambda prompt: call_gemini_judge(prompt, model=cfg.model),
        case_ids=args.case_ids,
    )
    paths = export_experiment_results(exp, args.output_dir)
    print(json.dumps({k: str(v) for k, v in paths.items()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
