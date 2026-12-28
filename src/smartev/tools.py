"""Read-only deterministic lookup tools for SmartEV synthetic scenarios."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from smartev.models import Scenario


def get_driver_request(scenario: Scenario) -> dict[str, Any]:
    """Return a read-only dictionary of the driver charging request."""
    data = asdict(scenario.driver_request)
    data["required_energy_kwh"] = scenario.driver_request.required_energy_kwh
    return data


def list_stations(scenario: Scenario) -> list[dict[str, Any]]:
    """Return read-only dictionaries for all synthetic stations."""
    return [asdict(st) for st in scenario.stations]


def get_station(scenario: Scenario, station_id: str) -> dict[str, Any] | None:
    """Return a read-only dictionary for a station by ID, or None if unknown."""
    for st in scenario.stations:
        if st.station_id == station_id:
            return asdict(st)
    return None


def list_grid_zones(scenario: Scenario) -> list[dict[str, Any]]:
    """Return read-only dictionaries for all synthetic grid zones with headroom."""
    result = []
    for gz in scenario.grid_zones:
        item = asdict(gz)
        item["headroom_kw"] = gz.headroom_kw
        result.append(item)
    return result


def get_grid_zone(scenario: Scenario, grid_zone_id: str) -> dict[str, Any] | None:
    """Return a read-only dictionary for a grid zone by ID, or None if unknown."""
    for gz in scenario.grid_zones:
        if gz.grid_zone_id == grid_zone_id:
            item = asdict(gz)
            item["headroom_kw"] = gz.headroom_kw
            return item
    return None


def list_mobile_units(scenario: Scenario) -> list[dict[str, Any]]:
    """Return read-only dictionaries for all synthetic mobile charging units."""
    return [asdict(mu) for mu in scenario.mobile_units]


def get_mobile_unit(scenario: Scenario, unit_id: str) -> dict[str, Any] | None:
    """Return a read-only dictionary for a mobile unit by ID, or None if unknown."""
    for mu in scenario.mobile_units:
        if mu.unit_id == unit_id:
            return asdict(mu)
    return None
