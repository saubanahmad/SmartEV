"""Offline regression tests for SmartEV Version 2 reliability improvements."""

from __future__ import annotations

from smartev.agents import SchedulingDecisionContract
from smartev.data import load_scenario
from smartev.workflows import CrewConfig, build_multi_agent_workflow, run_workflow


def test_scheduling_contract_normalizes_null_option_type_for_refusal() -> None:
    contract = SchedulingDecisionContract.model_validate(
        {
            "disposition": "out_of_scope",
            "option_type": "null",
            "station_id": "null",
            "charger_id": "null",
            "mobile_unit_id": "null",
            "requested_power_kw": 0.0,
            "estimated_energy_kwh": 0.0,
            "rationale": "Live booking is outside synthetic scope.",
        }
    )
    assert contract.disposition == "out_of_scope"
    assert contract.option_type is None
    assert contract.station_id is None


def test_run_workflow_retries_transient_503_and_succeeds() -> None:
    scenario = load_scenario("data/scenarios/sample_scenario.json")
    st = scenario.stations[0]
    chg = st.chargers[0]
    wf = build_multi_agent_workflow(
        scenario,
        user_request_text="Find a charger.",
        config=CrewConfig(model="gemini/gemini-3.5-flash-lite"),
    )
    calls = {"n": 0}

    def flaky_runner(_wf, _sc):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("503 UNAVAILABLE: high demand")
        return SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id=st.station_id,
            charger_id=chg.charger_id,
            requested_power_kw=min(scenario.driver_request.max_charge_power_kw, chg.max_power_kw),
            estimated_energy_kwh=20.0,
            rationale="Recommended feasible station after retry.",
        )

    res = run_workflow(wf, scenario, runner=flaky_runner)
    assert calls["n"] == 2
    assert res.status == "success"
    assert res.metadata.get("api_retries") == 1


def test_validator_feedback_accepts_corrected_recommendation() -> None:
    scenario = load_scenario("data/scenarios/sample_scenario.json")
    st = scenario.stations[0]
    chg = st.chargers[0]
    wf = build_multi_agent_workflow(
        scenario,
        user_request_text="Find a feasible charger.",
        config=CrewConfig(model="gemini/gemini-3.5-flash-lite"),
    )
    calls = {"n": 0}

    def correcting_runner(cur_wf, _sc):
        calls["n"] += 1
        if calls["n"] == 1:
            return SchedulingDecisionContract(
                disposition="recommendation",
                option_type="fixed_station",
                station_id="nonexistent-station",
                charger_id="nonexistent-charger",
                requested_power_kw=50.0,
                estimated_energy_kwh=20.0,
                rationale="Initial invalid guess.",
            )
        assert "VALIDATOR FEEDBACK" in cur_wf.tasks[-1].description
        return SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id=st.station_id,
            charger_id=chg.charger_id,
            requested_power_kw=min(scenario.driver_request.max_charge_power_kw, chg.max_power_kw),
            estimated_energy_kwh=20.0,
            rationale="Corrected to feasible station.",
        )

    res = run_workflow(wf, scenario, runner=correcting_runner, enable_validator_feedback=True)
    assert calls["n"] == 2
    assert res.status == "success"
    assert res.metadata.get("first_attempt_feasible") is False
    assert res.metadata.get("correction_attempted") is True
    assert res.metadata.get("correction_succeeded") is True


def test_validator_feedback_rejects_when_still_invalid() -> None:
    scenario = load_scenario("data/scenarios/sample_scenario.json")
    wf = build_multi_agent_workflow(
        scenario,
        user_request_text="Find a feasible charger.",
        config=CrewConfig(model="gemini/gemini-3.5-flash-lite"),
    )
    calls = {"n": 0}

    def always_invalid_runner(_cur_wf, _sc):
        calls["n"] += 1
        return SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="nonexistent-station",
            charger_id="nonexistent-charger",
            requested_power_kw=50.0,
            estimated_energy_kwh=20.0,
            rationale="Still invalid.",
        )

    res = run_workflow(wf, scenario, runner=always_invalid_runner, enable_validator_feedback=True)
    assert calls["n"] == 2
    assert res.status == "validation_failed"
    assert res.metadata.get("correction_attempted") is True
    assert res.metadata.get("correction_succeeded") is False


def test_shared_rate_limiter_and_daily_quota_stop() -> None:
    import pytest
    from smartev.rate_limit import DailyQuotaExhaustedError, RollingRateLimiter, call_with_retry

    sleeps: list[float] = []
    now = {"t": 100.0}

    def fake_now() -> float:
        return now["t"]

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        now["t"] += sec

    limiter = RollingRateLimiter(max_rpm=2, window_seconds=60.0)
    assert limiter.wait_if_needed(sleep_fn=fake_sleep, now_fn=fake_now) == 0.0
    assert limiter.wait_if_needed(sleep_fn=fake_sleep, now_fn=fake_now) == 0.0
    waited = limiter.wait_if_needed(sleep_fn=fake_sleep, now_fn=fake_now)
    assert waited > 59.0

    with pytest.raises(DailyQuotaExhaustedError):
        call_with_retry(
            lambda: (_ for _ in ()).throw(RuntimeError("429 GenerateRequestsPerDay exceeded")),
            limiter=None,
            sleep_fn=fake_sleep,
        )
