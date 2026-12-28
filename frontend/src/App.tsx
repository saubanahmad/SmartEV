import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  BatteryCharging,
  CheckCircle2,
  Cpu,
  FlaskConical,
  LayoutDashboard,
  MapPin,
  Sliders,
  Zap,
  ChevronRight,
  Play,
} from 'lucide-react';
import { CityMap } from './components/CityMap';
import { EvIllustration, getEvDisplayName } from './components/EvIllustration';
import type { AnalyzeResponse, RouteMetrics, SnapshotData, WorkflowResultData } from './types';

type NavTab = 'dashboard' | 'network' | 'scenario' | 'agents' | 'research';

export function App() {
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard');
  const [presets, setPresets] = useState<string[]>(['Normal charging demand']);
  const [preset, setPreset] = useState('Normal charging demand');
  const [evId, setEvId] = useState('ev-lahore-1');
  const [traffic, setTraffic] = useState<'free_flow' | 'moderate' | 'heavy'>('free_flow');
  const [preference, setPreference] = useState<'balanced' | 'fastest' | 'cheapest' | 'shortest_distance'>('balanced');
  const [maxWait, setMaxWait] = useState(20);
  const [offlineDemoMode, setOfflineDemoMode] = useState(true);
  const [hasGeminiKey, setHasGeminiKey] = useState(false);

  const [snapshot, setSnapshot] = useState<SnapshotData | null>(null);
  const [routeA, setRouteA] = useState<RouteMetrics | null>(null);
  const [routeB, setRouteB] = useState<RouteMetrics | null>(null);
  const [wfResult, setWfResult] = useState<WorkflowResultData | null>(null);
  const [tradeoff, setTradeoff] = useState<string>('');
  const [sameDest, setSameDest] = useState(false);
  const [outdated, setOutdated] = useState(false);
  const [loading, setLoading] = useState(false);
  const [selectedStationId, setSelectedStationId] = useState<string | null>(null);
  const [researchCases, setResearchCases] = useState<Array<Record<string, string>>>([]);

  const fetchSnapshot = useCallback(async () => {
    const res = await fetch('/api/demo/snapshot', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        preset_name: preset,
        ev_id: evId,
        traffic_override: traffic,
        preference,
        max_wait_min: maxWait,
      }),
    });
    const data = await res.json();
    setSnapshot(data.snapshot);
    setRouteA(data.route_a);
    setOutdated(true);
  }, [preset, evId, traffic, preference, maxWait]);

  useEffect(() => {
    fetch('/api/health')
      .then((r) => r.json())
      .then((d) => {
        setHasGeminiKey(Boolean(d.has_gemini_key));
        if (d.has_gemini_key) setOfflineDemoMode(false);
      })
      .catch(() => {});
    fetch('/api/demo/presets')
      .then((r) => r.json())
      .then((d) => {
        if (d.presets?.length) setPresets(d.presets);
      })
      .catch(() => {});
    fetch('/api/research/cases')
      .then((r) => r.json())
      .then((d) => setResearchCases(d.cases ?? []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    fetchSnapshot();
  }, [fetchSnapshot]);

  const handleAnalyze = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/demo/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          preset_name: preset,
          ev_id: evId,
          traffic_override: traffic,
          preference,
          max_wait_min: maxWait,
          offline_demo_mode: offlineDemoMode,
        }),
      });
      const data: AnalyzeResponse = await res.json();
      setSnapshot(data.snapshot);
      setRouteA(data.route_a);
      setRouteB(data.route_b);
      setWfResult(data.workflow_result);
      setTradeoff(data.tradeoff_explanation);
      setSameDest(data.same_destination);
      setOutdated(false);
      if (data.route_b.destination_id) {
        setSelectedStationId(data.route_b.destination_id);
      }
    } finally {
      setLoading(false);
    }
  };

  const selEv = snapshot?.selected_ev;
  const estRangeKm = selEv ? Math.round(((selEv.current_soc_pct / 100) * selEv.battery_capacity_kwh) / 0.22) : 0;
  const availChargers = snapshot
    ? snapshot.stations.reduce((acc, s) => acc + s.chargers.filter((c) => c.status === 'available').length, 0)
    : 0;
  const totalHeadroom = snapshot
    ? Math.round(snapshot.grid_zones.reduce((acc, g) => acc + g.headroom_kw, 0))
    : 0;

  return (
    <div className="min-h-screen bg-[#0b0f13] text-slate-100 flex flex-col lg:flex-row">
      {/* Left Sidebar */}
      <aside className="w-full lg:w-64 bg-[#10151b] border-r border-slate-800/80 flex flex-col justify-between p-4 shrink-0">
        <div className="space-y-6">
          <div className="flex items-center gap-2.5 px-1">
            <div className="w-9 h-9 rounded-xl bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center text-emerald-400">
              <Zap className="w-5 h-5" />
            </div>
            <div>
              <div className="font-bold tracking-tight text-base text-white">SmartEV</div>
              <div className="text-[11px] text-emerald-400/90 font-medium">Synthetic Control Center</div>
            </div>
          </div>

          <nav className="space-y-1 text-sm">
            {[
              { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
              { id: 'network', label: 'Charging Network', icon: MapPin },
              { id: 'scenario', label: 'Scenario Config', icon: Sliders },
              { id: 'agents', label: 'Agent Activity', icon: Cpu },
              { id: 'research', label: 'Research & Cases', icon: FlaskConical },
            ].map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id as NavTab)}
                  className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg transition text-left ${
                    active
                      ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-medium'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          <div>
            <div className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold px-1 mb-2">
              Synthetic Fleet
            </div>
            <div className="space-y-2">
              {(snapshot?.all_evs ?? []).map((ev) => {
                const active = ev.ev_id === evId;
                const rng = Math.round(((ev.current_soc_pct / 100) * ev.battery_capacity_kwh) / 0.22);
                return (
                  <button
                    key={ev.ev_id}
                    onClick={() => setEvId(ev.ev_id)}
                    className={`w-full p-2.5 rounded-xl border text-left transition flex items-center gap-3 ${
                      active
                        ? 'bg-[#161e27] border-emerald-500/60 shadow-lg shadow-emerald-950/20'
                        : 'bg-[#121820] border-slate-800/80 hover:border-slate-700'
                    }`}
                  >
                    <div className="w-14 shrink-0">
                      <EvIllustration evId={ev.ev_id} className="w-14 h-9" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-semibold text-slate-200 truncate">{getEvDisplayName(ev.ev_id, ev.label)}</div>
                      <div className="text-[11px] text-slate-400 flex items-center justify-between mt-0.5">
                        <span className={ev.current_soc_pct < 20 ? 'text-amber-400' : 'text-emerald-400'}>
                          {ev.current_soc_pct}%
                        </span>
                        <span>{rng} km</span>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </aside>

      {/* Center Content */}
      <main className="flex-1 p-5 overflow-y-auto space-y-5">
        {/* Top Bar */}
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-white tracking-tight">
              {activeTab === 'dashboard' && 'SmartEV Mobility Control Center'}
              {activeTab === 'network' && 'Synthetic Charging Network & Grid Zones'}
              {activeTab === 'scenario' && 'Scenario & Condition Configuration'}
              {activeTab === 'agents' && 'Multi-Agent Workflow & Validator Trace'}
              {activeTab === 'research' && 'Research Benchmark & Preliminary Smoke'}
            </h1>
            <p className="text-xs text-slate-400 mt-0.5">
              Preset: <span className="text-emerald-400 font-medium">{preset}</span> • Traffic:{' '}
              <span className="text-slate-200">{traffic}</span>
              {outdated && routeB && (
                <span className="ml-2 text-amber-400 font-medium">• Parameters changed — re-run analysis</span>
              )}
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span
              className={`px-2.5 py-1 rounded-full border ${
                hasGeminiKey
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                  : 'bg-slate-800 border-slate-700 text-slate-300'
              }`}
            >
              {hasGeminiKey ? 'Gemini Key Configured' : 'No Gemini Key (Offline Mode)'}
            </span>
          </div>
        </header>

        {activeTab === 'dashboard' && (
          <>
            {/* KPI Row */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {[
                { label: 'Synthetic EVs', value: snapshot?.all_evs.length ?? 0, sub: 'Gulberg District' },
                { label: 'Charging Stations', value: snapshot?.stations.length ?? 0, sub: 'Simulated Nodes' },
                { label: 'Available Chargers', value: availChargers, sub: 'Ready Now' },
                { label: 'Grid Headroom', value: `${totalHeadroom} kW`, sub: 'Combined Zones' },
              ].map((k) => (
                <div key={k.label} className="p-3.5 rounded-xl bg-[#121820] border border-slate-800/80">
                  <div className="text-[11px] text-slate-400">{k.label}</div>
                  <div className="text-xl font-bold text-white mt-0.5">{k.value}</div>
                  <div className="text-[11px] text-emerald-400/80 mt-0.5">{k.sub}</div>
                </div>
              ))}
            </div>

            {/* Interactive Map */}
            <CityMap
              snapshot={snapshot}
              routeA={routeA}
              routeB={routeB}
              selectedStationId={selectedStationId}
              onSelectStation={(id) => setSelectedStationId(id)}
            />

            {/* Charging Station Cards */}
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2.5">
                Charging Stations (Click to highlight on map)
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
                {(snapshot?.stations ?? []).map((st) => {
                  const avail = st.chargers.filter((c) => c.status === 'available').length;
                  const maxKw = Math.max(...st.chargers.map((c) => c.max_power_kw));
                  const isRec = routeB?.destination_id === st.station_id && routeB.is_feasible;
                  const isSel = selectedStationId === st.station_id;
                  return (
                    <button
                      key={st.station_id}
                      onClick={() => setSelectedStationId(st.station_id)}
                      className={`p-3.5 rounded-xl border text-left transition ${
                        isRec
                          ? 'bg-emerald-950/25 border-emerald-500 shadow-lg shadow-emerald-950/30'
                          : isSel
                          ? 'bg-[#161e27] border-slate-500'
                          : 'bg-[#121820] border-slate-800/80 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-white truncate">{st.name}</span>
                        {isRec && (
                          <span className="px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[10px] font-semibold">
                            SmartEV
                          </span>
                        )}
                      </div>
                      <div className="mt-2 grid grid-cols-3 gap-1 text-[11px] text-slate-400">
                        <div>
                          <div className="text-slate-500">Slots</div>
                          <div className={avail > 0 ? 'text-emerald-400 font-medium' : 'text-red-400 font-medium'}>
                            {avail}/{st.chargers.length}
                          </div>
                        </div>
                        <div>
                          <div className="text-slate-500">Power</div>
                          <div className="text-slate-200 font-medium">{maxKw} kW</div>
                        </div>
                        <div>
                          <div className="text-slate-500">Price</div>
                          <div className="text-slate-200 font-medium">{st.price_pkr_per_kwh} PKR</div>
                        </div>
                      </div>
                      <div className="mt-2 text-[11px] text-slate-400">Wait: {st.wait_time_min} min</div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Route Comparison Panel */}
            {routeA && routeB && (
              <div className="p-4 rounded-xl bg-[#121820] border border-slate-800/80 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-white">
                    Route A (Nearest Station) vs Route B (SmartEV)
                    {sameDest && (
                      <span className="ml-2 text-xs text-emerald-400 font-normal">
                        • Same destination (visual offset only)
                      </span>
                    )}
                  </h2>
                </div>
                {tradeoff && <p className="text-xs text-slate-300 bg-[#0d1217] p-2.5 rounded-lg border border-slate-800">{tradeoff}</p>}
                {!routeB.is_feasible && (
                  <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-200 space-y-1">
                    <div className="font-semibold text-red-300">
                      AI-proposed station — rejected ({routeB.destination_name})
                    </div>
                    {wfResult?.validation?.reason_codes.includes('GRID_HEADROOM_EXCEEDED') ? (() => {
                      const st = snapshot?.stations.find((s) => s.station_id === routeB.destination_id);
                      const gz = snapshot?.grid_zones.find((g) => g.grid_zone_id === st?.grid_zone_id);
                      const reqKw = snapshot?.selected_ev.max_charge_power_kw ?? 0;
                      const headKw = gz?.headroom_kw ?? 0;
                      const excessKw = Math.max(0, +(reqKw - headKw).toFixed(1));
                      return (
                        <div className="space-y-0.5 text-slate-200">
                          <div>Recommendation rejected — insufficient electrical grid capacity.</div>
                          <div className="text-[11px] text-slate-300">
                            Requested: <b>{reqKw} kW</b> | Available Headroom: <b>{headKw} kW</b> | Excess: <b>{excessKw} kW</b> | Station: <b>{st?.name ?? routeB.destination_id}</b> | Grid Zone: <b>{gz?.grid_zone_id ?? 'N/A'}</b> | Outcome: <b>Rejected ({wfResult.validation.reason_codes.join(', ')})</b>
                          </div>
                        </div>
                      );
                    })() : (
                      <div className="text-[11px] text-slate-300">
                        {wfResult?.validation?.messages?.join(' ') || 'Recommendation failed deterministic constraint validation.'}
                      </div>
                    )}
                  </div>
                )}
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="text-slate-400 border-b border-slate-800">
                      <tr>
                        <th className="py-2 pr-4">Metric</th>
                        <th className="py-2 pr-4 text-amber-300">Route A (Nearest)</th>
                        <th className={`py-2 ${routeB.is_feasible ? 'text-emerald-400' : 'text-red-400'}`}>
                          {routeB.is_feasible ? 'Route B (SmartEV)' : 'Route B (AI-proposed — rejected)'}
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60 text-slate-200">
                      <tr>
                        <td className="py-2 pr-4 text-slate-400">Destination</td>
                        <td className="py-2 pr-4">{routeA.destination_name}</td>
                        <td className="py-2">{routeB.destination_name}</td>
                      </tr>
                      <tr>
                        <td className="py-2 pr-4 text-slate-400">Distance (km)</td>
                        <td className="py-2 pr-4">{routeA.distance_km ?? 'N/A'}</td>
                        <td className="py-2">{routeB.distance_km ?? 'N/A'}</td>
                      </tr>
                      <tr>
                        <td className="py-2 pr-4 text-slate-400">Travel / Wait / Charge (min)</td>
                        <td className="py-2 pr-4">
                          {routeA.travel_time_min ?? 'N/A'} / {routeA.wait_time_min ?? 'N/A'} / {routeA.charging_time_min ?? 'N/A'}
                        </td>
                        <td className="py-2">
                          {routeB.travel_time_min ?? 'N/A'} / {routeB.wait_time_min ?? 'N/A'} / {routeB.charging_time_min ?? 'N/A'}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-2 pr-4 text-slate-400">Total Service Time (min)</td>
                        <td className="py-2 pr-4">{routeA.total_service_time_min ?? 'N/A'}</td>
                        <td className="py-2">{routeB.total_service_time_min ?? 'N/A'}</td>
                      </tr>
                      <tr>
                        <td className="py-2 pr-4 text-slate-400">Est. Cost (PKR)</td>
                        <td className="py-2 pr-4">{routeA.estimated_cost_pkr ?? 'N/A'}</td>
                        <td className="py-2">{routeB.estimated_cost_pkr ?? 'N/A'}</td>
                      </tr>
                      <tr>
                        <td className="py-2 pr-4 text-slate-400">Feasible</td>
                        <td className="py-2 pr-4">{routeA.is_feasible ? 'Yes' : 'No'}</td>
                        <td className="py-2">{routeB.is_feasible ? 'Yes' : 'No'}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}

        {activeTab === 'network' && snapshot && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {snapshot.grid_zones.map((gz) => (
                <div key={gz.grid_zone_id} className="p-4 rounded-xl bg-[#121820] border border-slate-800">
                  <div className="flex justify-between text-sm font-semibold">
                    <span>Grid Zone: {gz.grid_zone_id}</span>
                    <span className="text-emerald-400">{gz.headroom_kw} kW headroom</span>
                  </div>
                  <div className="mt-2 h-2.5 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-emerald-500"
                      style={{ width: `${Math.min(100, (gz.current_load_kw / gz.capacity_kw) * 100)}%` }}
                    />
                  </div>
                  <div className="mt-1.5 text-xs text-slate-400">
                    Load: {gz.current_load_kw} kW / Capacity: {gz.capacity_kw} kW
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'scenario' && (
          <div className="p-5 rounded-xl bg-[#121820] border border-slate-800 space-y-4 max-w-2xl">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Scenario Preset</label>
              <select
                value={preset}
                onChange={(e) => setPreset(e.target.value)}
                className="w-full bg-[#0b0f13] border border-slate-700 rounded-lg px-3 py-2 text-sm"
              >
                {presets.map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Traffic Profile</label>
                <select
                  value={traffic}
                  onChange={(e) => setTraffic(e.target.value as 'free_flow' | 'moderate' | 'heavy')}
                  className="w-full bg-[#0b0f13] border border-slate-700 rounded-lg px-3 py-2 text-sm"
                >
                  <option value="free_flow">Free Flow</option>
                  <option value="moderate">Moderate</option>
                  <option value="heavy">Heavy</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Max Wait Tolerance (min)</label>
                <input
                  type="number"
                  value={maxWait}
                  onChange={(e) => setMaxWait(Number(e.target.value))}
                  className="w-full bg-[#0b0f13] border border-slate-700 rounded-lg px-3 py-2 text-sm"
                />
              </div>
            </div>
          </div>
        )}

        {activeTab === 'agents' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              {['Driver Agent', 'Station Agent', 'Grid Agent', 'Mobile Agent', 'Scheduling Agent', 'Deterministic Validator'].map(
                (step, i, arr) => (
                  <React.Fragment key={step}>
                    <div className="px-3 py-2 rounded-lg bg-[#121820] border border-slate-800 text-slate-200 font-medium">
                      {step}
                    </div>
                    {i < arr.length - 1 && <ChevronRight className="w-4 h-4 text-emerald-400" />}
                  </React.Fragment>
                )
              )}
            </div>
            {wfResult ? (
              <div className="p-4 rounded-xl bg-[#121820] border border-slate-800 space-y-3">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  {wfResult.status === 'success' ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-amber-400" />
                  )}
                  <span>Status: {wfResult.status} | Disposition: {wfResult.disposition}</span>
                </div>
                {wfResult.validation && (
                  <div className="text-xs text-slate-300">
                    Validator Codes: {wfResult.validation.reason_codes.join(', ')}
                  </div>
                )}
                {wfResult.agent_trace.length > 0 ? (
                  <div className="space-y-2">
                    {wfResult.agent_trace.map((t, idx) => {
                      let parsed: Record<string, unknown> | null = null;
                      try {
                        const obj = JSON.parse(t.raw);
                        if (obj && typeof obj === 'object' && !Array.isArray(obj)) parsed = obj;
                      } catch {
                        parsed = null;
                      }
                      return (
                        <div key={idx} className="bg-[#0b0f13] p-3 rounded-lg border border-slate-800 text-xs space-y-2 overflow-hidden">
                          <div className="font-medium text-emerald-300">{t.agent}</div>
                          {parsed ? (
                            <div className="grid grid-cols-1 gap-1.5">
                              {Object.entries(parsed).map(([k, v]) => (
                                <div key={k} className="flex flex-col sm:flex-row sm:gap-2 border-b border-slate-800/60 pb-1 last:border-b-0">
                                  <span className="text-slate-400 font-medium shrink-0 sm:w-44 break-words">{k}:</span>
                                  <span className="text-slate-200 break-words whitespace-pre-wrap">
                                    {typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v)}
                                  </span>
                                </div>
                              ))}
                            </div>
                          ) : (
                            <div className="text-slate-300 whitespace-pre-wrap break-words">{t.raw}</div>
                          )}
                          <details className="pt-1">
                            <summary className="cursor-pointer text-[11px] text-slate-400 hover:text-slate-200">Raw JSON</summary>
                            <pre className="mt-1.5 text-[11px] text-slate-400 whitespace-pre-wrap break-all bg-[#080b0e] p-2 rounded border border-slate-800/80">
                              {t.raw}
                            </pre>
                          </details>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="text-xs text-slate-400">No per-agent trace recorded for this run.</div>
                )}
              </div>
            ) : (
              <div className="text-xs text-slate-400">Run Multi-Agent Analysis to inspect actual workflow outputs.</div>
            )}
          </div>
        )}

        {activeTab === 'research' && (
          <div className="p-4 rounded-xl bg-[#121820] border border-slate-800 space-y-3">
            <div className="text-sm font-semibold text-white">Frozen 15-Case Benchmark (Single-Agent vs Multi-Agent)</div>
            <p className="text-xs text-slate-400">
              Full 15-case live Gemini experiment is pending authorization. Below are the 15 fixed synthetic cases.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Case ID</th>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3">Expected</th>
                    <th className="py-2">Request</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {researchCases.map((c) => (
                    <tr key={c.case_id}>
                      <td className="py-2 pr-3 font-mono text-emerald-400">{c.case_id}</td>
                      <td className="py-2 pr-3 capitalize">{c.category}</td>
                      <td className="py-2 pr-3">{c.expected_status}</td>
                      <td className="py-2 text-slate-300">{c.user_request_text}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>

      {/* Right Panel */}
      <aside className="w-full lg:w-80 bg-[#10151b] border-l border-slate-800/80 p-4 space-y-4 shrink-0">
        <div className="p-4 rounded-xl bg-[#141a21] border border-slate-800">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-300">Vehicle Stats</span>
            <BatteryCharging className="w-4 h-4 text-emerald-400" />
          </div>
          {selEv && (
            <>
              <EvIllustration evId={selEv.ev_id} className="w-full h-32" />
              <div className="text-center text-xs font-semibold text-slate-200 mt-1">
                {getEvDisplayName(selEv.ev_id, selEv.label)}
              </div>
              <div className="grid grid-cols-3 gap-2 text-center mt-2 pt-2 border-t border-slate-800">
                <div>
                  <div className="text-[11px] text-slate-400">Battery</div>
                  <div className="text-sm font-bold text-emerald-400">{selEv.current_soc_pct}%</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-400">Range</div>
                  <div className="text-sm font-bold text-white">{estRangeKm} km</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-400">Target</div>
                  <div className="text-sm font-bold text-white">{selEv.target_soc_pct}%</div>
                </div>
              </div>
            </>
          )}
        </div>

        <div className="p-4 rounded-xl bg-[#141a21] border border-slate-800 space-y-3">
          <div className="text-xs font-semibold text-slate-300">Analysis Controls</div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Preset Scenario</label>
            <select
              value={preset}
              onChange={(e) => setPreset(e.target.value)}
              className="w-full bg-[#0b0f13] border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs"
            >
              {presets.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Driver Preference</label>
            <select
              value={preference}
              onChange={(e) => setPreference(e.target.value as typeof preference)}
              className="w-full bg-[#0b0f13] border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs"
            >
              <option value="balanced">Balanced</option>
              <option value="fastest">Fastest</option>
              <option value="cheapest">Cheapest</option>
              <option value="shortest_distance">Shortest Distance</option>
            </select>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={offlineDemoMode}
              onChange={(e) => setOfflineDemoMode(e.target.checked)}
              className="accent-emerald-500"
            />
            Offline Demo Mode (No Gemini Call)
          </label>
          <button
            onClick={handleAnalyze}
            disabled={loading}
            className="w-full py-2.5 px-4 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold text-xs flex items-center justify-center gap-2 transition cursor-pointer disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            {loading ? 'Running Analysis...' : 'Run Multi-Agent Analysis'}
          </button>
        </div>

        {routeB && (
          <div className="p-4 rounded-xl bg-[#141a21] border border-slate-800 space-y-1.5">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-400">
              <Activity className="w-3.5 h-3.5" /> SmartEV Recommendation
            </div>
            <div className="text-sm font-bold text-white">{routeB.destination_name}</div>
            <div className="text-xs text-slate-400">
              {routeB.distance_km ?? 'N/A'} km • {routeB.total_service_time_min ?? 'N/A'} min •{' '}
              {routeB.estimated_cost_pkr ?? 'N/A'} PKR
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}

export default App;
