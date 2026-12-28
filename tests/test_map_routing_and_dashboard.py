"""Offline deterministic tests for map routing, presets, and Route A vs Route B."""

from smartev.agents import SchedulingDecisionContract
from smartev.map_dashboard import (
    PRESET_NAMES,
    build_demo_snapshot,
    compute_nearest_station_route,
    compute_smartev_route,
    render_map_iframe_html,
    run_map_comparison,
)
from smartev.map_models import RoadEdge
from smartev.routing import (
    compute_battery_reachable,
    compute_charging_energy_kwh,
    compute_charging_time_min,
    compute_effective_power_kw,
    compute_estimated_cost_pkr,
    shortest_path_by_distance,
)


def test_dijkstra_shortest_path_and_unreachable():
    edges = [
        RoadEdge("a", "b", 2.0, 4.0),
        RoadEdge("b", "c", 3.0, 6.0),
        RoadEdge("a", "c", 10.0, 20.0),
    ]
    res = shortest_path_by_distance(edges, "a", "c", "free_flow")
    assert res == (["a", "b", "c"], 5.0, 10.0)

    heavy = shortest_path_by_distance(edges, "a", "c", "heavy")
    assert heavy is not None
    assert heavy[0] == ["a", "b", "c"]
    assert heavy[1] == 5.0
    assert heavy[2] > 10.0

    assert shortest_path_by_distance(edges, "a", "z") is None


def test_service_calculation_formulas():
    energy = compute_charging_energy_kwh(60.0, 20.0, 80.0)
    assert energy == 36.0
    eff = compute_effective_power_kw(50.0, 40.0, 30.0)
    assert eff == 30.0
    assert compute_effective_power_kw(50.0, 40.0, 0.0) is None
    assert compute_charging_time_min(36.0, 30.0) == 72.0
    assert compute_estimated_cost_pkr(36.0, 70.0) == 2520.0
    assert compute_battery_reachable(60.0, 20.0, 5.0) is True
    assert compute_battery_reachable(60.0, 1.0, 50.0) is False


def test_all_eight_presets_and_nearest_station_baseline():
    assert len(PRESET_NAMES) == 8
    for preset in PRESET_NAMES:
        snap = build_demo_snapshot(preset_name=preset)
        assert snap.is_synthetic is True
        assert snap.scenario.is_synthetic is True

    # Normal preset has an available nearest station (st-hali)
    normal = build_demo_snapshot("Normal charging demand", ev_id="ev-lahore-1")
    route_a_norm = compute_nearest_station_route(normal)
    assert route_a_norm.destination_id == "st-hali"
    assert route_a_norm.is_feasible is True

    # In "Nearest station congested", st-hali is congested -> infeasible
    congested = build_demo_snapshot("Nearest station congested", ev_id="ev-lahore-1")
    route_a = compute_nearest_station_route(congested)
    assert route_a.destination_id == "st-hali"
    assert route_a.is_feasible is False


def test_run_map_comparison_with_mocked_smartev():
    seen_queries = []

    def fake_runner(wf, sc):
        seen_queries.append(wf.user_request_text)
        return SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-canal",
            charger_id="chg-can-1",
            requested_power_kw=25.0,
            estimated_energy_kwh=sc.driver_request.required_energy_kwh,
            rationale="Canal Plaza is available.",
        )

    out = run_map_comparison(
        preset_name="Nearest station congested",
        ev_id="ev-lahore-1",
        traffic_override="moderate",
        preference="fastest",
        max_wait_min=15.0,
        runner=fake_runner,
    )
    assert "Traffic=moderate" in seen_queries[0]
    assert "Preference=fastest" in seen_queries[0]
    assert "MaxWait=15.0" in seen_queries[0]
    assert out["route_a"].destination_id == "st-hali"
    assert out["route_a"].is_feasible is False
    assert out["route_b"].destination_id == "st-canal"
    assert out["route_b"].is_feasible is True
    assert out["route_b"].effective_power_kw == 25.0  # respects requested_power_kw
    assert out["same_destination"] is False
    assert "<iframe" in out["map_html"]

    # Mobile, defer, and error outcomes do not invent a fixed-station route
    defer_out = run_map_comparison(
        preset_name="All reachable fixed stations unavailable",
        ev_id="ev-lahore-1",
        runner=lambda _w, _s: SchedulingDecisionContract(disposition="defer", option_type="defer"),
    )
    assert defer_out["route_b"].path_nodes == []

    err_out = run_map_comparison(
        preset_name="Normal charging demand",
        ev_id="ev-lahore-1",
        runner=lambda _w, _s: "bad-json",
    )
    assert err_out["route_b"].is_feasible is False
    assert err_out["route_b"].path_nodes == []

    html_str = render_map_iframe_html(out["snapshot"], out["route_a"], out["route_b"])
    assert "Synthetic Gulberg-Model District" in html_str
    assert "ev-lahore-1" in html_str
    assert "ev-lahore-2" in html_str
    assert "ev-lahore-3" in html_str


def test_rejected_fixed_station_preserves_route_and_mobile_wait_boundary():
    # Rejected fixed-station recommendation preserves destination & path with is_feasible=False
    rej_out = run_map_comparison(
        preset_name="Limited grid capacity",
        ev_id="ev-lahore-1",
        runner=lambda _w, _s: SchedulingDecisionContract(
            disposition="recommendation",
            option_type="fixed_station",
            station_id="st-canal",
            charger_id="chg-can-1",
            requested_power_kw=50.0,  # exceeds 15 kW headroom
        ),
    )
    assert rej_out["route_b"].destination_id == "st-canal"
    assert len(rej_out["route_b"].path_nodes) >= 2
    assert rej_out["route_b"].is_feasible is False
    assert "Rejected" in rej_out["tradeoff_explanation"]

    # Mobile dispatch arrival time > max_wait_min -> wait_feasible=False, is_feasible=False
    mob_out = run_map_comparison(
        preset_name="Mobile charging required",
        ev_id="ev-lahore-1",
        max_wait_min=1.0,  # mob-gulberg-1 (n6) -> n1 is > 1.0 min
        runner=lambda _w, sc: SchedulingDecisionContract(
            disposition="recommendation",
            option_type="mobile_unit",
            mobile_unit_id="mob-gulberg-1",
            requested_power_kw=30.0,
            estimated_energy_kwh=sc.driver_request.required_energy_kwh,
        ),
    )
    assert "Mobile Dispatch" in mob_out["route_b"].destination_name
    assert mob_out["route_b"].wait_feasible is False
    assert mob_out["route_b"].is_feasible is False

    # Custom EV override changes energy needed
    custom_snap = build_demo_snapshot(
        preset_name="Normal charging demand",
        ev_id="ev-lahore-1",
        ev_current_soc_pct=10.0,
        ev_target_soc_pct=90.0,
        ev_battery_kwh=100.0,
    )
    assert custom_snap.scenario.driver_request.required_energy_kwh == 80.0


def test_station_and_grid_overrides_affect_scenario_and_routes():
    captured_scenarios = []

    def fake_runner(_wf, sc):
        captured_scenarios.append(sc)
        return SchedulingDecisionContract(disposition="defer", option_type="defer")

    out = run_map_comparison(
        preset_name="Normal charging demand",
        ev_id="ev-lahore-1",
        station_id_override="st-hali",
        station_status_override="occupied",
        station_power_override_kw=35.0,
        station_wait_override_min=30.0,
        station_price_override_pkr=95.0,
        grid_capacity_override_kw=250.0,
        grid_load_override_kw=240.0,
        runner=fake_runner,
    )
    assert len(captured_scenarios) == 1
    sc = captured_scenarios[0]
    st_hali = next(s for s in sc.stations if s.station_id == "st-hali")
    assert st_hali.chargers[0].status == "occupied"
    assert st_hali.chargers[0].max_power_kw == 35.0
    assert st_hali.price_per_kwh == 95.0
    assert sc.grid_zones[0].capacity_kw == 250.0
    assert sc.grid_zones[0].current_load_kw == 240.0

    assert out["route_a"].destination_id == "st-hali"
    assert out["route_a"].is_feasible is False
    assert out["route_a"].charger_available is False
    assert out["snapshot"].grid_zones[0].headroom_kw == 10.0

    # Preset synchronization: Nearest station congested selects st-hali for ev-lahore-1
    congested = build_demo_snapshot("Nearest station congested", ev_id="ev-lahore-1")
    nearest = compute_nearest_station_route(congested)
    assert nearest.destination_id == "st-hali"
    st_con = next(s for s in congested.stations if s.station_id == "st-hali")
    assert st_con.chargers[0].status == "occupied"
    assert st_con.wait_time_min == 25.0
