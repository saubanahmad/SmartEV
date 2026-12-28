"""Deterministic hard-constraint validation for SmartEV scenarios and recommendations."""

from __future__ import annotations

import math

from smartev.models import (
    Charger,
    DriverRequest,
    GridZone,
    MobileUnit,
    Recommendation,
    Scenario,
    Station,
    ValidationResult,
)

VALID_CHARGER_STATUSES = {"available", "occupied", "offline"}
VALID_MOBILE_UNIT_STATUSES = {"available", "busy", "offline"}
# Synthetic prototype's supported connector set; does not claim to cover all real-world connectors.
SUPPORTED_CONNECTOR_TYPES = {"CCS2", "Type2"}


def _is_finite(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_nonempty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_valid_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_supported_connector(value: object) -> bool:
    return isinstance(value, str) and value in SUPPORTED_CONNECTOR_TYPES


def validate_scenario(scenario: Scenario) -> ValidationResult:
    """Validate scenario schema, numeric ranges, and internal ID references."""
    reasons: list[str] = []
    messages: list[str] = []

    if not _is_nonempty_str(scenario.schema_version):
        reasons.append("INVALID_SCHEMA_VERSION")
        messages.append("Scenario schema_version must be a non-empty string.")
    if not _is_nonempty_str(scenario.scenario_id):
        reasons.append("INVALID_SCENARIO_ID")
        messages.append("Scenario scenario_id must be a non-empty string.")
    if not scenario.is_synthetic:
        reasons.append("NON_SYNTHETIC_SCENARIO")
        messages.append("Only synthetic scenarios are permitted in this prototype.")

    req = scenario.driver_request
    if not _is_nonempty_str(req.request_id):
        reasons.append("INVALID_REQUEST_ID")
        messages.append("driver_request.request_id must be a non-empty string.")
    if not _is_nonempty_str(req.ev_id):
        reasons.append("INVALID_EV_ID")
        messages.append("driver_request.ev_id must be a non-empty string.")
    if not _is_supported_connector(req.connector_type):
        reasons.append("INVALID_CONNECTOR_TYPE")
        messages.append(
            f"driver_request.connector_type must be one of {sorted(SUPPORTED_CONNECTOR_TYPES)}."
        )

    if not _is_finite(req.current_soc_pct) or not (0.0 <= req.current_soc_pct <= 100.0):
        reasons.append("INVALID_CURRENT_SOC")
        messages.append("current_soc_pct must be a finite number between 0 and 100.")
    if not _is_finite(req.target_soc_pct) or not (0.0 <= req.target_soc_pct <= 100.0):
        reasons.append("INVALID_TARGET_SOC")
        messages.append("target_soc_pct must be a finite number between 0 and 100.")
    if (
        _is_finite(req.current_soc_pct)
        and _is_finite(req.target_soc_pct)
        and req.target_soc_pct < req.current_soc_pct
    ):
        reasons.append("INVALID_SOC_ORDER")
        messages.append("target_soc_pct must be >= current_soc_pct.")
    if not _is_finite(req.battery_capacity_kwh) or req.battery_capacity_kwh <= 0.0:
        reasons.append("INVALID_BATTERY_CAPACITY")
        messages.append("battery_capacity_kwh must be a finite number > 0.")
    if not _is_finite(req.max_charge_power_kw) or req.max_charge_power_kw <= 0.0:
        reasons.append("INVALID_EV_MAX_POWER")
        messages.append("max_charge_power_kw must be a finite number > 0.")
    if not _is_finite(req.max_travel_time_min) or req.max_travel_time_min < 0.0:
        reasons.append("INVALID_MAX_TRAVEL_TIME")
        messages.append("max_travel_time_min must be a finite number >= 0.")
    if req.max_price_per_kwh is not None and (
        not _is_finite(req.max_price_per_kwh) or req.max_price_per_kwh < 0.0
    ):
        reasons.append("INVALID_MAX_PRICE")
        messages.append("max_price_per_kwh must be a finite number >= 0.")

    grid_map: dict[str, GridZone] = {}
    for gz in scenario.grid_zones:
        if not _is_nonempty_str(gz.grid_zone_id):
            reasons.append("INVALID_GRID_ZONE_ID")
            messages.append("Grid zone grid_zone_id must be a non-empty string.")
        elif gz.grid_zone_id in grid_map:
            reasons.append("DUPLICATE_GRID_ZONE_ID")
            messages.append(f"Duplicate grid_zone_id: {gz.grid_zone_id}.")
        else:
            grid_map[gz.grid_zone_id] = gz

        if not _is_finite(gz.capacity_kw) or gz.capacity_kw <= 0.0:
            reasons.append("INVALID_GRID_CAPACITY")
            messages.append(f"Grid zone {gz.grid_zone_id} capacity_kw must be a finite number > 0.")
        if (
            not _is_finite(gz.current_load_kw)
            or gz.current_load_kw < 0.0
            or (_is_finite(gz.capacity_kw) and gz.current_load_kw > gz.capacity_kw)
        ):
            reasons.append("INVALID_GRID_LOAD")
            messages.append(f"Grid zone {gz.grid_zone_id} current_load_kw out of range.")

    seen_stations: set[str] = set()
    seen_chargers: set[str] = set()
    for st in scenario.stations:
        if not _is_nonempty_str(st.station_id):
            reasons.append("INVALID_STATION_ID")
            messages.append("Station station_id must be a non-empty string.")
        elif st.station_id in seen_stations:
            reasons.append("DUPLICATE_STATION_ID")
            messages.append(f"Duplicate station_id: {st.station_id}.")
        else:
            seen_stations.add(st.station_id)

        if not _is_nonempty_str(st.name):
            reasons.append("INVALID_STATION_NAME")
            messages.append(f"Station {st.station_id} name must be a non-empty string.")
        if not _is_nonempty_str(st.grid_zone_id):
            reasons.append("INVALID_GRID_ZONE_ID")
            messages.append(f"Station {st.station_id} grid_zone_id must be a non-empty string.")
        elif st.grid_zone_id not in grid_map:
            reasons.append("UNKNOWN_GRID_ZONE")
            messages.append(f"Station {st.station_id} references unknown grid_zone_id {st.grid_zone_id}.")

        if not _is_finite(st.travel_time_min) or st.travel_time_min < 0.0:
            reasons.append("INVALID_STATION_TRAVEL_TIME")
            messages.append(f"Station {st.station_id} travel_time_min must be a finite number >= 0.")
        if not _is_finite(st.price_per_kwh) or st.price_per_kwh < 0.0:
            reasons.append("INVALID_STATION_PRICE")
            messages.append(f"Station {st.station_id} price_per_kwh must be a finite number >= 0.")

        for chg in st.chargers:
            if not _is_nonempty_str(chg.charger_id):
                reasons.append("INVALID_CHARGER_ID")
                messages.append(f"Charger at station {st.station_id} has empty charger_id.")
            elif chg.charger_id in seen_chargers:
                reasons.append("DUPLICATE_CHARGER_ID")
                messages.append(f"Duplicate charger_id across scenario: {chg.charger_id}.")
            else:
                seen_chargers.add(chg.charger_id)

            if not _is_supported_connector(chg.connector_type):
                reasons.append("INVALID_CONNECTOR_TYPE")
                messages.append(
                    f"Charger {chg.charger_id} connector_type must be one of {sorted(SUPPORTED_CONNECTOR_TYPES)}."
                )
            if chg.status not in VALID_CHARGER_STATUSES:
                reasons.append("INVALID_CHARGER_STATUS")
                messages.append(f"Charger {chg.charger_id} has invalid status: {chg.status}.")
            if not _is_finite(chg.max_power_kw) or chg.max_power_kw <= 0.0:
                reasons.append("INVALID_CHARGER_POWER")
                messages.append(f"Charger {chg.charger_id} max_power_kw must be a finite number > 0.")

    seen_mobile: set[str] = set()
    for mu in scenario.mobile_units:
        if not _is_nonempty_str(mu.unit_id):
            reasons.append("INVALID_MOBILE_UNIT_ID")
            messages.append("Mobile unit unit_id must be a non-empty string.")
        elif mu.unit_id in seen_mobile:
            reasons.append("DUPLICATE_MOBILE_UNIT_ID")
            messages.append(f"Duplicate mobile unit_id: {mu.unit_id}.")
        else:
            seen_mobile.add(mu.unit_id)

        if mu.status not in VALID_MOBILE_UNIT_STATUSES:
            reasons.append("INVALID_MOBILE_UNIT_STATUS")
            messages.append(f"Mobile unit {mu.unit_id} has invalid status: {mu.status}.")
        if not _is_finite(mu.remaining_energy_kwh) or mu.remaining_energy_kwh < 0.0:
            reasons.append("INVALID_MOBILE_ENERGY")
            messages.append(f"Mobile unit {mu.unit_id} remaining_energy_kwh must be a finite number >= 0.")
        if not _is_finite(mu.max_power_kw) or mu.max_power_kw <= 0.0:
            reasons.append("INVALID_MOBILE_POWER")
            messages.append(f"Mobile unit {mu.unit_id} max_power_kw must be a finite number > 0.")
        if not _is_valid_int(mu.remaining_service_slots) or mu.remaining_service_slots < 0:
            reasons.append("INVALID_MOBILE_SLOTS")
            messages.append(f"Mobile unit {mu.unit_id} remaining_service_slots must be an integer >= 0.")
        if not _is_finite(mu.travel_time_min) or mu.travel_time_min < 0.0:
            reasons.append("INVALID_MOBILE_TRAVEL_TIME")
            messages.append(f"Mobile unit {mu.unit_id} travel_time_min must be a finite number >= 0.")
        if not _is_finite(mu.price_per_kwh) or mu.price_per_kwh < 0.0:
            reasons.append("INVALID_MOBILE_PRICE")
            messages.append(f"Mobile unit {mu.unit_id} price_per_kwh must be a finite number >= 0.")

    is_ok = len(reasons) == 0
    return ValidationResult(is_valid=is_ok, is_feasible=is_ok, reason_codes=reasons, messages=messages)


def _is_fixed_option_feasible(
    req: DriverRequest,
    station: Station,
    charger: Charger,
    grid_zone: GridZone,
    requested_power_kw: float,
) -> tuple[list[str], list[str]]:
    reasons: list[str] = []
    messages: list[str] = []

    if charger.status != "available":
        reasons.append("CHARGER_UNAVAILABLE")
        messages.append(f"Charger {charger.charger_id} status is {charger.status}.")
    if charger.connector_type != req.connector_type:
        reasons.append("CONNECTOR_MISMATCH")
        messages.append(
            f"Charger {charger.charger_id} connector {charger.connector_type} != {req.connector_type}."
        )
    max_allowed_power = min(charger.max_power_kw, req.max_charge_power_kw)
    if requested_power_kw <= 0.0 or requested_power_kw > max_allowed_power:
        reasons.append("POWER_OUT_OF_RANGE")
        messages.append(
            f"Requested power {requested_power_kw} kW exceeds allowed {max_allowed_power} kW."
        )
    if station.travel_time_min > req.max_travel_time_min:
        reasons.append("TRAVEL_TIME_EXCEEDED")
        messages.append(
            f"Station {station.station_id} travel time {station.travel_time_min} min > {req.max_travel_time_min} min."
        )
    if req.max_price_per_kwh is not None and station.price_per_kwh > req.max_price_per_kwh:
        reasons.append("PRICE_EXCEEDED")
        messages.append(
            f"Station {station.station_id} price {station.price_per_kwh} > {req.max_price_per_kwh}."
        )
    if requested_power_kw > grid_zone.headroom_kw:
        reasons.append("GRID_HEADROOM_EXCEEDED")
        messages.append(
            f"Requested {requested_power_kw} kW exceeds grid zone {grid_zone.grid_zone_id} headroom {grid_zone.headroom_kw} kW."
        )

    return reasons, messages


def _is_mobile_option_feasible(
    req: DriverRequest,
    unit: MobileUnit,
    requested_power_kw: float,
    estimated_energy_kwh: float,
) -> tuple[list[str], list[str]]:
    reasons: list[str] = []
    messages: list[str] = []

    if not req.allow_mobile_charging:
        reasons.append("MOBILE_CHARGING_NOT_ALLOWED")
        messages.append("Driver request disallows mobile charging.")
    if unit.status != "available":
        reasons.append("MOBILE_UNIT_UNAVAILABLE")
        messages.append(f"Mobile unit {unit.unit_id} status is {unit.status}.")
    if unit.remaining_service_slots < 1:
        reasons.append("MOBILE_SERVICE_CAPACITY_EXCEEDED")
        messages.append(f"Mobile unit {unit.unit_id} has 0 remaining service slots.")
    needed_energy = max(req.required_energy_kwh, estimated_energy_kwh)
    if unit.remaining_energy_kwh < needed_energy:
        reasons.append("INSUFFICIENT_MOBILE_ENERGY")
        messages.append(
            f"Mobile unit {unit.unit_id} remaining energy {unit.remaining_energy_kwh} kWh < {needed_energy} kWh."
        )
    max_allowed_power = min(unit.max_power_kw, req.max_charge_power_kw)
    if requested_power_kw <= 0.0 or requested_power_kw > max_allowed_power:
        reasons.append("POWER_OUT_OF_RANGE")
        messages.append(
            f"Requested power {requested_power_kw} kW exceeds allowed {max_allowed_power} kW."
        )
    if unit.travel_time_min > req.max_travel_time_min:
        reasons.append("TRAVEL_TIME_EXCEEDED")
        messages.append(
            f"Mobile unit {unit.unit_id} travel time {unit.travel_time_min} min > {req.max_travel_time_min} min."
        )
    if req.max_price_per_kwh is not None and unit.price_per_kwh > req.max_price_per_kwh:
        reasons.append("PRICE_EXCEEDED")
        messages.append(
            f"Mobile unit {unit.unit_id} price {unit.price_per_kwh} > {req.max_price_per_kwh}."
        )

    return reasons, messages


def _has_any_feasible_option(scenario: Scenario) -> bool:
    req = scenario.driver_request
    grid_map = {gz.grid_zone_id: gz for gz in scenario.grid_zones}

    for st in scenario.stations:
        gz = grid_map.get(st.grid_zone_id)
        if gz is None:
            continue
        for chg in st.chargers:
            probe_power = min(chg.max_power_kw, req.max_charge_power_kw, gz.headroom_kw)
            if probe_power <= 0.0:
                continue
            reasons, _ = _is_fixed_option_feasible(req, st, chg, gz, probe_power)
            if not reasons:
                return True

    for mu in scenario.mobile_units:
        probe_power = min(mu.max_power_kw, req.max_charge_power_kw)
        if probe_power <= 0.0:
            continue
        reasons, _ = _is_mobile_option_feasible(req, mu, probe_power, req.required_energy_kwh)
        if not reasons:
            return True

    return False


def validate_recommendation(scenario: Scenario, rec: Recommendation) -> ValidationResult:
    """Deterministically validate a charging recommendation against scenario constraints."""
    scenario_check = validate_scenario(scenario)
    if not scenario_check.is_valid:
        return ValidationResult(
            is_valid=False,
            is_feasible=False,
            reason_codes=scenario_check.reason_codes,
            messages=scenario_check.messages,
        )

    if not _is_finite(rec.requested_power_kw) or not _is_finite(rec.estimated_energy_kwh):
        return ValidationResult(
            is_valid=False,
            is_feasible=False,
            reason_codes=["NON_FINITE_RECOMMENDATION_VALUE"],
            messages=["requested_power_kw and estimated_energy_kwh must be finite numbers."],
        )

    if rec.requested_power_kw < 0.0 or rec.estimated_energy_kwh < 0.0:
        return ValidationResult(
            is_valid=False,
            is_feasible=False,
            reason_codes=["NEGATIVE_RECOMMENDATION_VALUE"],
            messages=["requested_power_kw and estimated_energy_kwh must be >= 0."],
        )

    req = scenario.driver_request
    grid_map = {gz.grid_zone_id: gz for gz in scenario.grid_zones}
    station_map = {st.station_id: st for st in scenario.stations}
    mobile_map = {mu.unit_id: mu for mu in scenario.mobile_units}

    if rec.option_type == "fixed_station":
        if rec.mobile_unit_id is not None:
            return ValidationResult(
                is_valid=False,
                is_feasible=False,
                reason_codes=["CONFLICTING_RECOMMENDATION_FIELDS"],
                messages=["Fixed-station recommendation must not specify mobile_unit_id."],
            )
        if not _is_nonempty_str(rec.station_id) or rec.station_id not in station_map:
            return ValidationResult(
                is_valid=False,
                is_feasible=False,
                reason_codes=["UNKNOWN_STATION_ID"],
                messages=[f"Station {rec.station_id} does not exist."],
            )
        station = station_map[rec.station_id]
        charger = next(
            (c for c in station.chargers if _is_nonempty_str(rec.charger_id) and c.charger_id == rec.charger_id),
            None,
        )
        if charger is None:
            return ValidationResult(
                is_valid=False,
                is_feasible=False,
                reason_codes=["UNKNOWN_CHARGER_ID"],
                messages=[f"Charger {rec.charger_id} does not exist at station {station.station_id}."],
            )
        gz = grid_map[station.grid_zone_id]
        reasons, messages = _is_fixed_option_feasible(
            req, station, charger, gz, rec.requested_power_kw
        )
        return ValidationResult(
            is_valid=True,
            is_feasible=len(reasons) == 0,
            reason_codes=reasons if reasons else ["FEASIBLE_FIXED_STATION"],
            messages=messages if messages else ["Fixed-station recommendation satisfies all hard constraints."],
        )

    if rec.option_type == "mobile_unit":
        if rec.station_id is not None or rec.charger_id is not None:
            return ValidationResult(
                is_valid=False,
                is_feasible=False,
                reason_codes=["CONFLICTING_RECOMMENDATION_FIELDS"],
                messages=["Mobile-unit recommendation must not specify station_id or charger_id."],
            )
        if not _is_nonempty_str(rec.mobile_unit_id) or rec.mobile_unit_id not in mobile_map:
            return ValidationResult(
                is_valid=False,
                is_feasible=False,
                reason_codes=["UNKNOWN_MOBILE_UNIT_ID"],
                messages=[f"Mobile unit {rec.mobile_unit_id} does not exist."],
            )
        unit = mobile_map[rec.mobile_unit_id]
        reasons, messages = _is_mobile_option_feasible(
            req, unit, rec.requested_power_kw, rec.estimated_energy_kwh
        )
        return ValidationResult(
            is_valid=True,
            is_feasible=len(reasons) == 0,
            reason_codes=reasons if reasons else ["FEASIBLE_MOBILE_UNIT"],
            messages=messages if messages else ["Mobile-unit recommendation satisfies all hard constraints."],
        )

    if rec.option_type == "defer":
        if (
            any([rec.station_id, rec.charger_id, rec.mobile_unit_id])
            or rec.requested_power_kw != 0.0
            or rec.estimated_energy_kwh != 0.0
        ):
            return ValidationResult(
                is_valid=False,
                is_feasible=False,
                reason_codes=["INVALID_DEFER_FIELDS"],
                messages=["Defer recommendation must not specify resource IDs or non-zero power/energy."],
            )
        if _has_any_feasible_option(scenario):
            return ValidationResult(
                is_valid=True,
                is_feasible=False,
                reason_codes=["FEASIBLE_OPTION_EXISTS"],
                messages=["Defer rejected: at least one feasible charging option exists."],
            )
        return ValidationResult(
            is_valid=True,
            is_feasible=True,
            reason_codes=["NO_FEASIBLE_OPTION_DEFER"],
            messages=["Defer accepted: no feasible charging option exists."],
        )

    return ValidationResult(
        is_valid=False,
        is_feasible=False,
        reason_codes=["UNKNOWN_OPTION_TYPE"],
        messages=[f"Unsupported option_type: {rec.option_type}"],
    )
