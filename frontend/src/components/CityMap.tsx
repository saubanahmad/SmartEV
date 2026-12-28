import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import { Maximize2, Minimize2, RotateCcw, Layers } from 'lucide-react';
import type { RouteMetrics, SnapshotData } from '../types';

interface CityMapProps {
  snapshot: SnapshotData | null;
  routeA: RouteMetrics | null;
  routeB: RouteMetrics | null;
  selectedStationId: string | null;
  onSelectStation: (stationId: string) => void;
}

export const CityMap: React.FC<CityMapProps> = ({
  snapshot,
  routeA,
  routeB,
  selectedStationId,
  onSelectStation,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const basemapGroupRef = useRef<L.LayerGroup | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const studyBoundsRef = useRef<L.LatLngBounds | null>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [showRouteA, setShowRouteA] = useState(true);
  const [showRouteB, setShowRouteB] = useState(true);
  const [showTraffic, setShowTraffic] = useState(true);
  const [showStations, setShowStations] = useState(true);
  const [showMobile, setShowMobile] = useState(true);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [31.500, 74.352],
      zoom: 12,
      minZoom: 10,
      maxZoom: 19,
      maxBoundsViscosity: 1.0,
      zoomControl: true,
      attributionControl: true,
    });
    map.attributionControl.addAttribution('&copy; OpenStreetMap contributors');

    const baseLg = L.layerGroup().addTo(map);
    const lg = L.layerGroup().addTo(map);
    mapRef.current = map;
    basemapGroupRef.current = baseLg;
    layerGroupRef.current = lg;

    const handleResize = () => {
      map.invalidateSize();
      if (studyBoundsRef.current) {
        map.fitBounds(studyBoundsRef.current, { padding: [20, 20] });
      }
    };
    window.addEventListener('resize', handleResize);

    // Load local QGIS-exported GeoJSON layers (zero external tile calls)
    Promise.all([
      fetch('/api/demo/gis/study_area').then((r) => (r.ok ? r.json() : null)),
      fetch('/api/demo/gis/landuse').then((r) => (r.ok ? r.json() : null)),
      fetch('/api/demo/gis/building1').then((r) => (r.ok ? r.json() : null)),
      fetch('/api/demo/gis/building2').then((r) => (r.ok ? r.json() : null)),
      fetch('/api/demo/gis/highway').then((r) => (r.ok ? r.json() : null)),
    ])
      .then(([studyArea, landuse, b1, b2, highway]) => {
        if (!mapRef.current || !basemapGroupRef.current) return;
        baseLg.clearLayers();

        if (studyArea) {
          const saLayer = L.geoJSON(studyArea, {
            style: {
              color: '#10b981',
              weight: 2,
              fillColor: '#232d38',
              fillOpacity: 1.0,
              opacity: 0.85,
            },
            interactive: false,
          }).addTo(baseLg);
          const bounds = saLayer.getBounds();
          if (bounds.isValid()) {
            studyBoundsRef.current = bounds;
            map.setMaxBounds(bounds.pad(0.15));
            map.fitBounds(bounds, { padding: [24, 24] });
          }
        }

        if (landuse) {
          L.geoJSON(landuse, {
            pointToLayer: (_feature, latlng) =>
              L.circleMarker(latlng, {
                radius: 2.5,
                color: '#1e3a2f',
                fillColor: '#1e3a2f',
                fillOpacity: 0.75,
                weight: 1,
                interactive: false,
              }),
            style: (feature) => {
              const lu = String(feature?.properties?.landuse ?? '').toLowerCase();
              const isGreen = ['park', 'grass', 'recreation_ground', 'forest', 'meadow'].includes(lu);
              return {
                stroke: false,
                fillColor: isGreen ? '#1e3a2f' : '#2a3642',
                fillOpacity: isGreen ? 0.85 : 0.65,
              };
            },
            interactive: false,
          }).addTo(baseLg);
        }

        [b1, b2].forEach((bLayer) => {
          if (!bLayer) return;
          L.geoJSON(bLayer, {
            pointToLayer: (_feature, latlng) =>
              L.circleMarker(latlng, {
                radius: 2,
                color: '#465563',
                fillColor: '#3b4b5b',
                fillOpacity: 0.7,
                weight: 0.8,
                interactive: false,
              }),
            style: {
              color: '#475569',
              weight: 0.6,
              fillColor: '#3b4b5b',
              fillOpacity: 0.85,
            },
            interactive: false,
          }).addTo(baseLg);
        });

        if (highway) {
          const hwLayer = L.geoJSON(highway, {
            style: (feature) => {
              const hw = String(feature?.properties?.highway ?? '').toLowerCase();
              const isMajor = ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'primary_link', 'secondary_link'].includes(hw);
              const z = map.getZoom();
              return {
                color: isMajor ? '#788797' : '#465563',
                weight: isMajor ? (z >= 15 ? 4 : z >= 13 ? 2.8 : 2.0) : (z >= 15 ? 2 : 1.1),
                opacity: isMajor ? 0.95 : 0.8,
              };
            },
            onEachFeature: (feature, layer) => {
              const name = feature?.properties?.name;
              if (name) {
                layer.bindTooltip(String(name), { sticky: true });
              }
            },
          }).addTo(baseLg);

          map.on('zoomend', () => {
            const z = map.getZoom();
            hwLayer.setStyle((feature) => {
              const hw = String(feature?.properties?.highway ?? '').toLowerCase();
              const isMajor = ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'primary_link', 'secondary_link'].includes(hw);
              return {
                color: isMajor ? '#788797' : '#465563',
                weight: isMajor ? (z >= 15 ? 4 : z >= 13 ? 2.8 : 2.0) : (z >= 15 ? 2 : 1.1),
                opacity: isMajor ? 0.95 : 0.8,
              };
            });
          });
        }
      })
      .catch(() => {});

    return () => {
      window.removeEventListener('resize', handleResize);
      map.remove();
      mapRef.current = null;
      basemapGroupRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const lg = layerGroupRef.current;
    if (!map || !lg || !snapshot) return;
    lg.clearLayers();

    const nodeMap = new Map(snapshot.nodes.map((n) => [n.node_id, n]));

    // Traffic overlay on key corridors when enabled
    if (showTraffic && snapshot.traffic_profile !== 'free_flow') {
      const trafficColor = snapshot.traffic_profile === 'heavy' ? '#ef4444' : '#f59e0b';
      snapshot.edges.forEach((e) => {
        L.polyline(
          [
            [e.from_lat, e.from_lng],
            [e.to_lat, e.to_lng],
          ],
          {
            color: trafficColor,
            weight: 4,
            opacity: 0.45,
          }
        ).addTo(lg);
      });
    }

    // Route A (Conventional Nearest Station)
    if (showRouteA && routeA && ((routeA.path_coords && routeA.path_coords.length >= 2) || routeA.path_nodes.length >= 2)) {
      const pts: [number, number][] =
        routeA.path_coords && routeA.path_coords.length >= 2
          ? routeA.path_coords
          : routeA.path_nodes
              .map((id) => nodeMap.get(id))
              .filter(Boolean)
              .map((n) => [n!.lat - 0.00015, n!.lng - 0.00015] as [number, number]);
      L.polyline(pts, {
        color: '#f59e0b',
        weight: 4,
        dashArray: '8, 8',
        opacity: 0.95,
      }).addTo(lg);
    }

    // Route B (SmartEV Multi-Agent)
    if (showRouteB && routeB && ((routeB.path_coords && routeB.path_coords.length >= 2) || routeB.path_nodes.length >= 2)) {
      const pts: [number, number][] =
        routeB.path_coords && routeB.path_coords.length >= 2
          ? routeB.path_coords
          : routeB.path_nodes
              .map((id) => nodeMap.get(id))
              .filter(Boolean)
              .map((n) => [n!.lat + 0.00015, n!.lng + 0.00015] as [number, number]);
      const color = routeB.is_feasible ? '#10b981' : '#ef4444';
      L.polyline(pts, {
        color,
        weight: 5,
        dashArray: routeB.is_feasible ? undefined : '6, 6',
        opacity: 0.95,
      }).addTo(lg);
    }

    // Charging station pins
    if (showStations) {
      snapshot.stations.forEach((st) => {
        const avail = st.chargers.filter((c) => c.status === 'available').length;
        const bg =
          avail === 0 ? '#ef4444' : st.wait_time_min >= 10 ? '#f59e0b' : '#10b981';
        const isSel = selectedStationId === st.station_id || routeB?.destination_id === st.station_id;
        const icon = L.divIcon({
          className: '',
          html: `<div style="width:28px;height:28px;border-radius:9999px;background:${bg};border:${
            isSel ? '3px solid #ffffff' : '2px solid #0b0f13'
          };display:flex;align-items:center;justify-content:center;box-shadow:0 0 12px ${bg}88;color:#0b0f13;font-weight:bold;font-size:14px;">⚡</div>`,
          iconSize: [28, 28],
          iconAnchor: [14, 14],
        });
        const marker = L.marker([st.lat, st.lng], { icon }).addTo(lg);
        marker.bindPopup(
          `<div style="font-size:12px;"><b>${st.name}</b><br/>Available: ${avail}/${st.chargers.length}<br/>Wait: ${st.wait_time_min} min | ${st.price_pkr_per_kwh} PKR/kWh</div>`
        );
        marker.on('click', () => onSelectStation(st.station_id));
      });
    }

    // Mobile charging units
    if (showMobile) {
      snapshot.mobile_units.forEach((mu) => {
        const icon = L.divIcon({
          className: '',
          html: `<div style="width:22px;height:22px;border-radius:6px;background:#a855f7;border:2px solid #ffffff;display:flex;align-items:center;justify-content:center;color:#fff;font-size:11px;font-weight:bold;">M</div>`,
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        });
        L.marker([mu.lat, mu.lng], { icon })
          .bindPopup(
            `<div style="font-size:12px;"><b>Mobile ${mu.unit_id}</b><br/>Status: ${mu.status}<br/>Energy: ${mu.remaining_energy_kwh} kWh | Slots: ${mu.remaining_service_slots}</div>`
          )
          .addTo(lg);
      });
    }

    // EV markers
    snapshot.all_evs.forEach((ev) => {
      const isSel = ev.ev_id === snapshot.selected_ev.ev_id;
      const icon = L.divIcon({
        className: '',
        html: `<div style="width:${isSel ? 22 : 14}px;height:${
          isSel ? 22 : 14
        }px;border-radius:9999px;background:#3b82f6;border:${
          isSel ? '3px solid #fde047' : '2px solid #fff'
        };box-shadow:0 0 10px #3b82f688;"></div>`,
        iconSize: [isSel ? 22 : 14, isSel ? 22 : 14],
        iconAnchor: [isSel ? 11 : 7, isSel ? 11 : 7],
      });
      L.marker([ev.lat, ev.lng], { icon })
        .bindPopup(
          `<div style="font-size:12px;"><b>${ev.label}</b><br/>SoC: ${ev.current_soc_pct}% → ${ev.target_soc_pct}%<br/>Connector: ${ev.connector_type}</div>`
        )
        .addTo(lg);
    });
  }, [
    snapshot,
    routeA,
    routeB,
    selectedStationId,
    showRouteA,
    showRouteB,
    showTraffic,
    showStations,
    showMobile,
    onSelectStation,
  ]);

  const handleReset = () => {
    if (mapRef.current && studyBoundsRef.current) {
      mapRef.current.fitBounds(studyBoundsRef.current, { padding: [24, 24] });
    }
  };

  useEffect(() => {
    setTimeout(() => {
      mapRef.current?.invalidateSize();
      if (studyBoundsRef.current) {
        mapRef.current?.fitBounds(studyBoundsRef.current, { padding: [24, 24] });
      }
    }, 100);
  }, [isFullscreen]);

  return (
    <div
      className={`relative rounded-xl border border-slate-800 bg-[#0d1217] overflow-hidden ${
        isFullscreen ? 'fixed inset-4 z-50' : 'h-[430px]'
      }`}
    >
      <div className="absolute top-3 left-3 z-[400] flex items-center gap-2 bg-[#141a21]/90 backdrop-blur px-3 py-1.5 rounded-lg border border-slate-800 text-xs">
        <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
        <span className="font-medium text-slate-200">
          SmartEV Study Area — Gulberg, Lahore
        </span>
        <span className="text-emerald-400/90 font-semibold">(Simulated)</span>
      </div>

      <div className="absolute top-3 right-3 z-[400] flex items-center gap-1.5">
        <button
          onClick={handleReset}
          title="Reset View"
          className="p-1.5 rounded-lg bg-[#141a21]/90 border border-slate-800 text-slate-300 hover:text-emerald-400 hover:border-emerald-500/40 transition"
        >
          <RotateCcw className="w-4 h-4" />
        </button>
        <button
          onClick={() => setIsFullscreen((f) => !f)}
          title="Toggle Fullscreen"
          className="p-1.5 rounded-lg bg-[#141a21]/90 border border-slate-800 text-slate-300 hover:text-emerald-400 hover:border-emerald-500/40 transition"
        >
          {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
        </button>
      </div>

      <div ref={containerRef} className="w-full h-full" />

      {/* Layer toggles + legend */}
      <div className="absolute bottom-3 left-3 right-3 z-[400] flex flex-wrap items-center justify-between gap-2 bg-[#141a21]/90 backdrop-blur px-3 py-2 rounded-lg border border-slate-800 text-[11px]">
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex items-center gap-1 text-slate-400 font-medium">
            <Layers className="w-3.5 h-3.5 text-emerald-400" /> Layers:
          </span>
          <label className="flex items-center gap-1 cursor-pointer text-amber-300">
            <input type="checkbox" checked={showRouteA} onChange={(e) => setShowRouteA(e.target.checked)} className="accent-amber-400" />
            Route A (Nearest)
          </label>
          <label className="flex items-center gap-1 cursor-pointer text-emerald-400">
            <input type="checkbox" checked={showRouteB} onChange={(e) => setShowRouteB(e.target.checked)} className="accent-emerald-400" />
            Route B (SmartEV)
          </label>
          <label className="flex items-center gap-1 cursor-pointer text-slate-300">
            <input type="checkbox" checked={showTraffic} onChange={(e) => setShowTraffic(e.target.checked)} className="accent-emerald-400" />
            Traffic
          </label>
          <label className="flex items-center gap-1 cursor-pointer text-slate-300">
            <input type="checkbox" checked={showStations} onChange={(e) => setShowStations(e.target.checked)} className="accent-emerald-400" />
            Stations
          </label>
          <label className="flex items-center gap-1 cursor-pointer text-purple-300">
            <input type="checkbox" checked={showMobile} onChange={(e) => setShowMobile(e.target.checked)} className="accent-purple-400" />
            Mobile
          </label>
        </div>
        <div className="flex items-center gap-3 text-slate-400">
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />Available</span>
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-amber-500" />Congested</span>
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500" />Full/Offline</span>
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-blue-500" />EV</span>
        </div>
      </div>
    </div>
  );
};
