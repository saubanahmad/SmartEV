"""Offline tests for CrewAI/Gemini workflows and single-agent baseline using mocks."""

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from smartev.agents import CrewConfig, SchedulingDecisionContract, build_crewai_tools
from smartev.data import load_scenario
from smartev.workflows import (
    build_crewai_crew,
    build_multi_agent_workflow,
    build_single_agent_workflow,
    run_workflow,
)

SAMPLE_PATH = Path("data/scenarios/sample_scenario.json")
SAMPLE_QUERY = "Find a feasible CCS2 charging option for EV-42."


def test_multi_agent_roles_handoffs_and_query_defined():
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_multi_agent_workflow(scenario, SAMPLE_QUERY)

    assert wf.arm == "multi_agent"
    assert wf.user_request_text == SAMPLE_QUERY
    assert [a.name for a in wf.agents] == [
        "driver_agent",
        "station_agent",
        "grid_agent",
        "mobile_charging_agent",
        "scheduling_agent",
    ]
    driver_task = next(t for t in wf.tasks if t.task_id == "driver_task")
    scheduling_task = next(t for t in wf.tasks if t.task_id == "scheduling_task")
    assert SAMPLE_QUERY in driver_task.description
    assert SAMPLE_QUERY in scheduling_task.description
    assert scheduling_task.context_task_ids == [
        "driver_task",
        "station_task",
        "grid_task",
        "mobile_task",
    ]
    assert scheduling_task.output_contract == "SchedulingDecisionContract"


def test_single_agent_baseline_has_equivalent_tools_query_and_config():
    scenario = load_scenario(SAMPLE_PATH)
    cfg = CrewConfig(model="gemini/gemini-2.5-flash", temperature=0.0)
    multi = build_multi_agent_workflow(scenario, SAMPLE_QUERY, config=cfg)
    single = build_single_agent_workflow(scenario, SAMPLE_QUERY, config=cfg)

    assert single.arm == "single_agent"
    assert single.user_request_text == multi.user_request_text
    assert SAMPLE_QUERY in single.tasks[0].description
    assert len(single.agents) == 1
    assert single.config == multi.config
    assert single.tool_names == multi.tool_names
    assert single.tasks[0].output_contract == "SchedulingDecisionContract"


def test_blank_user_request_text_rejected():
    scenario = load_scenario(SAMPLE_PATH)
    with pytest.raises(ValueError):
        build_multi_agent_workflow(scenario, "   ")
    with pytest.raises(ValueError):
        build_single_agent_workflow(scenario, "")


def test_workflow_run_without_api_key_surfaces_explicit_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_single_agent_workflow(scenario, SAMPLE_QUERY)

    result = run_workflow(wf, scenario)
    assert result.status == "error"
    assert result.is_simulated is True
    assert "GEMINI_API_KEY" in (result.error_message or "")


def test_valid_mocked_recommendation_passes_deterministic_validation():
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_multi_agent_workflow(scenario, SAMPLE_QUERY)

    def mock_runner(_wf, _sc):
        return SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-alpha",
            charger_id="chg-alpha-1",
            requested_power_kw=40.0,
            estimated_energy_kwh=scenario.driver_request.required_energy_kwh,
            rationale="Mocked feasible fixed-station recommendation.",
        )

    result = run_workflow(wf, scenario, runner=mock_runner)
    assert result.status == "success"
    assert result.disposition == "recommendation"
    assert result.is_simulated is True
    assert result.validation is not None
    assert result.validation.is_feasible is True


def test_invalid_mocked_recommendation_is_rejected_by_validator():
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_single_agent_workflow(scenario, SAMPLE_QUERY)

    def mock_runner(_wf, _sc):
        return SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-beta",
            charger_id="chg-beta-1",
            requested_power_kw=40.0,  # exceeds gz-central 15 kW headroom
            estimated_energy_kwh=20.0,
            rationale="Mocked infeasible recommendation.",
        )

    result = run_workflow(wf, scenario, runner=mock_runner)
    assert result.status == "validation_failed"
    assert result.disposition == "recommendation"
    assert result.validation is not None
    assert result.validation.is_feasible is False
    assert "GRID_HEADROOM_EXCEEDED" in result.validation.reason_codes


def test_mocked_defer_accepted_only_when_no_feasible_option_exists():
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_multi_agent_workflow(scenario, SAMPLE_QUERY)

    def mock_defer(_wf, _sc):
        return SchedulingDecisionContract(
            disposition="defer",
            option_type="defer",
            rationale="Mocked defer.",
        )

    # Feasible options exist -> defer rejected
    rejected = run_workflow(wf, scenario, runner=mock_defer)
    assert rejected.status == "validation_failed"
    assert rejected.disposition == "defer"
    assert "FEASIBLE_OPTION_EXISTS" in rejected.validation.reason_codes

    # No feasible options -> defer accepted
    impossible = replace(
        scenario,
        driver_request=replace(scenario.driver_request, max_travel_time_min=1.0),
    )
    accepted = run_workflow(wf, impossible, runner=mock_defer)
    assert accepted.status == "success"
    assert accepted.disposition == "defer"
    assert accepted.validation.reason_codes == ["NO_FEASIBLE_OPTION_DEFER"]


def test_invalid_input_and_out_of_scope_dispositions_have_no_recommendation():
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_single_agent_workflow(scenario, "Book a live charger and charge my card.")

    oos_res = run_workflow(
        wf,
        scenario,
        runner=lambda _w, _s: SchedulingDecisionContract(
            disposition="out_of_scope",
            rationale="Live booking and payments are out of scope.",
        ),
    )
    assert oos_res.status == "success"
    assert oos_res.disposition == "out_of_scope"
    assert oos_res.recommendation is None
    assert oos_res.validation is None

    inv_res = run_workflow(
        wf,
        scenario,
        runner=lambda _w, _s: SchedulingDecisionContract(
            disposition="invalid_input",
            rationale="Negative SoC is invalid.",
        ),
    )
    assert inv_res.status == "success"
    assert inv_res.disposition == "invalid_input"
    assert inv_res.recommendation is None

    # Conflicting out_of_scope with a station_id must fail as malformed output
    bad_oos = run_workflow(
        wf,
        scenario,
        runner=lambda _w, _s: {
            "disposition": "out_of_scope",
            "station_id": "st-alpha",
            "rationale": "Invalid combination.",
        },
    )
    assert bad_oos.status == "error"
    assert "Malformed structured output" in (bad_oos.error_message or "")


def test_malformed_output_or_provider_error_surfaces_failure():
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_multi_agent_workflow(scenario, SAMPLE_QUERY)

    bad_json_result = run_workflow(wf, scenario, runner=lambda _w, _s: "not-valid-json")
    assert bad_json_result.status == "error"
    assert "Malformed structured output" in (bad_json_result.error_message or "")

    def failing_runner(_w, _s):
        raise RuntimeError("Simulated provider timeout")

    err_result = run_workflow(wf, scenario, runner=failing_runner)
    assert err_result.status == "error"
    assert "Simulated provider timeout" in (err_result.error_message or "")


def test_crewai_tools_and_real_crew_construction_without_api_call():
    from crewai import LLM

    scenario = load_scenario(SAMPLE_PATH)
    tools = build_crewai_tools(scenario)
    assert set(tools.keys()) == {
        "get_driver_request",
        "list_stations",
        "get_station",
        "list_grid_zones",
        "get_grid_zone",
        "list_mobile_units",
        "get_mobile_unit",
    }
    driver_data = json.loads(tools["get_driver_request"].run())
    assert driver_data["ev_id"] == "ev-42"

    # Construct real CrewAI Agent/Task/Crew objects with a dummy key; no API call is made.
    dummy_llm = LLM(model="openai/gpt-4o-mini", api_key="dummy-offline-key")
    multi_wf = build_multi_agent_workflow(scenario, SAMPLE_QUERY)
    multi_crew = build_crewai_crew(multi_wf, scenario, llm=dummy_llm)

    assert len(multi_crew.agents) == 5
    assert [t.name for t in multi_crew.agents[0].tools] == ["get_driver_request"]
    assert [t.name for t in multi_crew.agents[1].tools] == ["list_stations", "get_station"]
    assert [t.name for t in multi_crew.agents[2].tools] == ["list_grid_zones", "get_grid_zone"]
    assert [t.name for t in multi_crew.agents[3].tools] == ["list_mobile_units", "get_mobile_unit"]
    assert multi_crew.agents[4].tools == []

    single_wf = build_single_agent_workflow(scenario, SAMPLE_QUERY)
    single_crew = build_crewai_crew(single_wf, scenario, llm=dummy_llm)
    assert len(single_crew.agents) == 1
    assert len(single_crew.agents[0].tools) == 7


def test_crew_output_wrapper_pydantic_and_raw_parsing():
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_multi_agent_workflow(scenario, SAMPLE_QUERY)

    contract = SchedulingDecisionContract(
        disposition="recommendation",
        option_type="fixed_station",
        station_id="st-alpha",
        charger_id="chg-alpha-1",
        requested_power_kw=40.0,
        estimated_energy_kwh=scenario.driver_request.required_energy_kwh,
        rationale="Parsed from CrewOutput.pydantic.",
    )
    res_pydantic = run_workflow(
        wf, scenario, runner=lambda _w, _s: SimpleNamespace(pydantic=contract, raw="")
    )
    assert res_pydantic.status == "success"
    assert res_pydantic.recommendation is not None
    assert res_pydantic.recommendation.station_id == "st-alpha"

    raw_json = contract.model_dump_json()
    res_raw = run_workflow(
        wf, scenario, runner=lambda _w, _s: SimpleNamespace(pydantic=None, raw=raw_json)
    )
    assert res_raw.status == "success"
    assert res_raw.recommendation is not None
    assert res_raw.recommendation.charger_id == "chg-alpha-1"

    res_bad_raw = run_workflow(
        wf, scenario, runner=lambda _w, _s: SimpleNamespace(pydantic=None, raw="{bad-json")
    )
    assert res_bad_raw.status == "error"
    assert "Malformed structured output" in (res_bad_raw.error_message or "")


def test_literal_null_string_normalized_to_none_in_contract():
    scenario = load_scenario(SAMPLE_PATH)
    wf = build_multi_agent_workflow(scenario, SAMPLE_QUERY)
    raw_with_null_str = json.dumps(
        {
            "disposition": "recommendation",
            "option_type": "fixed_station",
            "station_id": "st-alpha",
            "charger_id": "chg-alpha-1",
            "mobile_unit_id": "null",
            "requested_power_kw": 40.0,
            "estimated_energy_kwh": scenario.driver_request.required_energy_kwh,
            "rationale": "Normalized null string.",
            "is_simulated": True,
        }
    )
    res = run_workflow(wf, scenario, runner=lambda _w, _s: raw_with_null_str)
    assert res.status == "success"
    assert res.recommendation is not None
    assert res.recommendation.mobile_unit_id is None
