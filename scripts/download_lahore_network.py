"""Download and cache the drivable OpenStreetMap road network for Gulberg, Lahore."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import osmnx as ox

DEFAULT_GRAPHML = Path("data/lahore_gulberg.graphml")
DEFAULT_META = Path("data/lahore_gulberg_meta.json")
CENTER_LAT = 31.5150
CENTER_LNG = 74.3510
RADIUS_M = 1800


def download_network(force: bool = False) -> None:
    if DEFAULT_GRAPHML.exists() and not force:
        print(f"Network already exists at {DEFAULT_GRAPHML}. Use --force to re-download.")
        return

    DEFAULT_GRAPHML.parent.mkdir(parents=True, exist_ok=True)
    graph = ox.graph_from_point(
        (CENTER_LAT, CENTER_LNG),
        dist=RADIUS_M,
        network_type="drive",
        simplify=True,
    )
    graph = ox.add_edge_speeds(graph)
    graph = ox.add_edge_travel_times(graph)
    ox.save_graphml(graph, filepath=DEFAULT_GRAPHML)

    meta = {
        "source": "OpenStreetMap via OSMnx",
        "download_date_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Gulberg, Lahore, Pakistan (Main Boulevard, Liberty Market, MM Alam Road, Canal Road)",
        "center_lat": CENTER_LAT,
        "center_lng": CENTER_LNG,
        "radius_meters": RADIUS_M,
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
    }
    DEFAULT_META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Saved {DEFAULT_GRAPHML} ({meta['node_count']} nodes, {meta['edge_count']} edges).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download Gulberg, Lahore road network")
    parser.add_argument("--force", action="store_true", help="Re-download even if file exists")
    args = parser.parse_args()
    download_network(force=args.force)
