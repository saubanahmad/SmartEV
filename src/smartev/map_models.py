"""Typed data contracts for the SmartEV synthetic map demonstration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from smartev.models import Charger, GridZone, Scenario

TrafficProfile = Literal["free_flow", "moderate", "heavy"]
DriverPreference = Literal["fastest", "cheapest", "shortest_distance", "balanced"]


@dataclass(frozen=True)
class RoadNode:
    """An intersection or landmark node in the synthetic city graph."""

    node_id: str
    x: float
    y: float
    label: str


@dataclass(frozen=True)
class RoadEdge:
    """A bidirectional synthetic road segment."""

    from_node: str
    to_node: str
    distance_km: float
    free_flow_time_min: float


@dataclass(frozen=True)
class CityBlock:
    """Synthetic building or park geometry for map context."""

    label: str
    kind: Literal["building", "park"]
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class DemoEV:
    """A synthetic EV positioned at a road node."""

    ev_id: str
    label: str
    node_id: str
    current_soc_pct: float
    target_soc_pct: float
    battery_capacity_kwh: float
    max_charge_power_kw: float
    connector_type: str


@dataclass(frozen=True)
class MapStation:
    """A synthetic fixed charging station with map node and wait time."""

    station_id: str
    name: str
    node_id: str
    grid_zone_id: str
    price_pkr_per_kwh: float
    wait_time_min: float
    chargers: list[Charger] = field(default_factory=list)


@dataclass(frozen=True)
class MapMobileUnit:
    """A synthetic mobile charging unit positioned at a road node."""

    unit_id: str
    node_id: str
    status: Literal["available", "busy", "offline"]
    remaining_energy_kwh: float
    max_power_kw: float
    remaining_service_slots: int
    price_pkr_per_kwh: float


@dataclass(frozen=True)
class MapDemoSnapshot:
    """Immutable synthetic city snapshot for one interactive demo comparison."""

    district_name: str
    is_synthetic: bool
    traffic_profile: TrafficProfile
    preference: DriverPreference
    max_wait_min: float
    selected_ev: DemoEV
    all_evs: list[DemoEV]
    nodes: list[RoadNode]
    edges: list[RoadEdge]
    blocks: list[CityBlock]
    stations: list[MapStation]
    grid_zones: list[GridZone]
    mobile_units: list[MapMobileUnit]
    scenario: Scenario


@dataclass(frozen=True)
class RouteMetrics:
    """Calculated route and service metrics for Route A or Route B."""

    label: str
    destination_id: str | None
    destination_name: str
    path_nodes: list[str]
    distance_km: float | None
    travel_time_min: float | None
    wait_time_min: float | None
    charging_energy_kwh: float
    effective_power_kw: float | None
    charging_time_min: float | None
    total_service_time_min: float | None
    estimated_cost_pkr: float | None
    charger_available: bool | None
    grid_feasible: bool | None
    wait_feasible: bool | None
    battery_reachable: bool | None
    is_feasible: bool
    status_note: str
