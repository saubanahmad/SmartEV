"""Real Gulberg, Lahore road-network routing using cached OSMnx GraphML."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import networkx as nx
from shapely import wkt

from smartev.map_models import TrafficProfile
from smartev.routing import TRAFFIC_MULTIPLIERS

LAHORE_GRAPHML = Path("data/lahore_study_area.graphml")

# Georeferenced coordinates distributed across the Gulberg, Lahore study area (synthetic)
ENTITY_COORDS: dict[str, tuple[float, float]] = {
    "ev-lahore-1": (31.5245, 74.3410),  # Gulberg II North-West
    "ev-lahore-2": (31.5085, 74.3485),  # Main Boulevard Central
    "ev-lahore-3": (31.4795, 74.3435),  # Gulberg III South
    "st-liberty": (31.5118, 74.3422),   # Liberty Market (Syn)
    "st-canal": (31.5230, 74.3610),     # Canal Road North-East (Syn)
    "st-hali": (31.5150, 74.3350),      # Hali Road West (Syn)
    "st-tech": (31.4820, 74.3590),      # Gulberg III South-East (Syn)
    "mob-gulberg-1": (31.5190, 74.3520),
    "mob-gulberg-2": (31.4930, 74.3510),
}


@lru_cache(maxsize=1)
def load_lahore_graph() -> nx.MultiDiGraph | None:
    """Load the cached Gulberg, Lahore GraphML network once."""
    if not LAHORE_GRAPHML.exists():
        return None
    graph = nx.read_graphml(LAHORE_GRAPHML)
    for _, _, _, data in graph.edges(keys=True, data=True):
        if "length" in data:
            data["length"] = float(data["length"])
        if "travel_time" in data:
            data["travel_time"] = float(data["travel_time"])
    return graph


def _nearest_node(graph: nx.MultiDiGraph, lat: float, lng: float) -> str:
    best_id = ""
    best_d2 = float("inf")
    for nid, data in graph.nodes(data=True):
        n_lat = float(data["y"])
        n_lng = float(data["x"])
        d2 = (n_lat - lat) ** 2 + (n_lng - lng) ** 2
        if d2 < best_d2:
            best_d2 = d2
            best_id = nid
    return best_id


def route_on_lahore_graph(
    from_id: str,
    to_id: str,
    traffic_profile: TrafficProfile = "free_flow",
) -> dict[str, Any] | None:
    """Compute shortest-distance route on the real Gulberg road network with full geometry."""
    graph = load_lahore_graph()
    if graph is None or from_id not in ENTITY_COORDS or to_id not in ENTITY_COORDS:
        return None

    u = _nearest_node(graph, *ENTITY_COORDS[from_id])
    v = _nearest_node(graph, *ENTITY_COORDS[to_id])
    try:
        node_path = nx.shortest_path(graph, u, v, weight="length")
    except nx.NetworkXNoPath:
        return None

    coords: list[list[float]] = []
    total_len_m = 0.0
    total_time_s = 0.0
    mult = TRAFFIC_MULTIPLIERS[traffic_profile]

    for a, b in zip(node_path[:-1], node_path[1:]):
        edge_dict = graph.get_edge_data(a, b)
        best_edge = min(edge_dict.values(), key=lambda d: float(d.get("length", 1e9)))
        total_len_m += float(best_edge.get("length", 0.0))
        total_time_s += float(best_edge.get("travel_time", 0.0)) * mult

        if "geometry" in best_edge:
            geom = wkt.loads(best_edge["geometry"])
            pts = [[round(lat, 6), round(lng, 6)] for lng, lat in geom.coords]
        else:
            pts = [
                [float(graph.nodes[a]["y"]), float(graph.nodes[a]["x"])],
                [float(graph.nodes[b]["y"]), float(graph.nodes[b]["x"])],
            ]
        if coords and coords[-1] == pts[0]:
            coords.extend(pts[1:])
        else:
            coords.extend(pts)

    return {
        "path_coords": coords,
        "distance_km": round(total_len_m / 1000.0, 2),
        "travel_time_min": round(total_time_s / 60.0, 2),
    }
