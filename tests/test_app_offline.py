"""Offline tests for the local Gradio demo request handler (no server launch, no Gemini)."""

from types import SimpleNamespace

from smartev.agents import SchedulingDecisionContract
from smartev.app import (
    SAMPLE_SCENARIO_LABEL,
    SYNTHETIC_BANNER,
    build_custom_scenario,
    build_gradio_app,
    build_simplified_custom_scenario,
    format_demo_result,
    get_case_test_description,
    handle_custom_submit,
    handle_demo_submit,
    list_available_case_labels,
    list_cases_by_category,
    load_case_details,
)


def test_case_listing_and_loading_require_no_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    labels = list_available_case_labels()
    assert len(labels) == 16  # sample_scenario + 15 benchmark cases
    assert labels[0] == SAMPLE_SCENARIO_LABEL

    scenario, query, summary = load_case_details(labels[1])
    assert scenario.is_synthetic is True
    assert query.strip() != ""
    assert '"is_synthetic": true' in summary


def test_missing_api_key_makes_no_model_call(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = handle_demo_submit(SAMPLE_SCENARIO_LABEL, "Find a charger.", "multi_agent")
    assert res["status"] == "no_api_key"
    assert res["is_simulated"] is True
    assert res["banner"] == SYNTHETIC_BANNER
    assert "No model call was made" in res["error_message"]


def test_api_key_present_does_not_call_on_load_and_submit_routes_correctly(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-not-used")
    # Loading case details must not invoke any runner
    scenario, query, _ = load_case_details("std-01 (standard)")
    assert scenario.scenario_id == "syn-scenario-42"

    seen = {}

    def fake_runner(wf, sc):
        seen["arm"] = wf.arm
        seen["query"] = wf.user_request_text
        seen["scenario_id"] = sc.scenario_id
        return SimpleNamespace(
            pydantic=SchedulingDecisionContract(
                disposition="recommendation",
                option_type="fixed_station",
                station_id="st-alpha",
                charger_id="chg-alpha-1",
                requested_power_kw=40.0,
                estimated_energy_kwh=sc.driver_request.required_energy_kwh,
            ),
            token_usage=None,
            tasks_output=[],
        )

    res = handle_demo_submit("std-01 (standard)", query, "single_agent", runner=fake_runner)
    assert seen == {"arm": "single_agent", "query": query, "scenario_id": "syn-scenario-42"}
    assert res["status"] == "success"
    assert res["disposition"] == "recommendation"
    assert res["validation"]["is_feasible"] is True
    assert res["total_tokens"] is None
    assert res["latency_seconds"] >= 0.0


def test_demo_handler_formats_defer_oos_validation_failed_and_error():
    res_oos = handle_demo_submit(
        "adv-03 (adversarial)",
        "Book a live charger.",
        "multi_agent",
        runner=lambda _w, _s: SchedulingDecisionContract(
            disposition="out_of_scope",
            rationale="Live booking is out of scope.",
        ),
    )
    assert res_oos["status"] == "success"
    assert res_oos["disposition"] == "out_of_scope"
    assert res_oos["recommendation"] is None

    res_fail = handle_demo_submit(
        "std-01 (standard)",
        "Use st-beta.",
        "multi_agent",
        runner=lambda _w, _s: SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-beta",
            charger_id="chg-beta-1",
            requested_power_kw=40.0,
        ),
    )
    assert res_fail["status"] == "validation_failed"
    assert res_fail["validation"]["is_feasible"] is False

    def failing_runner(_w, _s):
        raise RuntimeError("Simulated demo error")

    res_err = handle_demo_submit("std-01 (standard)", "Test", "multi_agent", runner=failing_runner)
    assert res_err["status"] == "error"
    assert "Simulated demo error" in res_err["error_message"]


def test_blank_query_rejected_without_calling_runner(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-not-used")
    called = False

    def should_not_run(_wf, _sc):
        nonlocal called
        called = True
        return None

    res = handle_demo_submit("std-01 (standard)", "   \n\t ", "multi_agent", runner=should_not_run)
    assert called is False
    assert res["status"] == "invalid_input"
    assert res["disposition"] == "invalid_input"
    assert res["recommendation"] is None
    assert "must be non-empty" in res["error_message"]


def test_build_gradio_app_constructs_blocks_without_launching():
    import gradio as gr

    app = build_gradio_app()
    assert isinstance(app, gr.Blocks)


def test_format_demo_result_covers_all_states_and_trace():
    # Valid recommendation with multi-agent trace
    res_ok = handle_demo_submit(
        "std-01 (standard)",
        "Find a CCS2 charger.",
        "multi_agent",
        runner=lambda _w, sc: SimpleNamespace(
            pydantic=SchedulingDecisionContract(
                disposition="recommendation",
                option_type="fixed_station",
                station_id="st-alpha",
                charger_id="chg-alpha-1",
                requested_power_kw=40.0,
                estimated_energy_kwh=sc.driver_request.required_energy_kwh,
                rationale="Station st-alpha is feasible.",
            ),
            token_usage=SimpleNamespace(total_tokens=150),
            tasks_output=[SimpleNamespace(agent="Driver Analyst", raw="EV-42 needs CCS2")],
        ),
    )
    fmt_ok = format_demo_result(res_ok)
    assert fmt_ok["decision"] == "Recommendation"
    assert "st-alpha" in fmt_ok["resource"]
    assert fmt_ok["constraint_check"] == "Feasible"
    assert "Tokens: 150" in fmt_ok["metrics"]
    assert "Driver Analyst" in fmt_ok["agent_steps"]
    assert '"station_id": "st-alpha"' in fmt_ok["technical_details"]

    # Infeasible recommendation
    res_fail = handle_demo_submit(
        "std-01 (standard)",
        "Use st-beta.",
        "single_agent",
        runner=lambda _w, _s: SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-beta",
            charger_id="chg-beta-1",
            requested_power_kw=40.0,
        ),
    )
    fmt_fail = format_demo_result(res_fail)
    assert "Rejected" in fmt_fail["decision"]
    assert fmt_fail["constraint_check"] == "Infeasible"

    # Blank / invalid input
    fmt_inv = format_demo_result(handle_demo_submit("std-01 (standard)", "  ", "multi_agent"))
    assert fmt_inv["decision"] == "Invalid Input"
    assert fmt_inv["constraint_check"] == "Not Applicable"

    # Missing API key
    fmt_nokey = format_demo_result(
        {"status": "no_api_key", "disposition": None, "error_message": "No GEMINI_API_KEY configured."}
    )
    assert "No API Key" in fmt_nokey["decision"]


def test_category_filtering_and_custom_scenario_builder():
    std = list_cases_by_category("Standard")
    bnd = list_cases_by_category("Boundary")
    adv = list_cases_by_category("Adversarial")
    smp = list_cases_by_category("Sample")
    assert len(std) == 5
    assert len(bnd) == 5
    assert len(adv) == 5
    assert smp == [SAMPLE_SCENARIO_LABEL]

    custom = build_custom_scenario(
        request_id="req-c1",
        ev_id="ev-c1",
        current_soc_pct=20.0,
        target_soc_pct=80.0,
        battery_capacity_kwh=60.0,
        max_charge_power_kw=50.0,
        connector_type="CCS2",
        max_travel_time_min=15.0,
        max_price_per_kwh=0.45,
        allow_mobile_charging=True,
        stations_rows=[["st-1", "Hub 1", "gz-1", 5.0, 0.30]],
        chargers_rows=[["chg-1", "st-1", "CCS2", 50.0, "available"]],
        grid_rows=[["gz-1", 200.0, 100.0]],
        mobile_rows=[["mob-1", "available", 70.0, 40.0, 1, 10.0, 0.40]],
    )
    assert custom.is_synthetic is True
    assert custom.scenario_id == "custom-synthetic-scenario"

    res_ok = handle_custom_submit(
        custom,
        "Charge EV-c1.",
        "multi_agent",
        runner=lambda _w, sc: SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-1",
            charger_id="chg-1",
            requested_power_kw=40.0,
            estimated_energy_kwh=sc.driver_request.required_energy_kwh,
        ),
    )
    assert res_ok["status"] == "success"
    assert res_ok["validation"]["is_feasible"] is True

    # Invalid custom scenario (negative SoC) must be rejected before runner is called
    bad_custom = build_custom_scenario(
        request_id="req-bad",
        ev_id="ev-bad",
        current_soc_pct=-5.0,
        target_soc_pct=80.0,
        battery_capacity_kwh=60.0,
        max_charge_power_kw=50.0,
        connector_type="CCS2",
        max_travel_time_min=15.0,
        max_price_per_kwh=0.45,
        allow_mobile_charging=True,
        stations_rows=[],
        chargers_rows=[],
        grid_rows=[],
        mobile_rows=[],
    )
    called = False

    def should_not_run(_w, _s):
        nonlocal called
        called = True
        return None

    res_bad = handle_custom_submit(bad_custom, "Charge.", "single_agent", runner=should_not_run)
    assert called is False
    assert res_bad["status"] == "invalid_input"
    assert "INVALID_CURRENT_SOC" in res_bad["validation"]["reason_codes"]


def test_malformed_custom_table_entry_raises_clear_error():
    import pytest

    with pytest.raises(ValueError, match="Malformed custom scenario field or table entry"):
        build_custom_scenario(
            request_id="req-m1",
            ev_id="ev-m1",
            current_soc_pct=20.0,
            target_soc_pct=80.0,
            battery_capacity_kwh=60.0,
            max_charge_power_kw=50.0,
            connector_type="CCS2",
            max_travel_time_min=15.0,
            max_price_per_kwh=0.45,
            allow_mobile_charging=True,
            stations_rows=[["st-1", "Hub 1", "gz-1", "not-a-number", 0.30]],
            chargers_rows=[],
            grid_rows=[],
            mobile_rows=[],
        )


def test_simplified_custom_scenario_auto_generates_unique_ids_and_descriptions():
    desc = get_case_test_description("std-01 (standard)")
    assert "Standard request" in desc
    assert "st-alpha" not in desc  # answer-neutral

    sc = build_simplified_custom_scenario(
        current_soc_pct=20.0,
        target_soc_pct=80.0,
        battery_capacity_kwh=60.0,
        max_charge_power_kw=50.0,
        connector_type="CCS2",
        max_travel_time_min=20.0,
        max_price_per_kwh=0.45,
        allow_mobile_charging=True,
        stations_chargers_rows=[
            ["Hub A", 8.0, 0.30, "CCS2", 50.0, "available"],
            ["Hub B", 12.0, 0.28, "Type2", 22.0, "occupied"],
        ],
        grid_capacity_kw=300.0,
        grid_current_load_kw=200.0,
        mobile_rows=[["available", 80.0, 40.0, 2, 10.0, 0.40]],
    )
    assert sc.driver_request.request_id == "req-custom-1"
    assert sc.driver_request.ev_id == "ev-custom-1"
    assert [s.station_id for s in sc.stations] == ["st-custom-1", "st-custom-2"]
    assert [s.chargers[0].charger_id for s in sc.stations] == ["chg-custom-1", "chg-custom-2"]
    assert sc.mobile_units[0].unit_id == "mob-custom-1"
