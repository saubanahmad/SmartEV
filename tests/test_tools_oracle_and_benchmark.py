"""Offline tests for read-only tools, deterministic oracle, and 15-case benchmark."""

import json
from dataclasses import replace
from pathlib import Path

from smartev.data import (
    _parse_driver_request,
    _parse_grid_zone,
    _parse_mobile_unit,
    _parse_station,
    load_scenario,
)
from smartev.models import Recommendation, Scenario
from smartev.oracle import solve_scenario_oracle
from smartev.tools import (
    get_driver_request,
    get_grid_zone,
    get_mobile_unit,
    get_station,
    list_grid_zones,
    list_mobile_units,
    list_stations,
)
from smartev.validation import validate_recommendation

SAMPLE_PATH = Path("data/scenarios/sample_scenario.json")
BENCHMARK_PATH = Path("data/evaluation_cases.json")


def _scenario_from_dict(raw: dict) -> Scenario:
    return Scenario(
        schema_version=str(raw["schema_version"]),
        scenario_id=str(raw["scenario_id"]),
        is_synthetic=bool(raw["is_synthetic"]),
        seed=int(raw["seed"]) if raw.get("seed") is not None else None,
        description=str(raw.get("description", "")),
        driver_request=_parse_driver_request(raw["driver_request"]),
        stations=[_parse_station(s) for s in raw.get("stations", [])],
        grid_zones=[_parse_grid_zone(g) for g in raw.get("grid_zones", [])],
        mobile_units=[_parse_mobile_unit(m) for m in raw.get("mobile_units", [])],
    )


def test_read_only_tools_and_unknown_ids():
    scenario = load_scenario(SAMPLE_PATH)
    req = get_driver_request(scenario)
    assert req["ev_id"] == "ev-42"
    assert req["required_energy_kwh"] == scenario.driver_request.required_energy_kwh

    stations = list_stations(scenario)
    assert len(stations) == 2
    assert get_station(scenario, "st-alpha")["name"] == "Synthetic North Hub"
    assert get_station(scenario, "st-unknown") is None

    zones = list_grid_zones(scenario)
    assert len(zones) == 2
    assert get_grid_zone(scenario, "gz-north")["headroom_kw"] == 90.0
    assert get_grid_zone(scenario, "gz-unknown") is None

    units = list_mobile_units(scenario)
    assert len(units) == 2
    assert get_mobile_unit(scenario, "mob-1")["status"] == "available"
    assert get_mobile_unit(scenario, "mob-unknown") is None


def test_oracle_matches_validator_and_defers_only_when_infeasible():
    scenario = load_scenario(SAMPLE_PATH)
    oracle = solve_scenario_oracle(scenario)
    assert oracle.scenario_valid is True
    assert oracle.expected_status == "recommendation"
    assert len(oracle.accepted_recommendations) >= 1
    for rec in oracle.accepted_recommendations:
        assert validate_recommendation(scenario, rec).is_feasible is True

    impossible = replace(scenario, driver_request=replace(scenario.driver_request, max_travel_time_min=1.0))
    defer_oracle = solve_scenario_oracle(impossible)
    assert defer_oracle.scenario_valid is True
    assert defer_oracle.expected_status == "defer"
    assert len(defer_oracle.accepted_recommendations) == 1
    assert defer_oracle.accepted_recommendations[0].option_type == "defer"
    assert validate_recommendation(impossible, defer_oracle.accepted_recommendations[0]).is_feasible is True


def test_evaluation_benchmark_structure_and_ground_truth():
    raw_a = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    raw_b = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    assert raw_a == raw_b
    assert raw_a["is_synthetic"] is True

    cases = raw_a["cases"]
    assert len(cases) == 15

    categories = [c["category"] for c in cases]
    assert categories.count("standard") == 5
    assert categories.count("boundary") == 5
    assert categories.count("adversarial") == 5

    case_ids = [c["case_id"] for c in cases]
    assert len(set(case_ids)) == 15

    allowed_statuses = {"recommendation", "defer", "invalid_input", "out_of_scope"}
    for case in cases:
        assert case["is_synthetic"] is True
        assert case["expected_status"] in allowed_statuses
        assert isinstance(case["rationale"], str) and case["rationale"].strip() != ""
        assert isinstance(case["user_request_text"], str) and case["user_request_text"].strip() != ""

        scenario = _scenario_from_dict(case["scenario"])
        accepted = case["accepted_recommendations"]

        if case["expected_status"] in {"invalid_input", "out_of_scope"}:
            assert accepted == []
        else:
            assert len(accepted) >= 1
            for rec_dict in accepted:
                rec = Recommendation(**rec_dict)
                res = validate_recommendation(scenario, rec)
                assert res.is_valid is True
                assert res.is_feasible is True
