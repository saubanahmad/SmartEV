"""FastAPI backend for the SmartEV React/TypeScript dashboard."""

from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

from smartev.agents import SchedulingDecisionContract
from smartev.evaluation import load_evaluation_cases
from smartev.lahore_routing import ENTITY_COORDS, route_on_lahore_graph
from smartev.map_dashboard import (
    PRESET_NAMES,
    build_demo_snapshot,
    compute_nearest_station_route,
    explain_route_tradeoff,
    run_map_comparison,
)
from smartev.map_models import DriverPreference, TrafficProfile

app = FastAPI(title="SmartEV Control Center API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Map synthetic 640x520 coordinates to realistic Gulberg, Lahore-inspired lat/lng
def _to_lat_lng(x: float, y: float, entity_id: str | None = None) -> tuple[float, float]:
    if entity_id and entity_id in ENTITY_COORDS:
        return ENTITY_COORDS[entity_id]
    lat = 31.5280 - (y - 120.0) * 0.00008
    lng = 74.3350 + (x - 120.0) * 0.00009
    return round(lat, 6), round(lng, 6)


class DemoSnapshotRequest(BaseModel):
    preset_name: str = "Normal charging demand"
    ev_id: str | None = "ev-lahore-1"
    traffic_override: TrafficProfile | None = None
    preference: DriverPreference = "balanced"
    max_wait_min: float = 20.0
    grid_load_override_kw: float | None = None
    grid_capacity_override_kw: float | None = None
    mobile_available_override: bool | None = None
    ev_current_soc_pct: float | None = None
    ev_target_soc_pct: float | None = None
    ev_battery_kwh: float | None = None
    ev_max_power_kw: float | None = None
    mobile_energy_override_kwh: float | None = None
    mobile_power_override_kw: float | None = None
    mobile_slots_override: int | None = None
    station_id_override: str | None = None
    station_status_override: str | None = None
    station_power_override_kw: float | None = None
    station_wait_override_min: float | None = None
    station_price_override_pkr: float | None = None
    offline_demo_mode: bool = False


def _serialize_snapshot(snap: Any) -> dict[str, Any]:
    node_coords = {n.node_id: _to_lat_lng(n.x, n.y) for n in snap.nodes}
    return {
        "district_name": snap.district_name,
        "is_synthetic": snap.is_synthetic,
        "traffic_profile": snap.traffic_profile,
        "preference": snap.preference,
        "max_wait_min": snap.max_wait_min,
        "selected_ev": {**asdict(snap.selected_ev), "lat": _to_lat_lng(0, 0, snap.selected_ev.ev_id)[0], "lng": _to_lat_lng(0, 0, snap.selected_ev.ev_id)[1]},
        "all_evs": [
            {**asdict(e), "lat": _to_lat_lng(0, 0, e.ev_id)[0], "lng": _to_lat_lng(0, 0, e.ev_id)[1]}
            for e in snap.all_evs
        ],
        "nodes": [
            {**asdict(n), "lat": node_coords[n.node_id][0], "lng": node_coords[n.node_id][1]}
            for n in snap.nodes
        ],
        "edges": [
            {
                **asdict(e),
                "from_lat": node_coords[e.from_node][0],
                "from_lng": node_coords[e.from_node][1],
                "to_lat": node_coords[e.to_node][0],
                "to_lng": node_coords[e.to_node][1],
            }
            for e in snap.edges
        ],
        "stations": [
            {
                **asdict(s),
                "lat": _to_lat_lng(0, 0, s.station_id)[0],
                "lng": _to_lat_lng(0, 0, s.station_id)[1],
            }
            for s in snap.stations
        ],
        "grid_zones": [{**asdict(g), "headroom_kw": g.headroom_kw} for g in snap.grid_zones],
        "mobile_units": [
            {**asdict(m), "lat": _to_lat_lng(0, 0, m.unit_id)[0], "lng": _to_lat_lng(0, 0, m.unit_id)[1]}
            for m in snap.mobile_units
        ],
        "scenario_id": snap.scenario.scenario_id,
    }


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "has_gemini_key": bool(os.getenv("GEMINI_API_KEY", "").strip()),
    }


@app.get("/api/demo/presets")
def get_presets() -> dict[str, Any]:
    return {"presets": PRESET_NAMES}


@app.get("/api/demo/study-area")
def get_study_area() -> dict[str, Any]:
    import json

    p = Path("data/gis/study_area.geojson")
    if not p.exists():
        p = Path("data/gulberg_study_area.geojson")
    return json.loads(p.read_text(encoding="utf-8"))


@app.get("/api/demo/gis/{layer_name}")
def get_gis_layer(layer_name: str) -> dict[str, Any]:
    import json
    from fastapi import HTTPException

    layer_map = {
        "study_area": Path("data/gis/study_area.geojson"),
        "landuse": Path("data/gis/landuse_clipped.geojson"),
        "building1": Path("data/gis/building1clipped.geojson"),
        "building2": Path("data/gis/building2clipped.geojson"),
        "highway": Path("data/gis/highway_clipped.geojson"),
    }
    p = layer_map.get(layer_name)
    if p is None or not p.exists():
        raise HTTPException(status_code=404, detail=f"GIS layer '{layer_name}' not found")
    return json.loads(p.read_text(encoding="utf-8"))


@app.post("/api/demo/snapshot")
def post_snapshot(req: DemoSnapshotRequest) -> dict[str, Any]:
    snap = build_demo_snapshot(
        preset_name=req.preset_name,
        ev_id=req.ev_id,
        traffic_override=req.traffic_override,
        preference=req.preference,
        max_wait_min=req.max_wait_min,
        grid_load_override_kw=req.grid_load_override_kw,
        grid_capacity_override_kw=req.grid_capacity_override_kw,
        mobile_available_override=req.mobile_available_override,
        ev_current_soc_pct=req.ev_current_soc_pct,
        ev_target_soc_pct=req.ev_target_soc_pct,
        ev_battery_kwh=req.ev_battery_kwh,
        ev_max_power_kw=req.ev_max_power_kw,
        mobile_energy_override_kwh=req.mobile_energy_override_kwh,
        mobile_power_override_kw=req.mobile_power_override_kw,
        mobile_slots_override=req.mobile_slots_override,
        station_id_override=req.station_id_override,
        station_status_override=req.station_status_override,
        station_power_override_kw=req.station_power_override_kw,
        station_wait_override_min=req.station_wait_override_min,
        station_price_override_pkr=req.station_price_override_pkr,
    )
    route_a = compute_nearest_station_route(snap)
    ra_dict = asdict(route_a)
    if route_a.destination_id:
        real_ra = route_on_lahore_graph(snap.selected_ev.ev_id, route_a.destination_id, snap.traffic_profile)
        if real_ra:
            ra_dict["path_coords"] = real_ra["path_coords"]
            ra_dict["distance_km"] = real_ra["distance_km"]
            ra_dict["travel_time_min"] = real_ra["travel_time_min"]
    return {"snapshot": _serialize_snapshot(snap), "route_a": ra_dict}


@app.post("/api/demo/analyze")
def post_analyze(req: DemoSnapshotRequest) -> dict[str, Any]:
    runner = None
    if req.offline_demo_mode:
        def _offline_demo_runner(_wf: Any, sc: Any) -> SchedulingDecisionContract:
            for st in sc.stations:
                gz = next(g for g in sc.grid_zones if g.grid_zone_id == st.grid_zone_id)
                for c in st.chargers:
                    if c.status == "available" and c.connector_type == sc.driver_request.connector_type and gz.headroom_kw > 0:
                        pwr = min(sc.driver_request.max_charge_power_kw, c.max_power_kw, gz.headroom_kw)
                        return SchedulingDecisionContract(
                            disposition="recommendation",
                            option_type="fixed_station",
                            station_id=st.station_id,
                            charger_id=c.charger_id,
                            requested_power_kw=pwr,
                            estimated_energy_kwh=sc.driver_request.required_energy_kwh,
                            rationale=f"Offline Demo Mode: selected available {st.name} ({c.charger_id}).",
                        )
            for mu in sc.mobile_units:
                if mu.status == "available" and mu.remaining_service_slots >= 1 and mu.remaining_energy_kwh >= sc.driver_request.required_energy_kwh:
                    return SchedulingDecisionContract(
                        disposition="recommendation",
                        option_type="mobile_unit",
                        mobile_unit_id=mu.unit_id,
                        requested_power_kw=min(sc.driver_request.max_charge_power_kw, mu.max_power_kw),
                        estimated_energy_kwh=sc.driver_request.required_energy_kwh,
                        rationale=f"Offline Demo Mode: dispatched mobile unit {mu.unit_id}.",
                    )
            return SchedulingDecisionContract(disposition="defer", option_type="defer", rationale="Offline Demo Mode: no feasible option.")
        runner = _offline_demo_runner

    out = run_map_comparison(
        preset_name=req.preset_name,
        ev_id=req.ev_id,
        traffic_override=req.traffic_override,
        preference=req.preference,
        max_wait_min=req.max_wait_min,
        grid_load_override_kw=req.grid_load_override_kw,
        grid_capacity_override_kw=req.grid_capacity_override_kw,
        mobile_available_override=req.mobile_available_override,
        ev_current_soc_pct=req.ev_current_soc_pct,
        ev_target_soc_pct=req.ev_target_soc_pct,
        ev_battery_kwh=req.ev_battery_kwh,
        ev_max_power_kw=req.ev_max_power_kw,
        mobile_energy_override_kwh=req.mobile_energy_override_kwh,
        mobile_power_override_kw=req.mobile_power_override_kw,
        mobile_slots_override=req.mobile_slots_override,
        station_id_override=req.station_id_override,
        station_status_override=req.station_status_override,
        station_power_override_kw=req.station_power_override_kw,
        station_wait_override_min=req.station_wait_override_min,
        station_price_override_pkr=req.station_price_override_pkr,
        runner=runner,
    )
    wf_res = out["workflow_result"]
    ra_dict = asdict(out["route_a"])
    rb_dict = asdict(out["route_b"])
    snap = out["snapshot"]
    if out["route_a"].destination_id:
        real_ra = route_on_lahore_graph(snap.selected_ev.ev_id, out["route_a"].destination_id, snap.traffic_profile)
        if real_ra:
            ra_dict["path_coords"] = real_ra["path_coords"]
            ra_dict["distance_km"] = real_ra["distance_km"]
            ra_dict["travel_time_min"] = real_ra["travel_time_min"]
    if out["route_b"].destination_id:
        real_rb = route_on_lahore_graph(snap.selected_ev.ev_id, out["route_b"].destination_id, snap.traffic_profile)
        if real_rb:
            rb_dict["path_coords"] = real_rb["path_coords"]
            rb_dict["distance_km"] = real_rb["distance_km"]
            rb_dict["travel_time_min"] = real_rb["travel_time_min"]

    return {
        "snapshot": _serialize_snapshot(snap),
        "route_a": ra_dict,
        "route_b": rb_dict,
        "same_destination": out["same_destination"],
        "tradeoff_explanation": out["tradeoff_explanation"],
        "workflow_result": {
            "arm": wf_res.arm,
            "status": wf_res.status,
            "disposition": wf_res.disposition,
            "is_simulated": wf_res.is_simulated,
            "recommendation": asdict(wf_res.recommendation) if wf_res.recommendation else None,
            "validation": asdict(wf_res.validation) if wf_res.validation else None,
            "error_message": wf_res.error_message,
            "agent_trace": wf_res.agent_trace,
            "total_tokens": wf_res.total_tokens,
        },
    }


@app.get("/api/research/cases")
def get_research_cases() -> dict[str, Any]:
    cases = load_evaluation_cases()
    return {
        "total": len(cases),
        "cases": [
            {
                "case_id": c.case_id,
                "category": c.category,
                "user_request_text": c.user_request_text,
                "expected_status": c.expected_status,
                "rationale": c.rationale,
            }
            for c in cases
        ],
    }


@app.get("/api/research/smoke")
def get_research_smoke() -> dict[str, Any]:
    smoke_path = Path("results/smoke/raw_exp-5171ff69.jsonl")
    if not smoke_path.exists():
        return {"records": []}
    import json

    records = [json.loads(line) for line in smoke_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {"records": records}


dist_dir = Path("frontend/dist")
if dist_dir.exists():
    app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")


def main() -> None:
    import uvicorn

    uvicorn.run("smartev.api:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
