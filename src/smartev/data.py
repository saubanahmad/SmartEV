"""Deterministic synthetic scenario loading and seeded generation."""

from __future__ import annotations

import json
import random
from dataclasses import asdict
from pathlib import Path
from typing import Any

from smartev.models import (
    Charger,
    DriverRequest,
    GridZone,
    MobileUnit,
    Scenario,
    Station,
)

SCHEMA_VERSION = "1.0.0"


def _parse_driver_request(raw: dict[str, Any]) -> DriverRequest:
    return DriverRequest(
        request_id=str(raw["request_id"]),
        ev_id=str(raw["ev_id"]),
        current_soc_pct=float(raw["current_soc_pct"]),
        target_soc_pct=float(raw["target_soc_pct"]),
        battery_capacity_kwh=float(raw["battery_capacity_kwh"]),
        max_charge_power_kw=float(raw["max_charge_power_kw"]),
        connector_type=str(raw["connector_type"]),
        max_travel_time_min=float(raw["max_travel_time_min"]),
        max_price_per_kwh=(
            float(raw["max_price_per_kwh"])
            if raw.get("max_price_per_kwh") is not None
            else None
        ),
        allow_mobile_charging=bool(raw.get("allow_mobile_charging", True)),
    )


def _parse_station(raw: dict[str, Any]) -> Station:
    chargers = [
        Charger(
            charger_id=str(c["charger_id"]),
            connector_type=str(c["connector_type"]),
            max_power_kw=float(c["max_power_kw"]),
            status=c["status"],
        )
        for c in raw.get("chargers", [])
    ]
    return Station(
        station_id=str(raw["station_id"]),
        name=str(raw["name"]),
        grid_zone_id=str(raw["grid_zone_id"]),
        travel_time_min=float(raw["travel_time_min"]),
        price_per_kwh=float(raw["price_per_kwh"]),
        chargers=chargers,
    )


def _parse_grid_zone(raw: dict[str, Any]) -> GridZone:
    return GridZone(
        grid_zone_id=str(raw["grid_zone_id"]),
        capacity_kw=float(raw["capacity_kw"]),
        current_load_kw=float(raw["current_load_kw"]),
    )


def _parse_mobile_unit(raw: dict[str, Any]) -> MobileUnit:
    return MobileUnit(
        unit_id=str(raw["unit_id"]),
        status=raw["status"],
        remaining_energy_kwh=float(raw["remaining_energy_kwh"]),
        max_power_kw=float(raw["max_power_kw"]),
        remaining_service_slots=int(raw["remaining_service_slots"]),
        travel_time_min=float(raw["travel_time_min"]),
        price_per_kwh=float(raw["price_per_kwh"]),
    )


def load_scenario(path: str | Path) -> Scenario:
    """Load a synthetic scenario from a JSON file."""
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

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


def save_scenario(scenario: Scenario, path: str | Path) -> None:
    """Save a synthetic scenario to a JSON file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8") as handle:
        json.dump(asdict(scenario), handle, indent=2)


def generate_synthetic_scenario(seed: int = 42, scenario_id: str | None = None) -> Scenario:
    """Generate a reproducible synthetic EV charging scenario from a fixed seed."""
    rng = random.Random(seed)
    resolved_id = scenario_id or f"syn-scenario-{seed}"

    current_soc = round(rng.uniform(15.0, 35.0), 1)
    target_soc = round(rng.uniform(75.0, 90.0), 1)

    driver_request = DriverRequest(
        request_id=f"req-{seed}",
        ev_id=f"ev-{seed}",
        current_soc_pct=current_soc,
        target_soc_pct=target_soc,
        battery_capacity_kwh=60.0,
        max_charge_power_kw=50.0,
        connector_type="CCS2",
        max_travel_time_min=20.0,
        max_price_per_kwh=0.45,
        allow_mobile_charging=True,
    )

    grid_zones = [
        GridZone(grid_zone_id="gz-north", capacity_kw=300.0, current_load_kw=210.0),
        GridZone(grid_zone_id="gz-central", capacity_kw=200.0, current_load_kw=185.0),
    ]

    stations = [
        Station(
            station_id="st-alpha",
            name="Synthetic North Hub",
            grid_zone_id="gz-north",
            travel_time_min=round(rng.uniform(6.0, 12.0), 1),
            price_per_kwh=0.32,
            chargers=[
                Charger(
                    charger_id="chg-alpha-1",
                    connector_type="CCS2",
                    max_power_kw=50.0,
                    status="available",
                ),
                Charger(
                    charger_id="chg-alpha-2",
                    connector_type="Type2",
                    max_power_kw=22.0,
                    status="occupied",
                ),
            ],
        ),
        Station(
            station_id="st-beta",
            name="Synthetic Central Plaza",
            grid_zone_id="gz-central",
            travel_time_min=round(rng.uniform(10.0, 18.0), 1),
            price_per_kwh=0.28,
            chargers=[
                Charger(
                    charger_id="chg-beta-1",
                    connector_type="CCS2",
                    max_power_kw=50.0,
                    status="available",
                ),
            ],
        ),
    ]

    mobile_units = [
        MobileUnit(
            unit_id="mob-1",
            status="available",
            remaining_energy_kwh=80.0,
            max_power_kw=40.0,
            remaining_service_slots=2,
            travel_time_min=round(rng.uniform(8.0, 15.0), 1),
            price_per_kwh=0.40,
        ),
        MobileUnit(
            unit_id="mob-2",
            status="busy",
            remaining_energy_kwh=25.0,
            max_power_kw=30.0,
            remaining_service_slots=0,
            travel_time_min=12.0,
            price_per_kwh=0.42,
        ),
    ]

    return Scenario(
        schema_version=SCHEMA_VERSION,
        scenario_id=resolved_id,
        is_synthetic=True,
        seed=seed,
        description="Deterministic synthetic scenario for offline SmartEV validation.",
        driver_request=driver_request,
        stations=stations,
        grid_zones=grid_zones,
        mobile_units=mobile_units,
    )
