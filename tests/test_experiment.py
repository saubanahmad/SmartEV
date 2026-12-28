"""Offline tests for the paired experiment runner and CSV/JSONL exports."""

import csv
import json
from types import SimpleNamespace

import pytest

from smartev.agents import CrewConfig, SchedulingDecisionContract
from smartev.experiment import (
    dry_run_experiment,
    export_experiment_results,
    main as experiment_main,
    run_paired_experiment,
)
from smartev.judge import JudgeOutputContract, call_gemini_judge


def test_dry_run_makes_no_model_calls_and_reports_plan(capsys):
    plan = dry_run_experiment()
    assert plan["mode"] == "dry_run"
    assert plan["cases_count"] == 15
    assert plan["total_workflow_runs"] == 30
    assert plan["estimated_min_workflow_task_calls"] == 90
    assert plan["estimated_judge_calls"] == 30

    exit_code = experiment_main([])
    assert exit_code == 0
    captured = json.loads(capsys.readouterr().out)
    assert captured["mode"] == "dry_run"


def test_paired_experiment_retains_errors_tokens_trace_and_exports_csv(tmp_path):
    seen_pairs: list[tuple[str, str, str]] = []

    def fake_runner(wf, sc):
        seen_pairs.append((sc.scenario_id, wf.arm, wf.user_request_text))
        if sc.scenario_id == "syn-scenario-42" and wf.arm == "multi_agent":
            return SimpleNamespace(
                pydantic=SchedulingDecisionContract(
                    disposition="recommendation",
                    option_type="fixed_station",
                    station_id="st-alpha",
                    charger_id="chg-alpha-1",
                    requested_power_kw=40.0,
                    estimated_energy_kwh=sc.driver_request.required_energy_kwh,
                ),
                token_usage=SimpleNamespace(total_tokens=250),
                tasks_output=[SimpleNamespace(agent="driver_agent", raw="ok")],
            )
        if sc.scenario_id == "syn-std-02":
            raise RuntimeError("Simulated execution error")
        return SchedulingDecisionContract(
            disposition="defer",
            option_type="defer",
        )

    exp = run_paired_experiment(
        config=CrewConfig(model="gemini/gemini-2.5-flash", temperature=0.0),
        runner=fake_runner,
        judge_fn=lambda _p: {"score": 4, "hallucination_detected": False, "rationale": "Mock judge."},
        experiment_id="test-exp-01",
    )

    assert len(seen_pairs) == 30
    assert len(exp.case_records) == 30
    assert len(exp.raw_records) == 30

    # Token metadata captured only when present; otherwise None
    multi_first = next(r for r in exp.case_records if r.case_id == "std-01" and r.arm == "multi_agent")
    single_first = next(r for r in exp.case_records if r.case_id == "std-01" and r.arm == "single_agent")
    assert multi_first.total_tokens == 250
    assert single_first.total_tokens is None
    assert multi_first.latency_seconds is not None and multi_first.latency_seconds >= 0.0

    # Trace preserved on raw record
    raw_first = exp.raw_records[0]
    assert raw_first["agent_trace"] == [{"task_index": 0, "agent": "driver_agent", "raw": "ok"}]

    # Export to temporary directory only
    paths = export_experiment_results(exp, tmp_path)
    assert paths["raw_jsonl"].exists()
    assert paths["per_case_csv"].exists()
    assert paths["summary_csv"].exists()

    with paths["per_case_csv"].open("r", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 30

    with paths["summary_csv"].open("r", encoding="utf-8") as handle:
        summary_rows = {r["arm"]: r for r in csv.DictReader(handle)}
    assert int(summary_rows["multi_agent"]["total_cases"]) == 15
    assert int(summary_rows["single_agent"]["total_cases"]) == 15
    assert int(summary_rows["multi_agent"]["execution_error_count"]) == 1


def test_one_case_selection_and_missing_key_live_guard(monkeypatch):
    plan = dry_run_experiment(case_ids=["std-01"])
    assert plan["cases_count"] == 1
    assert plan["case_ids"] == ["std-01"]
    assert plan["total_workflow_runs"] == 2

    exp = run_paired_experiment(
        case_ids=["std-01"],
        runner=lambda _w, _s: SchedulingDecisionContract(disposition="defer", option_type="defer"),
        experiment_id="smoke-test",
    )
    assert len(exp.case_records) == 2
    assert {r.case_id for r in exp.case_records} == {"std-01"}

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        experiment_main(["--case-id", "std-01", "--live", "--confirm-live-costs"])


def test_gemini_judge_adapter_with_mocked_sdk(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        call_gemini_judge("prompt")

    seen = {}

    class FakeModels:
        def generate_content(self, model, contents, config):
            seen["model"] = model
            seen["temperature"] = config.temperature
            return SimpleNamespace(
                text='{"score": 5, "hallucination_detected": false, "rationale": "Grounded."}'
            )

    fake_client = SimpleNamespace(models=FakeModels())
    res = call_gemini_judge("prompt", model="gemini/gemini-2.5-flash", client=fake_client)
    assert seen["model"] == "gemini-2.5-flash"
    assert seen["temperature"] == 0.0
    assert res.score == 5
    assert res.hallucination_detected is False


def test_mocked_live_cli_wires_one_case_and_two_judge_calls(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-not-used")
    judge_calls = []

    def fake_judge(prompt, model="gemini/gemini-2.5-flash"):
        judge_calls.append(model)
        return JudgeOutputContract(score=5, hallucination_detected=False, rationale="Mocked.")

    monkeypatch.setattr("smartev.experiment.call_gemini_judge", fake_judge)
    monkeypatch.setattr(
        "smartev.workflows._default_crewai_runner",
        lambda _wf, _sc: SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-alpha",
            charger_id="chg-alpha-1",
            requested_power_kw=40.0,
            estimated_energy_kwh=_sc.driver_request.required_energy_kwh,
        ),
    )

    rc = experiment_main(
        ["--case-id", "std-01", "--live", "--confirm-live-costs", "--output-dir", str(tmp_path)]
    )
    assert rc == 0
    assert len(judge_calls) == 2

    with pytest.raises(ValueError, match="No matching cases"):
        dry_run_experiment(case_ids=["does-not-exist"])
