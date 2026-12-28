# SmartEV Map Demo Assumptions

All geography, road edges, traffic profiles, stations, EVs, prices, and mobile units in `data/demo_city.json` are **synthetic** (a fictional Lahore-inspired district). They do not represent real Lahore traffic, live operator availability, or real-world reservations.

## Route & Service Formulas

- **Route distance (km):** Sum of `distance_km` along the shortest path found by pure-Python Dijkstra (`heapq`).
- **Route travel time (min):** Sum of `free_flow_time_min × traffic_multiplier`, where multipliers are `free_flow = 1.0`, `moderate = 1.45`, `heavy = 2.1`.
- **Charging energy (kWh):** `battery_capacity_kwh × (target_soc_pct − current_soc_pct) / 100`.
- **Effective charging power (kW):** `min(ev_max_power_kw, charger_max_power_kw, grid_headroom_kw)` when positive; otherwise `None`.
- **Estimated charging time (min):** `(charging_energy_kwh / effective_power_kw) × 60`.
- **Estimated cost (PKR):** `charging_energy_kwh × price_pkr_per_kwh` (synthetic PKR/kWh).
- **Total service time (min):** `travel_time_min + wait_time_min + charging_time_min`.
- **Battery reachability:** Simplified demo estimate comparing remaining battery energy `(current_soc_pct / 100) × battery_capacity_kwh` against `distance_km × 0.22 kWh/km`.
- **Map rendering:** Interactive Leaflet map with the standard key-free OpenStreetMap tile layer (`https://tile.openstreetmap.org/{z}/{x}/{y}.png`, `© OpenStreetMap contributors`), clipped to an irregular road-following polygon (`data/gulberg_study_area.geojson`, labeled *"SmartEV Study Area — Gulberg, Lahore"*), and real Gulberg, Lahore drivable road-network routing (`data/lahore_gulberg.graphml`, 1,936 nodes, 4,828 edges downloaded via OSMnx; metadata in `data/lahore_gulberg_meta.json`).

## Workflow Context Passed to Agents

- In the map demo, `run_map_comparison` passes `traffic_profile`, `preference`, `max_wait_min`, and station-by-station `wait_time_min` and `price_pkr_per_kwh` in `user_request_text` to `build_multi_agent_workflow`.
- **Interactive Overrides:** Editing EV, station, grid, or mobile controls in the map tab updates both the map preview and the `Scenario` passed to `run_map_comparison`. Grid capacity and load overrides are shared across both synthetic grid zones (`gz-north`, `gz-south`) for compact UI control.
- The formal 15-case experiment (`src/smartev/experiment.py`) and `data/evaluation_cases.json` remain completely separate and unchanged.
