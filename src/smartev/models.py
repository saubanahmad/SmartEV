"""Typed domain data contracts for SmartEV offline scenarios and validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ChargerStatus = Literal["available", "occupied", "offline"]
MobileUnitStatus = Literal["available", "busy", "offline"]
OptionType = Literal["fixed_station", "mobile_unit", "defer"]


@dataclass(frozen=True)
class DriverRequest:
    """Synthetic EV driver charging request."""

    request_id: str
    ev_id: str
    current_soc_pct: float
    target_soc_pct: float
    battery_capacity_kwh: float
    max_charge_power_kw: float
    connector_type: str
    max_travel_time_min: float
    max_price_per_kwh: float | None = None
    allow_mobile_charging: bool = True

    @property
    def required_energy_kwh(self) -> float:
        """Energy needed to reach target SoC from current SoC."""
        delta_soc = max(0.0, self.target_soc_pct - self.current_soc_pct)
        return round((delta_soc / 100.0) * self.battery_capacity_kwh, 4)


@dataclass(frozen=True)
class Charger:
    """A single charger at a fixed charging station."""

    charger_id: str
    connector_type: str
    max_power_kw: float
    status: ChargerStatus


@dataclass(frozen=True)
class Station:
    """A synthetic fixed charging station."""

    station_id: str
    name: str
    grid_zone_id: str
    travel_time_min: float
    price_per_kwh: float
    chargers: list[Charger] = field(default_factory=list)


@dataclass(frozen=True)
class GridZone:
    """Synthetic electrical grid zone capacity and current load."""

    grid_zone_id: str
    capacity_kw: float
    current_load_kw: float

    @property
    def headroom_kw(self) -> float:
        """Remaining power capacity in kW."""
        return round(self.capacity_kw - self.current_load_kw, 4)


@dataclass(frozen=True)
class MobileUnit:
    """A synthetic mobile charging unit with finite energy and service capacity."""

    unit_id: str
    status: MobileUnitStatus
    remaining_energy_kwh: float
    max_power_kw: float
    remaining_service_slots: int
    travel_time_min: float
    price_per_kwh: float


@dataclass(frozen=True)
class Scenario:
    """Versioned synthetic scenario snapshot."""

    schema_version: str
    scenario_id: str
    is_synthetic: bool
    seed: int | None
    description: str
    driver_request: DriverRequest
    stations: list[Station] = field(default_factory=list)
    grid_zones: list[GridZone] = field(default_factory=list)
    mobile_units: list[MobileUnit] = field(default_factory=list)


@dataclass(frozen=True)
class Recommendation:
    """Structured charging recommendation or explicit defer decision."""

    option_type: OptionType
    station_id: str | None = None
    charger_id: str | None = None
    mobile_unit_id: str | None = None
    requested_power_kw: float = 0.0
    estimated_energy_kwh: float = 0.0
    rationale: str = ""


@dataclass(frozen=True)
class ValidationResult:
    """Deterministic validation outcome with stable reason codes."""

    is_valid: bool
    is_feasible: bool
    reason_codes: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
