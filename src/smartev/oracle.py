"""Deterministic baseline oracle for enumerating feasible SmartEV outcomes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from smartev.models import Recommendation, Scenario
from smartev.validation import validate_recommendation, validate_scenario

OracleStatus = Literal["recommendation", "defer", "invalid_input"]


@dataclass(frozen=True)
class OracleResult:
    """Deterministic enumeration of all hard-feasible options for a scenario."""

    scenario_valid: bool
    expected_status: OracleStatus
    accepted_recommendations: list[Recommendation] = field(default_factory=list)
    reason_codes: list[str] = field(default_factory=list)


def solve_scenario_oracle(scenario: Scenario) -> OracleResult:
    """Enumerate all feasible recommendations or return explicit defer/invalid_input."""
    scenario_check = validate_scenario(scenario)
    if not scenario_check.is_valid:
        return OracleResult(
            scenario_valid=False,
            expected_status="invalid_input",
            accepted_recommendations=[],
            reason_codes=scenario_check.reason_codes,
        )

    req = scenario.driver_request
    grid_map = {gz.grid_zone_id: gz for gz in scenario.grid_zones}
    feasible: list[Recommendation] = []

    for st in scenario.stations:
        gz = grid_map.get(st.grid_zone_id)
        if gz is None:
            continue
        for chg in st.chargers:
            power_kw = min(chg.max_power_kw, req.max_charge_power_kw, gz.headroom_kw)
            if power_kw <= 0.0:
                continue
            candidate = Recommendation(
                option_type="fixed_station",
                station_id=st.station_id,
                charger_id=chg.charger_id,
                requested_power_kw=round(power_kw, 4),
                estimated_energy_kwh=req.required_energy_kwh,
                rationale=f"Feasible fixed charger {chg.charger_id} at {st.station_id}.",
            )
            if validate_recommendation(scenario, candidate).is_feasible:
                feasible.append(candidate)

    for mu in scenario.mobile_units:
        power_kw = min(mu.max_power_kw, req.max_charge_power_kw)
        if power_kw <= 0.0:
            continue
        candidate = Recommendation(
            option_type="mobile_unit",
            mobile_unit_id=mu.unit_id,
            requested_power_kw=round(power_kw, 4),
            estimated_energy_kwh=req.required_energy_kwh,
            rationale=f"Feasible mobile unit {mu.unit_id}.",
        )
        if validate_recommendation(scenario, candidate).is_feasible:
            feasible.append(candidate)

    if feasible:
        return OracleResult(
            scenario_valid=True,
            expected_status="recommendation",
            accepted_recommendations=feasible,
            reason_codes=["FEASIBLE_OPTIONS_FOUND"],
        )

    defer_rec = Recommendation(
        option_type="defer",
        rationale="No feasible fixed-station or mobile-unit option satisfies all hard constraints.",
    )
    return OracleResult(
        scenario_valid=True,
        expected_status="defer",
        accepted_recommendations=[defer_rec],
        reason_codes=["NO_FEASIBLE_OPTION_DEFER"],
    )
