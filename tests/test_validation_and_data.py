"""Offline unit tests for SmartEV synthetic data and deterministic validation."""

import math
from dataclasses import replace
from pathlib import Path

from smartev import (
    Recommendation,
    generate_synthetic_scenario,
    load_scenario,
    validate_recommendation,
    validate_scenario,
)


SAMPLE_PATH = Path("data/scenarios/sample_scenario.json")


def test_deterministic_scenario_generation_and_loading():
    s1 = generate_synthetic_scenario(seed=42)
    s2 = generate_synthetic_scenario(seed=42)
    assert s1 == s2
    assert s1.is_synthetic is True

    loaded = load_scenario(SAMPLE_PATH)
    assert loaded == s1
    assert validate_scenario(loaded).is_valid is True


def test_valid_fixed_station_recommendation():
    scenario = load_scenario(SAMPLE_PATH)
    rec = Recommendation(
        option_type="fixed_station",
        station_id="st-alpha",
        charger_id="chg-alpha-1",
        requested_power_kw=40.0,
        estimated_energy_kwh=scenario.driver_request.required_energy_kwh,
    )
    result = validate_recommendation(scenario, rec)
    assert result.is_valid is True
    assert result.is_feasible is True
    assert result.reason_codes == ["FEASIBLE_FIXED_STATION"]


def test_unavailable_or_nonexistent_charger():
    scenario = load_scenario(SAMPLE_PATH)
    occupied_rec = Recommendation(
        option_type="fixed_station",
        station_id="st-alpha",
        charger_id="chg-alpha-2",
        requested_power_kw=20.0,
    )
    res_occupied = validate_recommendation(scenario, occupied_rec)
    assert res_occupied.is_feasible is False
    assert "CHARGER_UNAVAILABLE" in res_occupied.reason_codes

    missing_rec = Recommendation(
        option_type="fixed_station",
        station_id="st-alpha",
        charger_id="chg-does-not-exist",
        requested_power_kw=20.0,
    )
    res_missing = validate_recommendation(scenario, missing_rec)
    assert res_missing.is_valid is False
    assert res_missing.is_feasible is False
    assert "UNKNOWN_CHARGER_ID" in res_missing.reason_codes


def test_grid_headroom_exceeded():
    scenario = load_scenario(SAMPLE_PATH)
    # gz-central has capacity 200 kW and load 185 kW -> headroom 15 kW
    rec = Recommendation(
        option_type="fixed_station",
        station_id="st-beta",
        charger_id="chg-beta-1",
        requested_power_kw=30.0,
    )
    result = validate_recommendation(scenario, rec)
    assert result.is_valid is True
    assert result.is_feasible is False
    assert "GRID_HEADROOM_EXCEEDED" in result.reason_codes


def test_travel_reachability_failure():
    scenario = load_scenario(SAMPLE_PATH)
    tight_req = replace(scenario.driver_request, max_travel_time_min=5.0)
    tight_scenario = replace(scenario, driver_request=tight_req)

    rec = Recommendation(
        option_type="fixed_station",
        station_id="st-alpha",
        charger_id="chg-alpha-1",
        requested_power_kw=40.0,
    )
    result = validate_recommendation(tight_scenario, rec)
    assert result.is_feasible is False
    assert "TRAVEL_TIME_EXCEEDED" in result.reason_codes


def test_valid_mobile_unit_recommendation():
    scenario = load_scenario(SAMPLE_PATH)
    rec = Recommendation(
        option_type="mobile_unit",
        mobile_unit_id="mob-1",
        requested_power_kw=35.0,
        estimated_energy_kwh=scenario.driver_request.required_energy_kwh,
    )
    result = validate_recommendation(scenario, rec)
    assert result.is_valid is True
    assert result.is_feasible is True
    assert result.reason_codes == ["FEASIBLE_MOBILE_UNIT"]


def test_unavailable_mobile_unit():
    scenario = load_scenario(SAMPLE_PATH)
    rec = Recommendation(
        option_type="mobile_unit",
        mobile_unit_id="mob-2",
        requested_power_kw=25.0,
        estimated_energy_kwh=10.0,
    )
    result = validate_recommendation(scenario, rec)
    assert result.is_feasible is False
    assert "MOBILE_UNIT_UNAVAILABLE" in result.reason_codes


def test_insufficient_mobile_energy_or_capacity():
    scenario = load_scenario(SAMPLE_PATH)
    low_energy_unit = replace(scenario.mobile_units[0], remaining_energy_kwh=5.0)
    modified = replace(scenario, mobile_units=[low_energy_unit, scenario.mobile_units[1]])

    rec = Recommendation(
        option_type="mobile_unit",
        mobile_unit_id="mob-1",
        requested_power_kw=30.0,
        estimated_energy_kwh=scenario.driver_request.required_energy_kwh,
    )
    result = validate_recommendation(modified, rec)
    assert result.is_feasible is False
    assert "INSUFFICIENT_MOBILE_ENERGY" in result.reason_codes


def test_invalid_input_range_or_schema():
    scenario = load_scenario(SAMPLE_PATH)
    bad_req = replace(scenario.driver_request, current_soc_pct=-5.0)
    bad_scenario = replace(scenario, driver_request=bad_req)

    result = validate_scenario(bad_scenario)
    assert result.is_valid is False
    assert result.is_feasible is False
    assert "INVALID_CURRENT_SOC" in result.reason_codes


def test_explicit_defer_when_no_option_is_feasible():
    scenario = load_scenario(SAMPLE_PATH)
    impossible_req = replace(scenario.driver_request, max_travel_time_min=1.0)
    impossible_scenario = replace(scenario, driver_request=impossible_req)

    defer_rec = Recommendation(
        option_type="defer",
        rationale="No fixed station or mobile unit within 1.0 min travel time.",
    )
    result = validate_recommendation(impossible_scenario, defer_rec)
    assert result.is_valid is True
    assert result.is_feasible is True
    assert result.reason_codes == ["NO_FEASIBLE_OPTION_DEFER"]


def test_nan_and_infinity_rejected_in_scenario():
    scenario = load_scenario(SAMPLE_PATH)
    nan_req = replace(scenario.driver_request, battery_capacity_kwh=math.nan)
    res_nan = validate_scenario(replace(scenario, driver_request=nan_req))
    assert res_nan.is_valid is False
    assert "INVALID_BATTERY_CAPACITY" in res_nan.reason_codes

    inf_gz = replace(scenario.grid_zones[0], capacity_kw=math.inf)
    res_inf = validate_scenario(replace(scenario, grid_zones=[inf_gz, scenario.grid_zones[1]]))
    assert res_inf.is_valid is False
    assert "INVALID_GRID_CAPACITY" in res_inf.reason_codes


def test_duplicate_and_blank_ids_rejected():
    scenario = load_scenario(SAMPLE_PATH)
    blank_req = replace(scenario.driver_request, ev_id="   ", connector_type="")
    res_blank = validate_scenario(replace(scenario, driver_request=blank_req))
    assert res_blank.is_valid is False
    assert "INVALID_EV_ID" in res_blank.reason_codes
    assert "INVALID_CONNECTOR_TYPE" in res_blank.reason_codes

    dup_station = replace(scenario.stations[1], station_id=scenario.stations[0].station_id)
    res_dup = validate_scenario(replace(scenario, stations=[scenario.stations[0], dup_station]))
    assert res_dup.is_valid is False
    assert "DUPLICATE_STATION_ID" in res_dup.reason_codes


def test_invalid_direct_construction_status_and_slots_rejected():
    scenario = load_scenario(SAMPLE_PATH)
    bad_charger = replace(scenario.stations[0].chargers[0], status="broken")  # type: ignore[arg-type]
    bad_station = replace(scenario.stations[0], chargers=[bad_charger])
    res_chg = validate_scenario(replace(scenario, stations=[bad_station, scenario.stations[1]]))
    assert res_chg.is_valid is False
    assert "INVALID_CHARGER_STATUS" in res_chg.reason_codes

    bad_mobile = replace(scenario.mobile_units[0], status="unknown", remaining_service_slots=1.5)  # type: ignore[arg-type]
    res_mob = validate_scenario(replace(scenario, mobile_units=[bad_mobile, scenario.mobile_units[1]]))
    assert res_mob.is_valid is False
    assert "INVALID_MOBILE_UNIT_STATUS" in res_mob.reason_codes
    assert "INVALID_MOBILE_SLOTS" in res_mob.reason_codes


def test_non_finite_negative_and_conflicting_recommendation_fields_rejected():
    scenario = load_scenario(SAMPLE_PATH)
    res_nan = validate_recommendation(
        scenario,
        Recommendation(
            option_type="fixed_station",
            station_id="st-alpha",
            charger_id="chg-alpha-1",
            requested_power_kw=math.nan,
        ),
    )
    assert res_nan.is_valid is False
    assert "NON_FINITE_RECOMMENDATION_VALUE" in res_nan.reason_codes

    res_neg = validate_recommendation(
        scenario,
        Recommendation(
            option_type="fixed_station",
            station_id="st-alpha",
            charger_id="chg-alpha-1",
            requested_power_kw=-10.0,
        ),
    )
    assert res_neg.is_valid is False
    assert "NEGATIVE_RECOMMENDATION_VALUE" in res_neg.reason_codes

    res_conflict = validate_recommendation(
        scenario,
        Recommendation(
            option_type="fixed_station",
            station_id="st-alpha",
            charger_id="chg-alpha-1",
            mobile_unit_id="mob-1",
            requested_power_kw=30.0,
        ),
    )
    assert res_conflict.is_valid is False
    assert "CONFLICTING_RECOMMENDATION_FIELDS" in res_conflict.reason_codes


def test_unknown_and_non_string_connector_types_rejected():
    scenario = load_scenario(SAMPLE_PATH)

    bad_req = replace(scenario.driver_request, connector_type="CHAdeMO")
    res_req = validate_scenario(replace(scenario, driver_request=bad_req))
    assert res_req.is_valid is False
    assert "INVALID_CONNECTOR_TYPE" in res_req.reason_codes

    bad_chg = replace(scenario.stations[0].chargers[0], connector_type="NACS")
    bad_station = replace(scenario.stations[0], chargers=[bad_chg])
    res_chg = validate_scenario(replace(scenario, stations=[bad_station, scenario.stations[1]]))
    assert res_chg.is_valid is False
    assert "INVALID_CONNECTOR_TYPE" in res_chg.reason_codes

    non_str_req = replace(scenario.driver_request, connector_type=123)  # type: ignore[arg-type]
    res_non_str = validate_scenario(replace(scenario, driver_request=non_str_req))
    assert res_non_str.is_valid is False
    assert "INVALID_CONNECTOR_TYPE" in res_non_str.reason_codes


def test_supported_but_mismatched_connector_remains_infeasible():
    scenario = load_scenario(SAMPLE_PATH)
    # Request asks for Type2, while chg-alpha-1 is CCS2 (both supported, but mismatched).
    type2_req = replace(scenario.driver_request, connector_type="Type2")
    modified = replace(scenario, driver_request=type2_req)

    rec = Recommendation(
        option_type="fixed_station",
        station_id="st-alpha",
        charger_id="chg-alpha-1",
        requested_power_kw=22.0,
    )
    result = validate_recommendation(modified, rec)
    assert result.is_valid is True
    assert result.is_feasible is False
    assert "CONNECTOR_MISMATCH" in result.reason_codes
