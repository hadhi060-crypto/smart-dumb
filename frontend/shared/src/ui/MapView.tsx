import { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

export interface MapMarker {
  id: string; lat: number; lon: number; label?: string; color?: string; radius?: number; onClick?: () => void;
}
interface Props {
  markers?: MapMarker[];
  /** A single draggable-by-click pin (report form). */
  picked?: { lat: number; lon: number } | null;
  onPick?: (p: { lat: number; lon: number }) => void;
  height?: number;
  ariaLabel: string;
}

// Generic default centre: set VITE_MAP_LAT / VITE_MAP_LON / VITE_MAP_ZOOM in the app's .env (no real address hard-coded).
const env = import.meta.env as Record<string, string | undefined>;
const DEFAULT: [number, number] = [Number(env.VITE_MAP_LAT ?? 20.5937), Number(env.VITE_MAP_LON ?? 78.9629)];
const DEFAULT_ZOOM = Number(env.VITE_MAP_ZOOM ?? 5);

/** Leaflet map. Tiles come from OpenStreetMap (needs internet); markers are drawn as plain circles. */
export function MapView({ markers = [], picked, onPick, height = 320, ariaLabel }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const layer = useRef<L.LayerGroup | null>(null);
  const pin = useRef<L.CircleMarker | null>(null);
  const pickCb = useRef(onPick);
  pickCb.current = onPick;

  useEffect(() => {
    if (!box.current || map.current) return;
    const m = L.map(box.current, { center: DEFAULT, zoom: DEFAULT_ZOOM });
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap contributors' }).addTo(m);
    layer.current = L.layerGroup().addTo(m);
    m.on('click', (ev: L.LeafletMouseEvent) => pickCb.current?.({ lat: ev.latlng.lat, lon: ev.latlng.lng }));
    map.current = m;
    return () => { m.remove(); map.current = null; layer.current = null; pin.current = null; };
  }, []);

  useEffect(() => {
    const m = map.current, g = layer.current;
    if (!m || !g) return;
    g.clearLayers();
    for (const k of markers) {
      const c = L.circleMarker([k.lat, k.lon], { radius: k.radius ?? 9, color: k.color ?? '#1d4ed8', fillColor: k.color ?? '#3b82f6', fillOpacity: 0.6, weight: 2 }).addTo(g);
      if (k.label) c.bindTooltip(k.label);
      if (k.onClick) c.on('click', k.onClick);
    }
    if (markers.length > 0) m.fitBounds(L.latLngBounds(markers.map((k) => [k.lat, k.lon] as [number, number])).pad(0.3), { maxZoom: 16 });
  }, [markers]);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    pin.current?.remove(); pin.current = null;
    if (picked) {
      pin.current = L.circleMarker([picked.lat, picked.lon], { radius: 10, color: '#b91c1c', fillColor: '#ef4444', fillOpacity: 0.8 }).addTo(m);
      m.setView([picked.lat, picked.lon], Math.max(m.getZoom(), 16));
    }
  }, [picked]);

  return <div ref={box} role="application" aria-label={ariaLabel} style={{ height }} className="w-full rounded-md border border-slate-300" />;
}
