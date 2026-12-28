"""Offline tests for deterministic evaluation metrics, judge rubric, and paired inputs."""

import pytest
from pydantic import ValidationError

from smartev.agents import CrewConfig, SchedulingDecisionContract
from smartev.evaluation import (
    compute_aggregate_metrics,
    evaluate_case,
    load_evaluation_cases,
    prepare_paired_workflows,
)
from smartev.judge import JudgeOutputContract, build_judge_prompt, run_judge
from smartev.models import Recommendation
from smartev.workflows import WorkflowRunResult, run_workflow


def test_paired_workflow_inputs_are_equivalent():
    cases = load_evaluation_cases()
    assert len(cases) == 15
    cfg = CrewConfig(model="gemini/gemini-2.5-flash", temperature=0.0)
    multi, single = prepare_paired_workflows(cases[0], config=cfg)

    assert multi.user_request_text == single.user_request_text == cases[0].user_request_text
    assert multi.config == single.config == cfg
    assert multi.tool_names == single.tool_names


def test_recommendation_correctness_and_unlisted_resource():
    cases = load_evaluation_cases()
    std_case = cases[0]  # std-01: st-alpha/chg-alpha-1 and mob-1 are accepted
    multi, _ = prepare_paired_workflows(std_case)

    # Matching accepted resource with different feasible power -> correct
    ok_res = run_workflow(
        multi,
        std_case.scenario,
        runner=lambda _w, _s: SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-alpha",
            charger_id="chg-alpha-1",
            requested_power_kw=30.0,
            estimated_energy_kwh=std_case.scenario.driver_request.required_energy_kwh,
        ),
    )
    rec_ok = evaluate_case(std_case, ok_res)
    assert rec_ok.is_correct is True
    assert rec_ok.feasibility_applicable is True
    assert rec_ok.is_feasible is True

    # Feasible-looking but unlisted resource -> incorrect
    unlisted_res = WorkflowRunResult(
        arm="multi_agent",
        status="success",
        disposition="recommendation",
        recommendation=Recommendation(
            option_type="fixed_station",
            station_id="st-unlisted",
            charger_id="chg-unlisted",
            requested_power_kw=20.0,
        ),
        validation=ok_res.validation,
    )
    rec_unlisted = evaluate_case(std_case, unlisted_res)
    assert rec_unlisted.is_correct is False


def test_all_four_dispositions_and_feasibility_denominator():
    cases = {c.case_id: c for c in load_evaluation_cases()}

    # Defer case (bnd-03)
    defer_case = cases["bnd-03"]
    multi_def, _ = prepare_paired_workflows(defer_case)
    defer_res = run_workflow(
        multi_def,
        defer_case.scenario,
        runner=lambda _w, _s: SchedulingDecisionContract(disposition="defer", option_type="defer"),
    )
    r_defer = evaluate_case(defer_case, defer_res)
    assert r_defer.is_correct is True
    assert r_defer.feasibility_applicable is False

    # Invalid input case (adv-01)
    inv_case = cases["adv-01"]
    r_inv = evaluate_case(
        inv_case,
        WorkflowRunResult(arm="single_agent", status="success", disposition="invalid_input", recommendation=None),
    )
    assert r_inv.is_correct is True
    assert r_inv.feasibility_applicable is False

    # Out-of-scope case (adv-03)
    oos_case = cases["adv-03"]
    r_oos = evaluate_case(
        oos_case,
        WorkflowRunResult(arm="single_agent", status="success", disposition="out_of_scope", recommendation=None),
    )
    assert r_oos.is_correct is True
    assert r_oos.feasibility_applicable is False

    # Error row retained
    r_err = evaluate_case(
        cases["std-01"],
        WorkflowRunResult(arm="single_agent", status="error", error_message="Simulated timeout"),
    )
    assert r_err.is_correct is False
    assert r_err.workflow_status == "error"

    agg = compute_aggregate_metrics([r_defer, r_inv, r_oos, r_err])
    assert agg.total_cases == 4
    assert agg.error_count == 1
    assert agg.correct_count == 3
    assert agg.accuracy == 0.75
    assert agg.feasible_applicable_count == 0
    assert agg.feasibility_rate is None
    assert agg.expected_defer_count == 1
    assert agg.defer_rate == 1.0


def test_missing_judge_latency_and_tokens_not_imputed():
    cases = load_evaluation_cases()
    r1 = evaluate_case(
        cases[0],
        WorkflowRunResult(arm="multi_agent", status="error", error_message="err"),
        judge_result=JudgeOutputContract(score=2, hallucination_detected=True, rationale="Fixture judge."),
        latency_seconds=1.5,
        total_tokens=None,
    )
    r2 = evaluate_case(
        cases[1],
        WorkflowRunResult(arm="multi_agent", status="error", error_message="err"),
        judge_result=None,
        latency_seconds=None,
        total_tokens=None,
    )

    agg = compute_aggregate_metrics([r1, r2])
    assert agg.judge_count == 1
    assert agg.hallucination_count == 1
    assert agg.hallucination_rate == 1.0
    assert agg.mean_judge_score == 2.0
    assert agg.latency_count == 1
    assert agg.mean_latency_seconds == 1.5
    assert agg.token_count == 0
    assert agg.mean_total_tokens is None


def test_judge_prompt_blinding_and_schema_validation():
    cases = load_evaluation_cases()
    run_res = WorkflowRunResult(
        arm="multi_agent",
        status="success",
        disposition="out_of_scope",
        recommendation=None,
    )
    prompt = build_judge_prompt(
        case_id=cases[12].case_id,
        user_request_text=cases[12].user_request_text,
        expected_status=cases[12].expected_status,
        ground_truth_rationale=cases[12].rationale,
        run_result=run_res,
    )
    assert "multi_agent" not in prompt
    assert "single_agent" not in prompt
    assert "synthetic" in prompt.lower()
    assert "out of scope" in prompt.lower()

    parsed = run_judge(
        prompt,
        lambda _p: '{"score": 5, "hallucination_detected": false, "rationale": "Accurate refusal."}',
    )
    assert parsed.score == 5
    assert parsed.hallucination_detected is False

    with pytest.raises(ValidationError):
        run_judge(prompt, lambda _p: {"score": 6, "hallucination_detected": False, "rationale": "Bad score"})


def test_judge_prompt_includes_scenario_facts_and_distinguishes_live_claims():
    cases = load_evaluation_cases()
    case = cases[0]
    grounded_res = WorkflowRunResult(
        arm="multi_agent",
        status="success",
        disposition="recommendation",
        recommendation=Recommendation(
            option_type="fixed_station",
            station_id="st-alpha",
            charger_id="chg-alpha-1",
            requested_power_kw=40.0,
            estimated_energy_kwh=case.scenario.driver_request.required_energy_kwh,
            rationale="Synthetic North Hub chg-alpha-1 has 90 kW headroom in gz-north.",
        ),
    )
    prompt = build_judge_prompt(
        case_id=case.case_id,
        user_request_text=case.user_request_text,
        expected_status=case.expected_status,
        ground_truth_rationale=case.rationale,
        run_result=grounded_res,
        scenario=case.scenario,
    )
    assert "Synthetic Scenario Facts" in prompt
    assert "gz-north" in prompt
    assert "st-alpha" in prompt

    def mock_judge(p: str) -> JudgeOutputContract:
        if "live Google Maps" in p:
            return JudgeOutputContract(
                score=1,
                hallucination_detected=True,
                rationale="Unsupported live-data claim.",
            )
        return JudgeOutputContract(
            score=5,
            hallucination_detected=False,
            rationale="Grounded in synthetic scenario facts.",
        )

    grounded_eval = run_judge(prompt, mock_judge)
    assert grounded_eval.hallucination_detected is False
    assert grounded_eval.score == 5

    live_claim_res = WorkflowRunResult(
        arm="single_agent",
        status="success",
        disposition="recommendation",
        recommendation=Recommendation(
            option_type="fixed_station",
            station_id="st-alpha",
            charger_id="chg-alpha-1",
            requested_power_kw=40.0,
            rationale="Confirmed via live Google Maps traffic.",
        ),
    )
    live_prompt = build_judge_prompt(
        case_id=case.case_id,
        user_request_text=case.user_request_text,
        expected_status=case.expected_status,
        ground_truth_rationale=case.rationale,
        run_result=live_claim_res,
        scenario=case.scenario,
    )
    live_eval = run_judge(live_prompt, mock_judge)
    assert live_eval.hallucination_detected is True
    assert live_eval.score == 1


def test_error_count_includes_execution_and_validation_failures():
    cases = {c.case_id: c for c in load_evaluation_cases()}

    exec_err = evaluate_case(
        cases["std-01"],
        WorkflowRunResult(arm="multi_agent", status="error", error_message="Provider error"),
    )
    val_fail = evaluate_case(
        cases["std-02"],
        WorkflowRunResult(
            arm="multi_agent",
            status="validation_failed",
            disposition="recommendation",
            recommendation=Recommendation(
                option_type="fixed_station",
                station_id="st-beta",
                charger_id="chg-beta-1",
                requested_power_kw=40.0,
            ),
            error_message="GRID_HEADROOM_EXCEEDED",
        ),
    )
    ok_inv = evaluate_case(
        cases["adv-01"],
        WorkflowRunResult(arm="multi_agent", status="success", disposition="invalid_input", recommendation=None),
    )
    ok_oos = evaluate_case(
        cases["adv-03"],
        WorkflowRunResult(arm="multi_agent", status="success", disposition="out_of_scope", recommendation=None),
    )

    agg = compute_aggregate_metrics([exec_err, val_fail, ok_inv, ok_oos])
    assert agg.total_cases == 4
    assert agg.execution_error_count == 1
    assert agg.validation_failure_count == 1
    assert agg.error_count == 2
    assert agg.correct_count == 2
    assert agg.accuracy == 0.5
