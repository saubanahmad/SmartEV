"""Map-centered dashboard orchestration, presets, and interactive SVG/HTML renderer."""

from __future__ import annotations

import html
import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

from smartev.map_models import (
    CityBlock,
    DemoEV,
    DriverPreference,
    MapDemoSnapshot,
    MapMobileUnit,
    MapStation,
    RoadEdge,
    RoadNode,
    RouteMetrics,
    TrafficProfile,
)
from smartev.models import (
    Charger,
    DriverRequest,
    GridZone,
    MobileUnit,
    Recommendation,
    Scenario,
    Station,
)
from smartev.routing import (
    compute_battery_reachable,
    compute_charging_energy_kwh,
    compute_charging_time_min,
    compute_effective_power_kw,
    compute_estimated_cost_pkr,
    shortest_path_by_distance,
)
from smartev.validation import validate_recommendation
from smartev.workflows import (
    WorkflowDefinition,
    WorkflowRunResult,
    build_multi_agent_workflow,
    run_workflow,
)

DEMO_CITY_PATH = Path("data/demo_city.json")

PRESET_NAMES = [
    "Normal charging demand",
    "Peak-hour traffic",
    "Nearest station congested",
    "Critically low EV battery",
    "Limited grid capacity",
    "All reachable fixed stations unavailable",
    "Mobile charging required",
    "Price-sensitive driver",
]


def load_demo_city(path: str | Path = DEMO_CITY_PATH) -> dict[str, Any]:
    """Load the synthetic city graph and entities."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_demo_snapshot(
    preset_name: str = "Normal charging demand",
    ev_id: str | None = None,
    traffic_override: TrafficProfile | None = None,
    preference: DriverPreference = "balanced",
    max_wait_min: float = 20.0,
    grid_load_override_kw: float | None = None,
    grid_capacity_override_kw: float | None = None,
    mobile_available_override: bool | None = None,
    ev_current_soc_pct: float | None = None,
    ev_target_soc_pct: float | None = None,
    ev_battery_kwh: float | None = None,
    ev_max_power_kw: float | None = None,
    mobile_energy_override_kwh: float | None = None,
    mobile_power_override_kw: float | None = None,
    mobile_slots_override: int | None = None,
    station_id_override: str | None = None,
    station_status_override: str | None = None,
    station_power_override_kw: float | None = None,
    station_wait_override_min: float | None = None,
    station_price_override_pkr: float | None = None,
) -> MapDemoSnapshot:
    """Build a fixed run MapDemoSnapshot for the selected preset and EV."""
    raw = load_demo_city()
    nodes = [RoadNode(**n) for n in raw["nodes"]]
    edges = [RoadEdge(**e) for e in raw["edges"]]
    blocks = [CityBlock(**b) for b in raw["blocks"]]
    evs = [DemoEV(**e) for e in raw["evs"]]
    selected_ev = next((e for e in evs if e.ev_id == ev_id), evs[0])

    stations = [
        MapStation(
            station_id=s["station_id"],
            name=s["name"],
            node_id=s["node_id"],
            grid_zone_id=s["grid_zone_id"],
            price_pkr_per_kwh=s["price_pkr_per_kwh"],
            wait_time_min=s["wait_time_min"],
            chargers=[Charger(**c) for c in s["chargers"]],
        )
        for s in raw["stations"]
    ]
    grid_zones = [GridZone(**g) for g in raw["grid_zones"]]
    mobile_units = [MapMobileUnit(**m) for m in raw["mobile_units"]]

    traffic: TrafficProfile = traffic_override or "free_flow"
    max_price: float | None = 100.0
    allow_mobile = True

    if preset_name == "Peak-hour traffic":
        traffic = traffic_override or "heavy"
    elif preset_name == "Nearest station congested":
        # Dynamically congest the nearest station to the currently selected EV
        nearest_idx = 0
        best_dist = float("inf")
        for idx, st in enumerate(stations):
            sp = shortest_path_by_distance(edges, selected_ev.node_id, st.node_id, traffic)
            if sp is not None and sp[1] < best_dist:
                best_dist = sp[1]
                nearest_idx = idx
        stations[nearest_idx] = replace(
            stations[nearest_idx],
            wait_time_min=25.0,
            chargers=[replace(c, status="occupied") for c in stations[nearest_idx].chargers],
        )
    elif preset_name == "Critically low EV battery":
        selected_ev = replace(selected_ev, current_soc_pct=6.0, target_soc_pct=80.0)
    elif preset_name == "Limited grid capacity":
        grid_zones[0] = replace(grid_zones[0], current_load_kw=285.0)  # 15 kW headroom
        grid_zones[1] = replace(grid_zones[1], current_load_kw=235.0)  # 15 kW headroom
    elif preset_name == "All reachable fixed stations unavailable":
        stations = [
            replace(s, chargers=[replace(c, status="offline") for c in s.chargers])
            for s in stations
        ]
    elif preset_name == "Mobile charging required":
        stations = [
            replace(s, chargers=[replace(c, status="occupied") for c in s.chargers])
            for s in stations
        ]
        allow_mobile = True
    elif preset_name == "Price-sensitive driver":
        max_price = 68.0

    if grid_capacity_override_kw is not None:
        grid_zones = [
            replace(g, capacity_kw=max(1.0, float(grid_capacity_override_kw)))
            for g in grid_zones
        ]
    if grid_load_override_kw is not None:
        grid_zones = [
            replace(g, current_load_kw=min(g.capacity_kw, max(0.0, float(grid_load_override_kw))))
            for g in grid_zones
        ]
    if station_id_override:
        for idx, st in enumerate(stations):
            if st.station_id == station_id_override:
                new_chargers = [
                    replace(
                        c,
                        status=station_status_override if station_status_override else c.status,  # type: ignore[arg-type]
                        max_power_kw=float(station_power_override_kw) if station_power_override_kw is not None else c.max_power_kw,
                    )
                    for c in st.chargers
                ]
                stations[idx] = replace(
                    st,
                    wait_time_min=float(station_wait_override_min) if station_wait_override_min is not None else st.wait_time_min,
                    price_pkr_per_kwh=float(station_price_override_pkr) if station_price_override_pkr is not None else st.price_pkr_per_kwh,
                    chargers=new_chargers,
                )
                break
    if mobile_available_override is not None and mobile_units:
        mobile_units[0] = replace(
            mobile_units[0],
            status="available" if mobile_available_override else "busy",
        )
    if mobile_energy_override_kwh is not None and mobile_units:
        mobile_units[0] = replace(mobile_units[0], remaining_energy_kwh=float(mobile_energy_override_kwh))
    if mobile_power_override_kw is not None and mobile_units:
        mobile_units[0] = replace(mobile_units[0], max_power_kw=float(mobile_power_override_kw))
    if mobile_slots_override is not None and mobile_units:
        mobile_units[0] = replace(mobile_units[0], remaining_service_slots=int(mobile_slots_override))

    if any(
        v is not None
        for v in (ev_current_soc_pct, ev_target_soc_pct, ev_battery_kwh, ev_max_power_kw)
    ):
        selected_ev = replace(
            selected_ev,
            current_soc_pct=float(ev_current_soc_pct) if ev_current_soc_pct is not None else selected_ev.current_soc_pct,
            target_soc_pct=float(ev_target_soc_pct) if ev_target_soc_pct is not None else selected_ev.target_soc_pct,
            battery_capacity_kwh=float(ev_battery_kwh) if ev_battery_kwh is not None else selected_ev.battery_capacity_kwh,
            max_charge_power_kw=float(ev_max_power_kw) if ev_max_power_kw is not None else selected_ev.max_charge_power_kw,
        )

    scenario_stations: list[Station] = []
    for st in stations:
        sp = shortest_path_by_distance(edges, selected_ev.node_id, st.node_id, traffic)
        travel_min = sp[2] if sp else 999.0
        scenario_stations.append(
            Station(
                station_id=st.station_id,
                name=st.name,
                grid_zone_id=st.grid_zone_id,
                travel_time_min=travel_min,
                price_per_kwh=st.price_pkr_per_kwh,
                chargers=st.chargers,
            )
        )

    scenario_mobile: list[MobileUnit] = []
    for mu in mobile_units:
        sp = shortest_path_by_distance(edges, mu.node_id, selected_ev.node_id, traffic)
        travel_min = sp[2] if sp else 999.0
        scenario_mobile.append(
            MobileUnit(
                unit_id=mu.unit_id,
                status=mu.status,
                remaining_energy_kwh=mu.remaining_energy_kwh,
                max_power_kw=mu.max_power_kw,
                remaining_service_slots=mu.remaining_service_slots,
                travel_time_min=travel_min,
                price_per_kwh=mu.price_pkr_per_kwh,
            )
        )

    driver_req = DriverRequest(
        request_id=f"map-req-{selected_ev.ev_id}",
        ev_id=selected_ev.ev_id,
        current_soc_pct=selected_ev.current_soc_pct,
        target_soc_pct=selected_ev.target_soc_pct,
        battery_capacity_kwh=selected_ev.battery_capacity_kwh,
        max_charge_power_kw=selected_ev.max_charge_power_kw,
        connector_type=selected_ev.connector_type,
        max_travel_time_min=30.0,
        max_price_per_kwh=max_price,
        allow_mobile_charging=allow_mobile,
    )

    scenario = Scenario(
        schema_version="1.0.0",
        scenario_id=f"map-demo-{preset_name.lower().replace(' ', '-')}",
        is_synthetic=True,
        seed=None,
        description=(
            f"Interactive synthetic map demo ({preset_name}, traffic={traffic}, "
            f"preference={preference}, max_wait={max_wait_min} min)."
        ),
        driver_request=driver_req,
        stations=scenario_stations,
        grid_zones=grid_zones,
        mobile_units=scenario_mobile,
    )

    return MapDemoSnapshot(
        district_name=raw["district_name"],
        is_synthetic=True,
        traffic_profile=traffic,
        preference=preference,
        max_wait_min=max_wait_min,
        selected_ev=selected_ev,
        all_evs=evs,
        nodes=nodes,
        edges=edges,
        blocks=blocks,
        stations=stations,
        grid_zones=grid_zones,
        mobile_units=mobile_units,
        scenario=scenario,
    )


def compute_nearest_station_route(snapshot: MapDemoSnapshot) -> RouteMetrics:
    """Route A: nearest fixed station by road distance (km), checked with core validator + map checks."""
    ev = snapshot.selected_ev
    energy_kwh = compute_charging_energy_kwh(
        ev.battery_capacity_kwh, ev.current_soc_pct, ev.target_soc_pct
    )

    best_st: MapStation | None = None
    best_path: tuple[list[str], float, float] | None = None
    for st in snapshot.stations:
        sp = shortest_path_by_distance(
            snapshot.edges, ev.node_id, st.node_id, snapshot.traffic_profile
        )
        if sp is not None and (best_path is None or sp[1] < best_path[1]):
            best_path = sp
            best_st = st

    if best_st is None or best_path is None:
        return RouteMetrics(
            label="Route A (Nearest Station)",
            destination_id=None,
            destination_name="No reachable station",
            path_nodes=[],
            distance_km=None,
            travel_time_min=None,
            wait_time_min=None,
            charging_energy_kwh=energy_kwh,
            effective_power_kw=None,
            charging_time_min=None,
            total_service_time_min=None,
            estimated_cost_pkr=None,
            charger_available=False,
            grid_feasible=False,
            wait_feasible=False,
            battery_reachable=False,
            is_feasible=False,
            status_note="No fixed station is reachable on the road graph.",
        )

    path_nodes, dist_km, travel_min = best_path
    gz = next(g for g in snapshot.grid_zones if g.grid_zone_id == best_st.grid_zone_id)
    compat = [
        c
        for c in best_st.chargers
        if c.status == "available" and c.connector_type == ev.connector_type
    ]
    chg = compat[0] if compat else best_st.chargers[0]
    req_power = min(ev.max_charge_power_kw, chg.max_power_kw, max(1.0, gz.headroom_kw))
    rec = Recommendation(
        option_type="fixed_station",
        station_id=best_st.station_id,
        charger_id=chg.charger_id,
        requested_power_kw=req_power,
        estimated_energy_kwh=energy_kwh,
    )
    val_res = validate_recommendation(snapshot.scenario, rec)
    reachable = compute_battery_reachable(ev.battery_capacity_kwh, ev.current_soc_pct, dist_km)
    wait_ok = best_st.wait_time_min <= snapshot.max_wait_min
    charger_ok = len(compat) > 0
    grid_ok = "GRID_HEADROOM_EXCEEDED" not in val_res.reason_codes and gz.headroom_kw > 0

    eff_kw = (
        compute_effective_power_kw(ev.max_charge_power_kw, chg.max_power_kw, gz.headroom_kw)
        if charger_ok
        else None
    )
    chg_min = compute_charging_time_min(energy_kwh, eff_kw)
    total_min = round(travel_min + best_st.wait_time_min + chg_min, 2) if chg_min is not None else None
    cost_pkr = compute_estimated_cost_pkr(energy_kwh, best_st.price_pkr_per_kwh)
    feasible = val_res.is_feasible and reachable and wait_ok

    reasons = list(val_res.messages) if not val_res.is_feasible else []
    if not reachable:
        reasons.append("Battery energy insufficient to reach nearest station.")
    if not wait_ok:
        reasons.append(f"Wait time {best_st.wait_time_min} min exceeds max wait {snapshot.max_wait_min} min.")
    note = "Feasible" if feasible else "Infeasible: " + "; ".join(reasons)

    return RouteMetrics(
        label="Route A (Nearest Station)",
        destination_id=best_st.station_id,
        destination_name=best_st.name,
        path_nodes=path_nodes,
        distance_km=dist_km,
        travel_time_min=travel_min,
        wait_time_min=best_st.wait_time_min if charger_ok else None,
        charging_energy_kwh=energy_kwh,
        effective_power_kw=eff_kw,
        charging_time_min=chg_min,
        total_service_time_min=total_min,
        estimated_cost_pkr=cost_pkr,
        charger_available=charger_ok,
        grid_feasible=grid_ok,
        wait_feasible=wait_ok,
        battery_reachable=reachable,
        is_feasible=feasible,
        status_note=note,
    )


def compute_smartev_route(
    snapshot: MapDemoSnapshot, wf_result: WorkflowRunResult
) -> RouteMetrics:
    """Route B: derived strictly from validated SmartEV output + map-demo checks."""
    ev = snapshot.selected_ev
    energy_kwh = compute_charging_energy_kwh(
        ev.battery_capacity_kwh, ev.current_soc_pct, ev.target_soc_pct
    )
    rec = wf_result.recommendation

    if wf_result.status == "error" or rec is None:
        return RouteMetrics(
            label="Route B (SmartEV)",
            destination_id=None,
            destination_name=f"No route ({wf_result.status})",
            path_nodes=[],
            distance_km=None,
            travel_time_min=None,
            wait_time_min=None,
            charging_energy_kwh=energy_kwh,
            effective_power_kw=None,
            charging_time_min=None,
            total_service_time_min=None,
            estimated_cost_pkr=None,
            charger_available=None,
            grid_feasible=None,
            wait_feasible=None,
            battery_reachable=None,
            is_feasible=False,
            status_note=wf_result.error_message or f"Workflow status: {wf_result.status}",
        )

    if wf_result.status == "validation_failed":
        if rec.option_type == "fixed_station" and rec.station_id:
            st = next((s for s in snapshot.stations if s.station_id == rec.station_id), None)
            if st is not None:
                sp = shortest_path_by_distance(
                    snapshot.edges, ev.node_id, st.node_id, snapshot.traffic_profile
                )
                path_nodes, dist_km, travel_min = sp if sp else ([], None, None)
                return RouteMetrics(
                    label="Route B (SmartEV)",
                    destination_id=st.station_id,
                    destination_name=f"{st.name} (Rejected)",
                    path_nodes=path_nodes,
                    distance_km=dist_km,
                    travel_time_min=travel_min,
                    wait_time_min=st.wait_time_min,
                    charging_energy_kwh=energy_kwh,
                    effective_power_kw=None,
                    charging_time_min=None,
                    total_service_time_min=None,
                    estimated_cost_pkr=compute_estimated_cost_pkr(energy_kwh, st.price_pkr_per_kwh),
                    charger_available=False,
                    grid_feasible=False,
                    wait_feasible=st.wait_time_min <= snapshot.max_wait_min,
                    battery_reachable=compute_battery_reachable(ev.battery_capacity_kwh, ev.current_soc_pct, dist_km) if dist_km is not None else False,
                    is_feasible=False,
                    status_note=f"Rejected by validator: {wf_result.error_message or 'constraint failed'}",
                )
        return RouteMetrics(
            label="Route B (SmartEV)",
            destination_id=rec.station_id or rec.mobile_unit_id,
            destination_name=f"Rejected ({rec.option_type})",
            path_nodes=[],
            distance_km=None,
            travel_time_min=None,
            wait_time_min=None,
            charging_energy_kwh=energy_kwh,
            effective_power_kw=None,
            charging_time_min=None,
            total_service_time_min=None,
            estimated_cost_pkr=None,
            charger_available=False,
            grid_feasible=False,
            wait_feasible=False,
            battery_reachable=False,
            is_feasible=False,
            status_note=f"Rejected by validator: {wf_result.error_message or 'constraint failed'}",
        )

    if rec.option_type == "defer":
        return RouteMetrics(
            label="Route B (SmartEV)",
            destination_id=None,
            destination_name="Defer (No feasible option)",
            path_nodes=[],
            distance_km=None,
            travel_time_min=None,
            wait_time_min=None,
            charging_energy_kwh=energy_kwh,
            effective_power_kw=None,
            charging_time_min=None,
            total_service_time_min=None,
            estimated_cost_pkr=None,
            charger_available=False,
            grid_feasible=None,
            wait_feasible=None,
            battery_reachable=None,
            is_feasible=True,
            status_note=rec.rationale or "Deferred: no feasible charging option.",
        )

    if rec.option_type == "mobile_unit":
        mu = next((m for m in snapshot.mobile_units if m.unit_id == rec.mobile_unit_id), None)
        if mu is None:
            return RouteMetrics(
                label="Route B (SmartEV)",
                destination_id=rec.mobile_unit_id,
                destination_name="Unknown mobile unit",
                path_nodes=[],
                distance_km=None,
                travel_time_min=None,
                wait_time_min=None,
                charging_energy_kwh=energy_kwh,
                effective_power_kw=None,
                charging_time_min=None,
                total_service_time_min=None,
                estimated_cost_pkr=None,
                charger_available=False,
                grid_feasible=None,
                wait_feasible=None,
                battery_reachable=None,
                is_feasible=False,
                status_note="Recommended mobile unit not found in snapshot.",
            )
        sp = shortest_path_by_distance(
            snapshot.edges, mu.node_id, ev.node_id, snapshot.traffic_profile
        )
        if sp is None:
            return RouteMetrics(
                label="Route B (SmartEV)",
                destination_id=mu.unit_id,
                destination_name=f"Mobile Unit {mu.unit_id} (Unreachable)",
                path_nodes=[],
                distance_km=None,
                travel_time_min=None,
                wait_time_min=None,
                charging_energy_kwh=energy_kwh,
                effective_power_kw=None,
                charging_time_min=None,
                total_service_time_min=None,
                estimated_cost_pkr=None,
                charger_available=True,
                grid_feasible=None,
                wait_feasible=None,
                battery_reachable=False,
                is_feasible=False,
                status_note="Mobile unit has no road path to EV.",
            )
        path_nodes, dist_km, travel_min = sp
        wait_ok = travel_min <= snapshot.max_wait_min
        eff_kw = compute_effective_power_kw(
            min(ev.max_charge_power_kw, rec.requested_power_kw), mu.max_power_kw
        )
        chg_min = compute_charging_time_min(energy_kwh, eff_kw)
        total_min = round(travel_min + chg_min, 2) if chg_min is not None else None
        note = (
            rec.rationale or "Feasible mobile charging dispatch."
            if wait_ok
            else f"Infeasible: mobile unit arrival {travel_min} min exceeds max wait {snapshot.max_wait_min} min."
        )
        return RouteMetrics(
            label="Route B (SmartEV)",
            destination_id=mu.unit_id,
            destination_name=f"Mobile Dispatch: {mu.unit_id} -> {ev.ev_id}",
            path_nodes=path_nodes,
            distance_km=dist_km,
            travel_time_min=travel_min,
            wait_time_min=travel_min,
            charging_energy_kwh=energy_kwh,
            effective_power_kw=eff_kw,
            charging_time_min=chg_min,
            total_service_time_min=total_min,
            estimated_cost_pkr=compute_estimated_cost_pkr(energy_kwh, mu.price_pkr_per_kwh),
            charger_available=True,
            grid_feasible=None,
            wait_feasible=wait_ok,
            battery_reachable=True,
            is_feasible=wait_ok,
            status_note=note,
        )

    st = next((s for s in snapshot.stations if s.station_id == rec.station_id), None)
    if st is None:
        return RouteMetrics(
            label="Route B (SmartEV)",
            destination_id=rec.station_id,
            destination_name="Unknown station",
            path_nodes=[],
            distance_km=None,
            travel_time_min=None,
            wait_time_min=None,
            charging_energy_kwh=energy_kwh,
            effective_power_kw=None,
            charging_time_min=None,
            total_service_time_min=None,
            estimated_cost_pkr=None,
            charger_available=False,
            grid_feasible=False,
            wait_feasible=False,
            battery_reachable=False,
            is_feasible=False,
            status_note="Recommended station not found in snapshot.",
        )

    sp = shortest_path_by_distance(
        snapshot.edges, ev.node_id, st.node_id, snapshot.traffic_profile
    )
    if sp is None:
        return RouteMetrics(
            label="Route B (SmartEV)",
            destination_id=st.station_id,
            destination_name=f"{st.name} (Unreachable)",
            path_nodes=[],
            distance_km=None,
            travel_time_min=None,
            wait_time_min=None,
            charging_energy_kwh=energy_kwh,
            effective_power_kw=None,
            charging_time_min=None,
            total_service_time_min=None,
            estimated_cost_pkr=None,
            charger_available=True,
            grid_feasible=True,
            wait_feasible=True,
            battery_reachable=False,
            is_feasible=False,
            status_note="No road path from EV to recommended station.",
        )

    path_nodes, dist_km, travel_min = sp
    gz = next(g for g in snapshot.grid_zones if g.grid_zone_id == st.grid_zone_id)
    chg = next((c for c in st.chargers if c.charger_id == rec.charger_id), st.chargers[0])
    eff_kw = compute_effective_power_kw(
        min(ev.max_charge_power_kw, rec.requested_power_kw), chg.max_power_kw, gz.headroom_kw
    )
    chg_min = compute_charging_time_min(energy_kwh, eff_kw)
    total_min = round(travel_min + st.wait_time_min + chg_min, 2) if chg_min is not None else None
    reachable = compute_battery_reachable(ev.battery_capacity_kwh, ev.current_soc_pct, dist_km)
    wait_ok = st.wait_time_min <= snapshot.max_wait_min
    core_ok = bool(wf_result.validation and wf_result.validation.is_feasible)
    feasible = core_ok and reachable and wait_ok

    reasons = []
    if not reachable:
        reasons.append("Battery energy insufficient for route distance.")
    if not wait_ok:
        reasons.append(f"Wait time {st.wait_time_min} min exceeds max wait {snapshot.max_wait_min} min.")
    note = (rec.rationale or "Feasible SmartEV recommendation.") if feasible else "Infeasible: " + "; ".join(reasons)

    return RouteMetrics(
        label="Route B (SmartEV)",
        destination_id=st.station_id,
        destination_name=st.name,
        path_nodes=path_nodes,
        distance_km=dist_km,
        travel_time_min=travel_min,
        wait_time_min=st.wait_time_min,
        charging_energy_kwh=energy_kwh,
        effective_power_kw=eff_kw,
        charging_time_min=chg_min,
        total_service_time_min=total_min,
        estimated_cost_pkr=compute_estimated_cost_pkr(energy_kwh, st.price_pkr_per_kwh),
        charger_available=True,
        grid_feasible=True,
        wait_feasible=wait_ok,
        battery_reachable=reachable,
        is_feasible=feasible,
        status_note=note,
    )


def render_map_iframe_html(
    snapshot: MapDemoSnapshot,
    route_a: RouteMetrics | None = None,
    route_b: RouteMetrics | None = None,
) -> str:
    """Render an interactive pan/zoom/popup SVG map inside a Gradio-safe iframe srcdoc."""
    node_map = {n.node_id: n for n in snapshot.nodes}
    traffic_color = {"free_flow": "#4b5563", "moderate": "#f59e0b", "heavy": "#ef4444"}[
        snapshot.traffic_profile
    ]

    blocks_svg = "".join(
        f'<rect x="{b.x}" y="{b.y}" width="{b.width}" height="{b.height}" rx="6" '
        f'fill="{"#14532d" if b.kind == "park" else "#1f2937"}" stroke="#374151" stroke-width="1"/>'
        f'<text x="{b.x + b.width / 2}" y="{b.y + b.height / 2}" fill="#9ca3af" '
        f'font-size="10" text-anchor="middle">{html.escape(b.label)}</text>'
        for b in snapshot.blocks
    )

    edges_svg = ""
    for e in snapshot.edges:
        u, v = node_map[e.from_node], node_map[e.to_node]
        edges_svg += (
            f'<line x1="{u.x}" y1="{u.y}" x2="{v.x}" y2="{v.y}" '
            f'stroke="{traffic_color}" stroke-width="6" stroke-linecap="round" opacity="0.75"/>'
        )

    def _route_svg(route: RouteMetrics | None, color: str, dash: str, offset: float) -> str:
        if not route or len(route.path_nodes) < 2:
            return ""
        pts = " ".join(f"{node_map[nid].x + offset},{node_map[nid].y + offset}" for nid in route.path_nodes)
        return (
            f'<polyline points="{pts}" fill="none" stroke="{color}" '
            f'stroke-width="4" stroke-dasharray="{dash}" stroke-linecap="round"/>'
        )

    route_a_svg = _route_svg(route_a, "#f59e0b", "8,6", -3.0)
    route_b_color = "#22c55e" if (route_b and route_b.is_feasible) else "#ef4444"
    route_b_svg = _route_svg(route_b, route_b_color, "none", 3.0)

    markers_svg = ""
    for st in snapshot.stations:
        n = node_map[st.node_id]
        avail = sum(1 for c in st.chargers if c.status == "available")
        if avail == 0:
            col = "#ef4444"
        elif st.wait_time_min >= 10.0:
            col = "#f59e0b"
        else:
            col = "#22c55e"
        info = f"{st.name} | Avail: {avail}/{len(st.chargers)} | Wait: {st.wait_time_min}m | {st.price_pkr_per_kwh} PKR/kWh"
        markers_svg += (
            f'<g class="marker" data-info="{html.escape(info)}" style="cursor:pointer">'
            f'<circle cx="{n.x}" cy="{n.y}" r="11" fill="{col}" stroke="#ffffff" stroke-width="2"/>'
            f'<text x="{n.x}" y="{n.y - 15}" fill="#f9fafb" font-size="10" text-anchor="middle">{html.escape(st.station_id)}</text>'
            f"</g>"
        )

    for mu in snapshot.mobile_units:
        n = node_map[mu.node_id]
        info = f"Mobile {mu.unit_id} | {mu.status} | {mu.remaining_energy_kwh} kWh | Slots: {mu.remaining_service_slots}"
        markers_svg += (
            f'<g class="marker" data-info="{html.escape(info)}" style="cursor:pointer">'
            f'<rect x="{n.x - 8}" y="{n.y - 8}" width="16" height="16" rx="3" fill="#a855f7" stroke="#ffffff" stroke-width="2"/>'
            f"</g>"
        )

    for ev_item in snapshot.all_evs:
        ev_node = node_map[ev_item.node_id]
        is_sel = ev_item.ev_id == snapshot.selected_ev.ev_id
        cur_ev = snapshot.selected_ev if is_sel else ev_item
        ev_info = f"{cur_ev.label} | SoC: {cur_ev.current_soc_pct}% -> {cur_ev.target_soc_pct}% | {cur_ev.connector_type}"
        stroke = "#fde047" if is_sel else "#ffffff"
        sw = 3 if is_sel else 1.5
        r = 13 if is_sel else 9
        markers_svg += (
            f'<g class="marker" data-info="{html.escape(ev_info)}" style="cursor:pointer">'
            f'<circle cx="{ev_node.x}" cy="{ev_node.y}" r="{r}" fill="#3b82f6" stroke="{stroke}" stroke-width="{sw}"/>'
            f'<text x="{ev_node.x}" y="{ev_node.y + 24}" fill="#93c5fd" font-size="11" font-weight="bold" text-anchor="middle">{html.escape(cur_ev.ev_id)}</text>'
            f"</g>"
        )

    inner_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
body {{ margin:0; background:#0f172a; color:#e2e8f0; font-family:sans-serif; overflow:hidden; }}
#bar {{ padding:6px 10px; background:#1e293b; font-size:12px; display:flex; justify-content:space-between; align-items:center; }}
button {{ background:#334155; color:#fff; border:1px solid #475569; border-radius:4px; padding:2px 8px; cursor:pointer; }}
#popup {{ position:fixed; bottom:10px; left:10px; background:#1e293b; border:1px solid #475569; padding:8px 12px; border-radius:6px; font-size:12px; max-width:90%; }}
</style></head><body>
<div id="bar">
  <span><b>{html.escape(snapshot.district_name)}</b> (Synthetic)</span>
  <span><button onclick="zoom(1.2)">+</button> <button onclick="zoom(0.8)">-</button> <button onclick="resetView()">Reset</button></span>
</div>
<svg id="map" width="100%" height="460" viewBox="0 0 640 520" style="cursor:grab">
  <g id="vp">{blocks_svg}{edges_svg}{route_a_svg}{route_b_svg}{markers_svg}</g>
</svg>
<div id="popup">Click any EV, station, or mobile unit marker for synthetic details. Drag to pan, scroll to zoom.</div>
<script>
let scale=1, tx=0, ty=0, drag=false, sx=0, sy=0;
const vp=document.getElementById('vp'), svg=document.getElementById('map'), pop=document.getElementById('popup');
function apply(){{ vp.setAttribute('transform', `translate(${{tx}},${{ty}}) scale(${{scale}})`); }}
function zoom(f){{ scale=Math.max(0.5, Math.min(3, scale*f)); apply(); }}
function resetView(){{ scale=1; tx=0; ty=0; apply(); }}
svg.addEventListener('mousedown', e=>{{ drag=true; sx=e.clientX-tx; sy=e.clientY-ty; }});
window.addEventListener('mousemove', e=>{{ if(drag){{ tx=e.clientX-sx; ty=e.clientY-sy; apply(); }} }});
window.addEventListener('mouseup', ()=>{{ drag=false; }});
svg.addEventListener('wheel', e=>{{ e.preventDefault(); zoom(e.deltaY<0?1.1:0.9); }});
document.querySelectorAll('.marker').forEach(m=>m.addEventListener('click', e=>{{ e.stopPropagation(); pop.textContent=m.getAttribute('data-info'); }}));
</script></body></html>"""

    escaped = html.escape(inner_html, quote=True)
    return f'<iframe srcdoc="{escaped}" style="width:100%;height:515px;border:1px solid #334155;border-radius:8px;" sandbox="allow-scripts"></iframe>'


def explain_route_tradeoff(
    route_a: RouteMetrics, route_b: RouteMetrics, wf_result: WorkflowRunResult
) -> str:
    """Produce a plain-language trade-off explanation from calculated route values."""
    if wf_result.status == "error":
        return f"SmartEV workflow failed ({wf_result.error_message}); no Route B recommendation is available."
    if wf_result.status == "validation_failed":
        return f"SmartEV proposed {route_b.destination_name}, but deterministic validation rejected it ({route_b.status_note})."
    if wf_result.recommendation and wf_result.recommendation.option_type == "defer":
        return f"SmartEV deferred charging because no feasible option was found ({route_b.status_note})."
    if not route_a.is_feasible and route_b.is_feasible:
        return (
            f"Nearest station ({route_a.destination_name}, {route_a.distance_km} km) is infeasible "
            f"({route_a.status_note}), whereas SmartEV selected {route_b.destination_name} "
            f"({route_b.distance_km} km, total {route_b.total_service_time_min} min, {route_b.estimated_cost_pkr} PKR)."
        )
    if route_a.is_feasible and route_b.is_feasible:
        return (
            f"Both routes are feasible: Route A ({route_a.destination_name}) takes {route_a.total_service_time_min} min "
            f"at {route_a.estimated_cost_pkr} PKR; Route B ({route_b.destination_name}) takes "
            f"{route_b.total_service_time_min} min at {route_b.estimated_cost_pkr} PKR."
        )
    return f"Route A status: {route_a.status_note}. Route B status: {route_b.status_note}."


def run_map_comparison(
    preset_name: str,
    ev_id: str | None = None,
    traffic_override: TrafficProfile | None = None,
    preference: DriverPreference = "balanced",
    max_wait_min: float = 20.0,
    grid_load_override_kw: float | None = None,
    grid_capacity_override_kw: float | None = None,
    mobile_available_override: bool | None = None,
    ev_current_soc_pct: float | None = None,
    ev_target_soc_pct: float | None = None,
    ev_battery_kwh: float | None = None,
    ev_max_power_kw: float | None = None,
    mobile_energy_override_kwh: float | None = None,
    mobile_power_override_kw: float | None = None,
    mobile_slots_override: int | None = None,
    station_id_override: str | None = None,
    station_status_override: str | None = None,
    station_power_override_kw: float | None = None,
    station_wait_override_min: float | None = None,
    station_price_override_pkr: float | None = None,
    runner: Callable[[WorkflowDefinition, Scenario], Any] | None = None,
) -> dict[str, Any]:
    """Run Route A (nearest-station) and Route B (SmartEV multi-agent) on one fixed snapshot."""
    snapshot = build_demo_snapshot(
        preset_name=preset_name,
        ev_id=ev_id,
        traffic_override=traffic_override,
        preference=preference,
        max_wait_min=max_wait_min,
        grid_load_override_kw=grid_load_override_kw,
        grid_capacity_override_kw=grid_capacity_override_kw,
        mobile_available_override=mobile_available_override,
        ev_current_soc_pct=ev_current_soc_pct,
        ev_target_soc_pct=ev_target_soc_pct,
        ev_battery_kwh=ev_battery_kwh,
        ev_max_power_kw=ev_max_power_kw,
        mobile_energy_override_kwh=mobile_energy_override_kwh,
        mobile_power_override_kw=mobile_power_override_kw,
        mobile_slots_override=mobile_slots_override,
        station_id_override=station_id_override,
        station_status_override=station_status_override,
        station_power_override_kw=station_power_override_kw,
        station_wait_override_min=station_wait_override_min,
        station_price_override_pkr=station_price_override_pkr,
    )
    route_a = compute_nearest_station_route(snapshot)

    station_waits = ", ".join(
        f"{s.station_id}: wait={s.wait_time_min}m, price={s.price_pkr_per_kwh} PKR"
        for s in snapshot.stations
    )
    map_query = (
        f"{snapshot.scenario.description} "
        f"Traffic={snapshot.traffic_profile}, Preference={snapshot.preference}, "
        f"MaxWait={snapshot.max_wait_min} min. Stations: [{station_waits}]."
    )
    wf = build_multi_agent_workflow(snapshot.scenario, map_query)
    wf_res = run_workflow(wf, snapshot.scenario, runner=runner)
    route_b = compute_smartev_route(snapshot, wf_res)
    same_dest = (
        route_a.destination_id is not None
        and route_a.destination_id == route_b.destination_id
    )
    return {
        "snapshot": snapshot,
        "route_a": route_a,
        "route_b": route_b,
        "same_destination": same_dest,
        "tradeoff_explanation": explain_route_tradeoff(route_a, route_b, wf_res),
        "workflow_result": wf_res,
        "map_html": render_map_iframe_html(snapshot, route_a, route_b),
    }
