"""Deterministic evaluation metrics and paired-input helpers for SmartEV."""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from smartev.agents import CrewConfig
from smartev.data import (
    _parse_driver_request,
    _parse_grid_zone,
    _parse_mobile_unit,
    _parse_station,
)
from smartev.judge import JudgeOutputContract
from smartev.models import Recommendation, Scenario
from smartev.workflows import (
    ArmType,
    WorkflowDefinition,
    WorkflowRunResult,
    build_multi_agent_workflow,
    build_single_agent_workflow,
)


@dataclass(frozen=True)
class EvaluationCase:
    """A single synthetic benchmark case with pre-authored ground truth."""

    case_id: str
    category: str
    user_request_text: str
    expected_status: str
    accepted_recommendations: list[Recommendation]
    rationale: str
    scenario: Scenario


@dataclass(frozen=True)
class CaseEvaluationRecord:
    """Per-case evaluation record combining deterministic checks and optional judge/metadata."""

    case_id: str
    category: str
    arm: ArmType
    expected_disposition: str
    observed_disposition: str | None
    workflow_status: str
    is_correct: bool
    feasibility_applicable: bool
    is_feasible: bool | None
    latency_seconds: float | None = None
    total_tokens: int | None = None
    judge_score: int | None = None
    hallucination_detected: bool | None = None
    judge_rationale: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class AggregateMetrics:
    """Aggregate evaluation metrics with explicit denominators."""

    total_cases: int
    error_count: int
    execution_error_count: int
    validation_failure_count: int
    correct_count: int
    accuracy: float
    feasible_applicable_count: int
    feasible_count: int
    feasibility_rate: float | None
    expected_defer_count: int
    correct_defer_count: int
    defer_rate: float | None
    judge_count: int
    hallucination_count: int
    hallucination_rate: float | None
    mean_judge_score: float | None
    latency_count: int
    mean_latency_seconds: float | None
    median_latency_seconds: float | None
    token_count: int
    mean_total_tokens: float | None


def load_evaluation_cases(path: str | Path = "data/evaluation_cases.json") -> list[EvaluationCase]:
    """Load the 15-case synthetic benchmark from JSON."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    cases: list[EvaluationCase] = []
    for item in raw["cases"]:
        sc_raw = item["scenario"]
        scenario = Scenario(
            schema_version=str(sc_raw["schema_version"]),
            scenario_id=str(sc_raw["scenario_id"]),
            is_synthetic=bool(sc_raw["is_synthetic"]),
            seed=int(sc_raw["seed"]) if sc_raw.get("seed") is not None else None,
            description=str(sc_raw.get("description", "")),
            driver_request=_parse_driver_request(sc_raw["driver_request"]),
            stations=[_parse_station(s) for s in sc_raw.get("stations", [])],
            grid_zones=[_parse_grid_zone(g) for g in sc_raw.get("grid_zones", [])],
            mobile_units=[_parse_mobile_unit(m) for m in sc_raw.get("mobile_units", [])],
        )
        accepted = [Recommendation(**r) for r in item.get("accepted_recommendations", [])]
        cases.append(
            EvaluationCase(
                case_id=str(item["case_id"]),
                category=str(item["category"]),
                user_request_text=str(item["user_request_text"]),
                expected_status=str(item["expected_status"]),
                accepted_recommendations=accepted,
                rationale=str(item["rationale"]),
                scenario=scenario,
            )
        )
    return cases


def prepare_paired_workflows(
    case: EvaluationCase, config: CrewConfig | None = None
) -> tuple[WorkflowDefinition, WorkflowDefinition]:
    """Prepare equivalent multi-agent and single-agent workflows for one case."""
    cfg = config or CrewConfig()
    multi = build_multi_agent_workflow(case.scenario, case.user_request_text, config=cfg)
    single = build_single_agent_workflow(case.scenario, case.user_request_text, config=cfg)
    return multi, single


def _resource_identity(rec: Recommendation) -> tuple[str, str | None, str | None, str | None]:
    return (rec.option_type, rec.station_id, rec.charger_id, rec.mobile_unit_id)


def evaluate_case(
    case: EvaluationCase,
    run_result: WorkflowRunResult,
    judge_result: JudgeOutputContract | None = None,
    latency_seconds: float | None = None,
    total_tokens: int | None = None,
) -> CaseEvaluationRecord:
    """Evaluate one WorkflowRunResult against a benchmark case deterministically."""
    rec = run_result.recommendation
    feasibility_applicable = rec is not None and rec.option_type in ("fixed_station", "mobile_unit")
    is_feasible: bool | None = None
    if feasibility_applicable:
        is_feasible = bool(run_result.validation and run_result.validation.is_feasible)

    is_correct = False
    if run_result.status == "success" and run_result.disposition == case.expected_status:
        if case.expected_status == "recommendation":
            if rec is not None and is_feasible:
                accepted_ids = {_resource_identity(a) for a in case.accepted_recommendations}
                is_correct = _resource_identity(rec) in accepted_ids
        elif case.expected_status == "defer":
            is_correct = bool(
                rec is not None
                and rec.option_type == "defer"
                and run_result.validation is not None
                and run_result.validation.is_feasible
            )
        elif case.expected_status in ("invalid_input", "out_of_scope"):
            is_correct = rec is None

    return CaseEvaluationRecord(
        case_id=case.case_id,
        category=case.category,
        arm=run_result.arm,
        expected_disposition=case.expected_status,
        observed_disposition=run_result.disposition,
        workflow_status=run_result.status,
        is_correct=is_correct,
        feasibility_applicable=feasibility_applicable,
        is_feasible=is_feasible,
        latency_seconds=latency_seconds,
        total_tokens=total_tokens,
        judge_score=judge_result.score if judge_result else None,
        hallucination_detected=judge_result.hallucination_detected if judge_result else None,
        judge_rationale=judge_result.rationale if judge_result else None,
        error_message=run_result.error_message,
    )


def compute_aggregate_metrics(records: list[CaseEvaluationRecord]) -> AggregateMetrics:
    """Compute aggregate metrics with explicit denominators and no imputation."""
    total = len(records)
    execution_errors = sum(1 for r in records if r.workflow_status == "error")
    validation_failures = sum(1 for r in records if r.workflow_status == "validation_failed")
    errors = execution_errors + validation_failures
    correct = sum(1 for r in records if r.is_correct)
    accuracy = (correct / total) if total > 0 else 0.0

    feas_rows = [r for r in records if r.feasibility_applicable]
    feas_ok = sum(1 for r in feas_rows if r.is_feasible)
    feas_rate = (feas_ok / len(feas_rows)) if feas_rows else None

    defer_rows = [r for r in records if r.expected_disposition == "defer"]
    defer_ok = sum(1 for r in defer_rows if r.is_correct)
    defer_rate = (defer_ok / len(defer_rows)) if defer_rows else None

    judge_rows = [r for r in records if r.judge_score is not None and r.hallucination_detected is not None]
    halluc_count = sum(1 for r in judge_rows if r.hallucination_detected)
    halluc_rate = (halluc_count / len(judge_rows)) if judge_rows else None
    mean_judge = (sum(r.judge_score for r in judge_rows if r.judge_score is not None) / len(judge_rows)) if judge_rows else None

    lat_vals = [r.latency_seconds for r in records if r.latency_seconds is not None]
    mean_lat = statistics.mean(lat_vals) if lat_vals else None
    med_lat = statistics.median(lat_vals) if lat_vals else None

    tok_vals = [r.total_tokens for r in records if r.total_tokens is not None]
    mean_tok = statistics.mean(tok_vals) if tok_vals else None

    return AggregateMetrics(
        total_cases=total,
        error_count=errors,
        execution_error_count=execution_errors,
        validation_failure_count=validation_failures,
        correct_count=correct,
        accuracy=accuracy,
        feasible_applicable_count=len(feas_rows),
        feasible_count=feas_ok,
        feasibility_rate=feas_rate,
        expected_defer_count=len(defer_rows),
        correct_defer_count=defer_ok,
        defer_rate=defer_rate,
        judge_count=len(judge_rows),
        hallucination_count=halluc_count,
        hallucination_rate=halluc_rate,
        mean_judge_score=mean_judge,
        latency_count=len(lat_vals),
        mean_latency_seconds=mean_lat,
        median_latency_seconds=med_lat,
        token_count=len(tok_vals),
        mean_total_tokens=mean_tok,
    )
