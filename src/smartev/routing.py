"""Pure-Python Dijkstra routing and service calculations for the SmartEV map demo."""

from __future__ import annotations

import heapq
from typing import Iterable

from smartev.map_models import RoadEdge, TrafficProfile

TRAFFIC_MULTIPLIERS: dict[TrafficProfile, float] = {
    "free_flow": 1.0,
    "moderate": 1.45,
    "heavy": 2.1,
}

# Simplified synthetic demo energy consumption assumption (kWh per km).
DEMO_KWH_PER_KM = 0.22


def build_adjacency(edges: Iterable[RoadEdge]) -> dict[str, list[RoadEdge]]:
    """Build an undirected adjacency list from bidirectional road edges."""
    adj: dict[str, list[RoadEdge]] = {}
    for e in edges:
        if e.from_node not in adj:
            adj[e.from_node] = []
        adj[e.from_node].append(e)
        if e.to_node not in adj:
            adj[e.to_node] = []
        adj[e.to_node].append(
            RoadEdge(
                from_node=e.to_node,
                to_node=e.from_node,
                distance_km=e.distance_km,
                free_flow_time_min=e.free_flow_time_min,
            )
        )
    return adj


def shortest_path_by_distance(
    edges: Iterable[RoadEdge],
    start_node: str,
    end_node: str,
    traffic_profile: TrafficProfile = "free_flow",
) -> tuple[list[str], float, float] | None:
    """Find shortest path by road distance (km) using Dijkstra; return (nodes, dist_km, travel_min)."""
    if start_node == end_node:
        return [start_node], 0.0, 0.0

    adj = build_adjacency(edges)
    if start_node not in adj:
        return None

    mult = TRAFFIC_MULTIPLIERS[traffic_profile]
    dist: dict[str, float] = {start_node: 0.0}
    time_acc: dict[str, float] = {start_node: 0.0}
    prev: dict[str, str] = {}
    heap: list[tuple[float, str]] = [(0.0, start_node)]

    while heap:
        cur_d, u = heapq.heappop(heap)
        if cur_d > dist.get(u, float("inf")):
            continue
        if u == end_node:
            path = []
            curr: str | None = end_node
            while curr is not None:
                path.append(curr)
                curr = prev.get(curr)
            path.reverse()
            return path, round(dist[end_node], 4), round(time_acc[end_node], 2)

        for edge in adj.get(u, []):
            v = edge.to_node
            nd = cur_d + edge.distance_km
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                time_acc[v] = time_acc[u] + edge.free_flow_time_min * mult
                prev[v] = u
                heapq.heappush(heap, (nd, v))

    return None


def compute_charging_energy_kwh(
    battery_capacity_kwh: float, current_soc_pct: float, target_soc_pct: float
) -> float:
    """Energy needed in kWh: battery_capacity * (target_soc - current_soc) / 100."""
    delta = max(0.0, target_soc_pct - current_soc_pct)
    return round(battery_capacity_kwh * delta / 100.0, 4)


def compute_effective_power_kw(
    ev_max_kw: float, charger_max_kw: float, grid_headroom_kw: float | None = None
) -> float | None:
    """Effective charging power: min(ev_max, charger_max, grid_headroom) when > 0."""
    candidates = [ev_max_kw, charger_max_kw]
    if grid_headroom_kw is not None:
        candidates.append(grid_headroom_kw)
    eff = min(candidates)
    return round(eff, 2) if eff > 0.0 else None


def compute_charging_time_min(energy_kwh: float, effective_power_kw: float | None) -> float | None:
    """Estimated charging time in minutes: (energy_kwh / effective_power_kw) * 60."""
    if effective_power_kw is None or effective_power_kw <= 0.0:
        return None
    return round((energy_kwh / effective_power_kw) * 60.0, 2)


def compute_estimated_cost_pkr(energy_kwh: float, price_pkr_per_kwh: float) -> float:
    """Estimated synthetic charging cost in PKR."""
    return round(energy_kwh * price_pkr_per_kwh, 2)


def compute_battery_reachable(
    battery_capacity_kwh: float, current_soc_pct: float, distance_km: float
) -> bool:
    """Simplified demo reachability: remaining kWh >= distance_km * DEMO_KWH_PER_KM."""
    remaining_kwh = (max(0.0, current_soc_pct) / 100.0) * battery_capacity_kwh
    return remaining_kwh >= (distance_km * DEMO_KWH_PER_KM)
