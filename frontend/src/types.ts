export interface ChargerInfo {
  charger_id: string;
  connector_type: string;
  max_power_kw: number;
  status: 'available' | 'occupied' | 'offline';
}

export interface StationInfo {
  station_id: string;
  name: string;
  node_id: string;
  grid_zone_id: string;
  price_pkr_per_kwh: number;
  wait_time_min: number;
  lat: number;
  lng: number;
  chargers: ChargerInfo[];
}

export interface EVInfo {
  ev_id: string;
  label: string;
  node_id: string;
  current_soc_pct: number;
  target_soc_pct: number;
  battery_capacity_kwh: number;
  max_charge_power_kw: number;
  connector_type: string;
  lat: number;
  lng: number;
}

export interface GridZoneInfo {
  grid_zone_id: string;
  capacity_kw: number;
  current_load_kw: number;
  headroom_kw: number;
}

export interface MobileUnitInfo {
  unit_id: string;
  node_id: string;
  status: 'available' | 'busy' | 'offline';
  remaining_energy_kwh: number;
  max_power_kw: number;
  remaining_service_slots: number;
  price_pkr_per_kwh: number;
  lat: number;
  lng: number;
}

export interface RoadNodeInfo {
  node_id: string;
  x: number;
  y: number;
  label: string;
  lat: number;
  lng: number;
}

export interface RoadEdgeInfo {
  from_node: string;
  to_node: string;
  distance_km: number;
  free_flow_time_min: number;
  from_lat: number;
  from_lng: number;
  to_lat: number;
  to_lng: number;
}

export interface SnapshotData {
  district_name: string;
  is_synthetic: boolean;
  traffic_profile: 'free_flow' | 'moderate' | 'heavy';
  preference: 'balanced' | 'fastest' | 'cheapest' | 'shortest_distance';
  max_wait_min: number;
  selected_ev: EVInfo;
  all_evs: EVInfo[];
  nodes: RoadNodeInfo[];
  edges: RoadEdgeInfo[];
  stations: StationInfo[];
  grid_zones: GridZoneInfo[];
  mobile_units: MobileUnitInfo[];
  scenario_id: string;
}

export interface RouteMetrics {
  label: string;
  destination_id: string | null;
  destination_name: string;
  path_nodes: string[];
  path_coords?: [number, number][];
  distance_km: number | null;
  travel_time_min: number | null;
  wait_time_min: number | null;
  charging_energy_kwh: number;
  effective_power_kw: number | null;
  charging_time_min: number | null;
  total_service_time_min: number | null;
  estimated_cost_pkr: number | null;
  charger_available: boolean | null;
  grid_feasible: boolean | null;
  wait_feasible: boolean | null;
  battery_reachable: boolean | null;
  is_feasible: boolean;
  status_note: string;
}

export interface WorkflowResultData {
  arm: string;
  status: string;
  disposition: string | null;
  is_simulated: boolean;
  recommendation: Record<string, unknown> | null;
  validation: {
    is_valid: boolean;
    is_feasible: boolean;
    reason_codes: string[];
    messages: string[];
  } | null;
  error_message: string | null;
  agent_trace: Array<{ task_index: number; agent: string; raw: string }>;
  total_tokens: number | null;
}

export interface AnalyzeResponse {
  snapshot: SnapshotData;
  route_a: RouteMetrics;
  route_b: RouteMetrics;
  same_destination: boolean;
  tradeoff_explanation: string;
  workflow_result: WorkflowResultData;
}
