import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import {
  APIProvider,
  APILoadingStatus,
  AdvancedMarker,
  Map as GoogleMap,
  Pin,
  useApiLoadingStatus,
  useMap,
  useMapsLibrary,
} from '@vis.gl/react-google-maps';

// Tier 1 Quota Defense (Demo Key Case A): catch auth failure and OverQuotaMapError
if (typeof window !== 'undefined') {
  const win = window as unknown as Record<string, unknown> & {
    gm_authFailure?: () => void;
  };
  if (!win.__gmpQuotaTapInstalled) {
    win.__gmpQuotaTapInstalled = true;
    const prevAuthFailure = win.gm_authFailure;
    win.gm_authFailure = () => {
      if (typeof prevAuthFailure === 'function') prevAuthFailure();
      window.dispatchEvent(new CustomEvent('gmp-quota-exceeded'));
    };
    const origError = console.error;
    console.error = (...args: unknown[]) => {
      origError.apply(console, args);
      const msg = args.map((a) => String(a)).join(' ');
      if (msg.includes('OverQuotaMapError') || msg.includes('QuotaExceededError')) {
        window.dispatchEvent(new CustomEvent('gmp-quota-exceeded'));
      }
    };
  }
}

export interface LatLngPoint {
  lat: number;
  lng: number;
}

export interface FarmMapPickerProps {
  coordinates?: string;
  boundaryCoords?: LatLngPoint[] | string | null;
  mapUrl?: string;
  onCoordinatesChange?: (coords: string, center: LatLngPoint) => void;
  onBoundaryChange?: (
    points: LatLngPoint[],
    center: LatLngPoint | null,
    areaHa: number | null,
  ) => void;
  onApplyArea?: (areaHa: number) => void;
}

type PickerMode = 'point' | 'polygon';
type MapLayerMode = 'hybrid' | 'roadmap';

interface LocatedStatus {
  source: 'gps' | 'internet';
  accuracy: number | null;
  point: LatLngPoint;
}

declare global {
  interface Window {
    I18N?: {
      lang: string;
      t: (key: string, vars?: Record<string, string | number>) => string;
    };
    FarmMapPicker?: {
      mount: (container: HTMLElement | null, props: FarmMapPickerProps) => void;
      unmount: (container: HTMLElement | null) => void;
    };
  }
}

const DEFAULT_CENTER: LatLngPoint = { lat: 36.7538, lng: 3.0588 };
const MIN_BORDER_POINTS = 3;
const MAX_BORDER_POINTS = 24;
const DEFAULT_BORDER_POINTS = 4;

function getLang(): 'fr' | 'ar' {
  if (typeof window !== 'undefined' && window.I18N?.lang === 'ar') return 'ar';
  if (typeof document !== 'undefined' && document.documentElement.lang === 'ar') return 'ar';
  return 'fr';
}

function tr(key: string, vars?: Record<string, string | number>): string {
  if (typeof window !== 'undefined' && window.I18N?.t) {
    return window.I18N.t(key, vars);
  }
  if (!vars) return key;
  return key.replace(/\{(\w+)\}/g, (_, name) => (vars[name] != null ? String(vars[name]) : ''));
}

function parseCoordinates(raw: string | undefined | null): LatLngPoint | null {
  if (!raw) return null;
  const cleaned = String(raw).replace(/;/g, ',');
  const parts = cleaned.split(',').map((v) => v.trim());
  if (parts.length !== 2) return null;
  const lat = Number(parts[0]);
  const lng = Number(parts[1]);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return null;
  return { lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)) };
}

function parseBoundary(raw: LatLngPoint[] | string | null | undefined): LatLngPoint[] {
  if (!raw) return [];
  let arr: unknown = raw;
  if (typeof raw === 'string') {
    const trimmed = raw.trim();
    if (!trimmed) return [];
    try {
      arr = JSON.parse(trimmed);
    } catch {
      return [];
    }
  }
  if (!Array.isArray(arr)) return [];
  const out: LatLngPoint[] = [];
  for (const item of arr) {
    if (item && typeof item === 'object' && 'lat' in item && 'lng' in item) {
      const lat = Number((item as { lat: unknown }).lat);
      const lng = Number((item as { lng: unknown }).lng);
      if (Number.isFinite(lat) && Number.isFinite(lng) && lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180) {
        out.push({ lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)) });
      }
    }
  }
  return out;
}

function formatCoords(pt: LatLngPoint): string {
  return `${pt.lat.toFixed(6)}, ${pt.lng.toFixed(6)}`;
}

function computeCentroid(points: LatLngPoint[]): LatLngPoint | null {
  if (!points.length) return null;
  let latSum = 0;
  let lngSum = 0;
  for (const pt of points) {
    latSum += pt.lat;
    lngSum += pt.lng;
  }
  return {
    lat: Number((latSum / points.length).toFixed(6)),
    lng: Number((lngSum / points.length).toFixed(6)),
  };
}

function computeSphericalAreaSqM(points: LatLngPoint[]): number {
  if (points.length < 3) return 0;
  const R = 6378137;
  const rad = Math.PI / 180;
  let total = 0;
  for (let i = 0; i < points.length; i++) {
    const p1 = points[i];
    const p2 = points[(i + 1) % points.length];
    total += (p2.lng - p1.lng) * rad * (2 + Math.sin(p1.lat * rad) + Math.sin(p2.lat * rad));
  }
  return Math.abs((total * R * R) / 2);
}

function buildInitialPolygon(
  center: LatLngPoint,
  count: number,
  latSpan: number,
  lngSpan: number,
): LatLngPoint[] {
  const safeCount = Math.max(MIN_BORDER_POINTS, Math.min(MAX_BORDER_POINTS, Math.round(count)));
  const halfLat = Math.max(0.00025, Math.min(0.25, latSpan * 0.24));
  const halfLng = Math.max(0.00025, Math.min(0.25, lngSpan * 0.24));

  if (safeCount === 4) {
    return [
      { lat: Number((center.lat + halfLat).toFixed(6)), lng: Number((center.lng - halfLng).toFixed(6)) },
      { lat: Number((center.lat + halfLat).toFixed(6)), lng: Number((center.lng + halfLng).toFixed(6)) },
      { lat: Number((center.lat - halfLat).toFixed(6)), lng: Number((center.lng + halfLng).toFixed(6)) },
      { lat: Number((center.lat - halfLat).toFixed(6)), lng: Number((center.lng - halfLng).toFixed(6)) },
    ];
  }

  const pts: LatLngPoint[] = [];
  for (let i = 0; i < safeCount; i++) {
    const angle = (-Math.PI / 2) + (2 * Math.PI * i) / safeCount;
    pts.push({
      lat: Number((center.lat + Math.sin(angle) * halfLat).toFixed(6)),
      lng: Number((center.lng + Math.cos(angle) * halfLng).toFixed(6)),
    });
  }
  return pts;
}

function adjustPolygonCount(points: LatLngPoint[], targetCount: number): LatLngPoint[] {
  const safeTarget = Math.max(MIN_BORDER_POINTS, Math.min(MAX_BORDER_POINTS, Math.round(targetCount)));
  const next = points.map((p) => ({ ...p }));
  while (next.length < safeTarget) {
    // Split the longest edge at its midpoint so existing corners stay undisturbed
    let bestIdx = 0;
    let bestDist = -1;
    for (let i = 0; i < next.length; i++) {
      const a = next[i];
      const b = next[(i + 1) % next.length];
      const d = (a.lat - b.lat) ** 2 + (a.lng - b.lng) ** 2;
      if (d > bestDist) {
        bestDist = d;
        bestIdx = i;
      }
    }
    const a = next[bestIdx];
    const b = next[(bestIdx + 1) % next.length];
    const mid: LatLngPoint = {
      lat: Number(((a.lat + b.lat) / 2).toFixed(6)),
      lng: Number(((a.lng + b.lng) / 2).toFixed(6)),
    };
    next.splice(bestIdx + 1, 0, mid);
  }
  while (next.length > safeTarget && next.length > MIN_BORDER_POINTS) {
    next.pop();
  }
  return next;
}

let cachedKeyPromise: Promise<string> | null = null;
function loadMapsApiKey(): Promise<string> {
  if (!cachedKeyPromise) {
    cachedKeyPromise = fetch('/api/maps-config', { cache: 'no-store' })
      .then((res) => (res.ok ? res.json() : { apiKey: '' }))
      .then((data: { apiKey?: string }) => String(data.apiKey || '').trim())
      .catch(() => '');
  }
  return cachedKeyPromise;
}

interface InnerMapProps {
  mode: PickerMode;
  mapType: MapLayerMode;
  slowEditPan: boolean;
  selectedPoint: LatLngPoint | null;
  boundary: LatLngPoint[];
  accuracyHighlight: LocatedStatus | null;
  focusTarget: { center: LatLngPoint; zoom: number; seq: number } | null;
  onSelectPoint: (pt: LatLngPoint) => void;
  onMoveVertex: (idx: number, pt: LatLngPoint, commit: boolean) => void;
  onAreaMeasured: (areaHa: number | null) => void;
  onMapReady: (map: google.maps.Map | null) => void;
}

const ParcelMapCanvas: React.FC<InnerMapProps> = ({
  mode,
  mapType,
  slowEditPan,
  selectedPoint,
  boundary,
  accuracyHighlight,
  focusTarget,
  onSelectPoint,
  onMoveVertex,
  onAreaMeasured,
  onMapReady,
}) => {
  const map = useMap();
  const geometryLib = useMapsLibrary('geometry');
  const loadingStatus = useApiLoadingStatus();

  const polygonRef = useRef<google.maps.Polygon | null>(null);
  const accuracyCircleRef = useRef<google.maps.Circle | null>(null);
  const lastFocusSeqRef = useRef<number>(0);

  const callbacksRef = useRef({
    onSelectPoint,
    onMoveVertex,
    onAreaMeasured,
    onMapReady,
  });
  callbacksRef.current = {
    onSelectPoint,
    onMoveVertex,
    onAreaMeasured,
    onMapReady,
  };

  useEffect(() => {
    callbacksRef.current.onMapReady(map || null);
    return () => {
      callbacksRef.current.onMapReady(null);
    };
  }, [map]);

  useEffect(() => {
    if (
      loadingStatus === APILoadingStatus.AUTH_FAILURE ||
      loadingStatus === APILoadingStatus.FAILED
    ) {
      window.dispatchEvent(new CustomEvent('gmp-quota-exceeded'));
    }
  }, [loadingStatus]);

  useEffect(() => {
    if (!map) return;
    map.setMapTypeId(mapType);
  }, [map, mapType]);

  // Configure slow / steady map behavior in border edit mode
  useEffect(() => {
    if (!map) return;
    const isSlow = mode === 'polygon' && slowEditPan;
    map.setOptions({
      draggable: !isSlow,
      disableDoubleClickZoom: mode === 'polygon',
      scrollwheel: !isSlow,
      draggableCursor: mode === 'point' ? 'pointer' : isSlow ? 'grab' : 'grab',
    });
  }, [map, mode, slowEditPan]);

  // Gentle damped panning when slowEditPan is active in polygon mode
  useEffect(() => {
    if (!map || mode !== 'polygon' || !slowEditPan) return;
    const mapDiv = map.getDiv();
    if (!mapDiv) return;

    let panning = false;
    let lastX = 0;
    let lastY = 0;

    const isMarkerTarget = (target: EventTarget | null) => {
      if (!(target instanceof Element)) return false;
      return Boolean(
        target.closest('.ag-map-corner-pin, .ag-map-center-pin, gmp-advanced-marker, button, a'),
      );
    };

    const onPointerDown = (ev: PointerEvent) => {
      if (ev.button !== 0 || isMarkerTarget(ev.target)) return;
      panning = true;
      lastX = ev.clientX;
      lastY = ev.clientY;
    };

    const onPointerMove = (ev: PointerEvent) => {
      if (!panning) return;
      const dx = ev.clientX - lastX;
      const dy = ev.clientY - lastY;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
      lastX = ev.clientX;
      lastY = ev.clientY;
      // 0.30x damped pan speed so farmer can position vertices precisely
      map.panBy(-dx * 0.3, -dy * 0.3);
    };

    const stopPan = () => {
      panning = false;
    };

    mapDiv.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', stopPan);
    window.addEventListener('pointercancel', stopPan);

    return () => {
      mapDiv.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', stopPan);
      window.removeEventListener('pointercancel', stopPan);
    };
  }, [map, mode, slowEditPan]);

  // Pan / zoom when focusTarget changes
  useEffect(() => {
    if (!map || !focusTarget) return;
    if (focusTarget.seq === lastFocusSeqRef.current) return;
    lastFocusSeqRef.current = focusTarget.seq;
    map.panTo(focusTarget.center);
    map.setZoom(focusTarget.zoom);
  }, [map, focusTarget]);

  // Fit bounds when opening a saved polygon
  const fitKeyRef = useRef<string>('');
  useEffect(() => {
    if (!map || boundary.length < 3) return;
    const key = boundary.map((p) => `${p.lat},${p.lng}`).join('|');
    if (fitKeyRef.current === key) return;
    fitKeyRef.current = key;
    const bounds = new google.maps.LatLngBounds();
    boundary.forEach((pt) => bounds.extend(pt));
    map.fitBounds(bounds, 56);
  }, [map, boundary]);

  // Measure area whenever boundary changes
  useEffect(() => {
    if (boundary.length < 3) {
      callbacksRef.current.onAreaMeasured(null);
      return;
    }
    let sqMeters = 0;
    if (geometryLib?.spherical?.computeArea) {
      const path = boundary.map((pt) => new google.maps.LatLng(pt.lat, pt.lng));
      sqMeters = geometryLib.spherical.computeArea(path);
    } else {
      sqMeters = computeSphericalAreaSqM(boundary);
    }
    const ha = Number((sqMeters / 10000).toFixed(3));
    callbacksRef.current.onAreaMeasured(ha > 0 ? ha : null);
  }, [boundary, geometryLib]);

  // Accuracy circle for auto-detected location
  useEffect(() => {
    if (!map) return;
    if (accuracyCircleRef.current) {
      accuracyCircleRef.current.setMap(null);
      accuracyCircleRef.current = null;
    }
    if (!accuracyHighlight || !accuracyHighlight.accuracy) return;
    const circle = new google.maps.Circle({
      map,
      center: accuracyHighlight.point,
      radius: Math.min(accuracyHighlight.accuracy, 50000),
      strokeColor: '#2c74a7',
      strokeOpacity: 0.7,
      strokeWeight: 1.5,
      fillColor: '#2c74a7',
      fillOpacity: 0.12,
      clickable: false,
    });
    accuracyCircleRef.current = circle;
    return () => {
      circle.setMap(null);
    };
  }, [map, accuracyHighlight]);

  // Option 1: click map to select point coordinates (Option 2 does NOT add random points on click)
  useEffect(() => {
    if (!map || mode !== 'point') return;
    const clickListener = map.addListener('click', (event: google.maps.MapMouseEvent) => {
      if (!event.latLng) return;
      callbacksRef.current.onSelectPoint({
        lat: Number(event.latLng.lat().toFixed(6)),
        lng: Number(event.latLng.lng().toFixed(6)),
      });
    });
    return () => {
      google.maps.event.removeListener(clickListener);
    };
  }, [map, mode]);

  // Render polygon overlay (non-editable native handles; farmer drags numbered corner pins instead)
  useEffect(() => {
    if (!map) return;

    if (boundary.length < 3) {
      if (polygonRef.current) {
        polygonRef.current.setMap(null);
        polygonRef.current = null;
      }
      return;
    }

    if (!polygonRef.current) {
      polygonRef.current = new google.maps.Polygon({
        map,
        paths: boundary,
        strokeColor: '#1f7a4c',
        strokeOpacity: 0.95,
        strokeWeight: 2.5,
        fillColor: '#4c9a3a',
        fillOpacity: 0.26,
        editable: false,
        draggable: false,
        clickable: false,
      });
    } else {
      polygonRef.current.setPath(boundary);
      polygonRef.current.setMap(map);
    }
  }, [map, boundary]);

  useEffect(() => {
    return () => {
      if (polygonRef.current) {
        polygonRef.current.setMap(null);
        polygonRef.current = null;
      }
    };
  }, []);

  const polygonCenter = useMemo(() => computeCentroid(boundary), [boundary]);

  return (
    <>
      {mode === 'point' && (selectedPoint || polygonCenter) && (
        <AdvancedMarker
          position={(selectedPoint || polygonCenter)!}
          draggable={true}
          onDragEnd={(ev) => {
            if (!ev.latLng) return;
            callbacksRef.current.onSelectPoint({
              lat: Number(ev.latLng.lat().toFixed(6)),
              lng: Number(ev.latLng.lng().toFixed(6)),
            });
          }}
        >
          <Pin background="#1c4435" borderColor="#ffffff" glyphColor="#e7f3eb" />
        </AdvancedMarker>
      )}

      {mode === 'polygon' && polygonCenter && (
        <AdvancedMarker position={polygonCenter} zIndex={500}>
          <div className="ag-map-center-pin" title={tr('Coordonnées du centre')} />
        </AdvancedMarker>
      )}

      {mode === 'polygon' &&
        boundary.map((pt, idx) => (
          <AdvancedMarker
            key={`vertex-${idx}`}
            position={pt}
            draggable={true}
            zIndex={1100 + idx}
            onDrag={(ev) => {
              if (!ev.latLng) return;
              fitKeyRef.current = 'manual-drag';
              callbacksRef.current.onMoveVertex(
                idx,
                {
                  lat: Number(ev.latLng.lat().toFixed(6)),
                  lng: Number(ev.latLng.lng().toFixed(6)),
                },
                false,
              );
            }}
            onDragEnd={(ev) => {
              if (!ev.latLng) return;
              fitKeyRef.current = 'manual-drag';
              callbacksRef.current.onMoveVertex(
                idx,
                {
                  lat: Number(ev.latLng.lat().toFixed(6)),
                  lng: Number(ev.latLng.lng().toFixed(6)),
                },
                true,
              );
            }}
          >
            <div className="ag-map-corner-pin" title={`${tr('Sommet')} ${idx + 1}`}>
              {idx + 1}
            </div>
          </AdvancedMarker>
        ))}
    </>
  );
};

export const FarmMapPicker: React.FC<FarmMapPickerProps> = ({
  coordinates,
  boundaryCoords,
  mapUrl,
  onCoordinatesChange,
  onBoundaryChange,
  onApplyArea,
}) => {
  const [lang, setLang] = useState<'fr' | 'ar'>(getLang);
  const [apiKey, setApiKey] = useState<string | null>(null);
  const [quotaExceeded, setQuotaExceeded] = useState(false);

  const initialPoint = useMemo(() => parseCoordinates(coordinates), [coordinates]);
  const initialBoundary = useMemo(() => parseBoundary(boundaryCoords), [boundaryCoords]);

  const [mode, setMode] = useState<PickerMode>(
    initialBoundary.length >= 3 ? 'polygon' : 'point',
  );
  const [mapType, setMapType] = useState<MapLayerMode>('hybrid');
  const [slowEditPan, setSlowEditPan] = useState<boolean>(true);
  const [pointCount, setPointCount] = useState<number>(
    initialBoundary.length >= 3 ? initialBoundary.length : DEFAULT_BORDER_POINTS,
  );
  const [selectedPoint, setSelectedPoint] = useState<LatLngPoint | null>(initialPoint);
  const [boundary, setBoundary] = useState<LatLngPoint[]>(initialBoundary);
  const [measuredAreaHa, setMeasuredAreaHa] = useState<number | null>(null);
  const [locating, setLocating] = useState<'gps' | 'internet' | null>(null);
  const [locationInfo, setLocationInfo] = useState<LocatedStatus | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [centerApplied, setCenterApplied] = useState(false);
  const [focusTarget, setFocusTarget] = useState<{
    center: LatLngPoint;
    zoom: number;
    seq: number;
  } | null>(null);
  const focusSeqRef = useRef(0);
  const mapInstanceRef = useRef<google.maps.Map | null>(null);

  const onCoordsRef = useRef(onCoordinatesChange);
  const onBoundaryRef = useRef(onBoundaryChange);
  const onApplyAreaRef = useRef(onApplyArea);
  onCoordsRef.current = onCoordinatesChange;
  onBoundaryRef.current = onBoundaryChange;
  onApplyAreaRef.current = onApplyArea;

  useEffect(() => {
    void loadMapsApiKey().then((key) => setApiKey(key));
  }, []);

  useEffect(() => {
    const syncLang = () => setLang(getLang());
    const obs = new MutationObserver(syncLang);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['lang', 'dir'] });
    const onQuota = () => setQuotaExceeded(true);
    window.addEventListener('gmp-quota-exceeded', onQuota);
    return () => {
      obs.disconnect();
      window.removeEventListener('gmp-quota-exceeded', onQuota);
    };
  }, []);

  const propCoordsKey = coordinates || '';
  const propBoundaryKey = useMemo(() => JSON.stringify(initialBoundary), [initialBoundary]);
  useEffect(() => {
    const parsed = parseCoordinates(propCoordsKey);
    setSelectedPoint(parsed);
    if (parsed) {
      focusSeqRef.current += 1;
      setFocusTarget({ center: parsed, zoom: 16, seq: focusSeqRef.current });
    }
  }, [propCoordsKey]);

  useEffect(() => {
    const parsedB = parseBoundary(propBoundaryKey);
    setBoundary(parsedB);
    if (parsedB.length >= 3) {
      setPointCount(parsedB.length);
      setMode('polygon');
    }
  }, [propBoundaryKey]);

  const panToPoint = useCallback((pt: LatLngPoint, zoom: number) => {
    focusSeqRef.current += 1;
    setFocusTarget({ center: pt, zoom, seq: focusSeqRef.current });
  }, []);

  const handleSelectPoint = useCallback((pt: LatLngPoint) => {
    setSelectedPoint(pt);
    setStatusError(null);
    onCoordsRef.current?.(formatCoords(pt), pt);
  }, []);

  const emitBoundary = useCallback((pts: LatLngPoint[]) => {
    const center = computeCentroid(pts);
    const ha = pts.length >= 3 ? Number((computeSphericalAreaSqM(pts) / 10000).toFixed(3)) : null;
    onBoundaryRef.current?.(pts, center, ha && ha > 0 ? ha : null);
  }, []);

  const placePolygonPoints = useCallback(
    (count: number, forceReset = false) => {
      const safeCount = Math.max(MIN_BORDER_POINTS, Math.min(MAX_BORDER_POINTS, Math.round(count)));
      setPointCount(safeCount);
      setStatusError(null);

      if (!forceReset && boundary.length >= 3) {
        const adjusted = adjustPolygonCount(boundary, safeCount);
        setBoundary(adjusted);
        emitBoundary(adjusted);
        return;
      }

      const map = mapInstanceRef.current;
      let center = selectedPoint || DEFAULT_CENTER;
      let latSpan = 0.004;
      let lngSpan = 0.005;
      if (map) {
        const mapCenter = map.getCenter();
        if (mapCenter) {
          center = {
            lat: Number(mapCenter.lat().toFixed(6)),
            lng: Number(mapCenter.lng().toFixed(6)),
          };
        }
        const bounds = map.getBounds();
        if (bounds) {
          const ne = bounds.getNorthEast();
          const sw = bounds.getSouthWest();
          latSpan = Math.abs(ne.lat() - sw.lat());
          lngSpan = Math.abs(ne.lng() - sw.lng());
        }
      }
      const created = buildInitialPolygon(center, safeCount, latSpan, lngSpan);
      setBoundary(created);
      emitBoundary(created);
    },
    [boundary, emitBoundary, selectedPoint],
  );

  const handlePointCountChange = useCallback(
    (nextCount: number) => {
      const clamped = Math.max(MIN_BORDER_POINTS, Math.min(MAX_BORDER_POINTS, Math.round(nextCount)));
      setPointCount(clamped);
      if (mode === 'polygon' && boundary.length >= 3) {
        const adjusted = adjustPolygonCount(boundary, clamped);
        setBoundary(adjusted);
        emitBoundary(adjusted);
      }
    },
    [boundary, emitBoundary, mode],
  );

  const handleMoveVertex = useCallback(
    (idx: number, pt: LatLngPoint, commit: boolean) => {
      setBoundary((prev) => {
        if (idx < 0 || idx >= prev.length) return prev;
        const next = prev.slice();
        next[idx] = pt;
        if (commit) {
          emitBoundary(next);
        }
        return next;
      });
    },
    [emitBoundary],
  );

  const handleClearBoundary = useCallback(() => {
    setBoundary([]);
    setMeasuredAreaHa(null);
    setStatusError(null);
    onBoundaryRef.current?.([], null, null);
  }, []);

  const handleApplyCenterCoords = useCallback(() => {
    const center = computeCentroid(boundary) || selectedPoint;
    if (!center) return;
    setSelectedPoint(center);
    onCoordsRef.current?.(formatCoords(center), center);
    setCenterApplied(true);
    setTimeout(() => setCenterApplied(false), 1800);
  }, [boundary, selectedPoint]);

  const locateViaInternet = useCallback(
    async (isFallback = false) => {
      setLocating('internet');
      if (!isFallback) setStatusError(null);
      try {
        const res = await fetch('/api/geolocate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: '{}',
        });
        const data = (await res.json()) as {
          ok?: boolean;
          location?: { lat: number; lng: number };
          accuracy?: number | null;
          status?: string;
          error?: string;
        };
        if (res.status === 429 || data.status === 'RESOURCE_EXHAUSTED') {
          window.dispatchEvent(new CustomEvent('gmp-quota-exceeded'));
        }
        if (!res.ok || !data.ok || !data.location) {
          throw new Error(data.error || tr('Localisation Internet indisponible.'));
        }
        const pt: LatLngPoint = {
          lat: Number(data.location.lat.toFixed(6)),
          lng: Number(data.location.lng.toFixed(6)),
        };
        const accuracy = typeof data.accuracy === 'number' ? Math.round(data.accuracy) : null;
        setLocationInfo({ source: 'internet', accuracy, point: pt });
        setStatusError(null);
        panToPoint(pt, accuracy && accuracy < 1000 ? 16 : 14);
        if (mode === 'point') {
          handleSelectPoint(pt);
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : tr('Localisation Internet indisponible.');
        setStatusError(message);
      } finally {
        setLocating(null);
      }
    },
    [handleSelectPoint, mode, panToPoint],
  );

  const locateAutoGpsOrInternet = useCallback(() => {
    setStatusError(null);
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      void locateViaInternet(true);
      return;
    }
    setLocating('gps');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const pt: LatLngPoint = {
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
        };
        const accuracy = Number.isFinite(pos.coords.accuracy)
          ? Math.round(pos.coords.accuracy)
          : null;
        setLocationInfo({ source: 'gps', accuracy, point: pt });
        setLocating(null);
        panToPoint(pt, 17);
        if (mode === 'point') {
          handleSelectPoint(pt);
        }
      },
      () => {
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            const pt: LatLngPoint = {
              lat: Number(pos.coords.latitude.toFixed(6)),
              lng: Number(pos.coords.longitude.toFixed(6)),
            };
            const accuracy = Number.isFinite(pos.coords.accuracy)
              ? Math.round(pos.coords.accuracy)
              : null;
            setLocationInfo({ source: 'internet', accuracy, point: pt });
            setLocating(null);
            panToPoint(pt, accuracy && accuracy < 1000 ? 16 : 14);
            if (mode === 'point') {
              handleSelectPoint(pt);
            }
          },
          () => {
            void locateViaInternet(true);
          },
          { enableHighAccuracy: false, timeout: 5000, maximumAge: 60000 },
        );
      },
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 0 },
    );
  }, [handleSelectPoint, locateViaInternet, mode, panToPoint]);

  const handleModeSwitch = useCallback(
    (nextMode: PickerMode) => {
      setMode(nextMode);
      setStatusError(null);
      if (nextMode === 'polygon' && boundary.length < 3) {
        placePolygonPoints(pointCount, true);
      }
    },
    [boundary.length, placePolygonPoints, pointCount],
  );

  const handleCopyCoordinates = useCallback(() => {
    const text =
      boundary.length >= 3
        ? boundary.map((pt, idx) => `${idx + 1}: ${formatCoords(pt)}`).join('\n')
        : selectedPoint
          ? formatCoords(selectedPoint)
          : '';
    if (!text || !navigator.clipboard?.writeText) return;
    void navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    });
  }, [boundary, selectedPoint]);

  const polygonCenter = useMemo(() => computeCentroid(boundary), [boundary]);
  const activePoint = mode === 'polygon' ? (polygonCenter || selectedPoint) : (selectedPoint || polygonCenter);
  const externalMapUrl =
    mapUrl ||
    (activePoint
      ? `https://www.google.com/maps?q=${encodeURIComponent(formatCoords(activePoint))}&z=16`
      : '');

  return (
    <div className="ag-map-widget" dir={lang === 'ar' ? 'rtl' : 'ltr'}>
      {quotaExceeded && (
        <div className="ag-map-quota-banner" role="alert">
          <span>
            Google Maps Platform quota reached. If you are the app owner, visit{' '}
            <a
              href="https://developers.google.com/maps/ai/ai-studio?utm_campaign=gmp_mcp_codeassist_v1_aistudio#quota_exceeded_errors"
              target="_blank"
              rel="noopener noreferrer"
            >
              maps developer site
            </a>{' '}
            for instructions to update your account.
          </span>
        </div>
      )}

      {/* Header with active coordinates & external link */}
      <div className="ag-plan-map-head">
        <div>
          <b>{tr('Plan / carte de la parcelle')}</b>
          <small>
            {activePoint
              ? formatCoords(activePoint)
              : tr('Sélectionnez un point ou tracez les limites sur la carte.')}
          </small>
        </div>
        <div className="ag-map-head-actions">
          <button
            type="button"
            className="btn small"
            onClick={() => setMapType((prev) => (prev === 'hybrid' ? 'roadmap' : 'hybrid'))}
          >
            {mapType === 'hybrid' ? tr('Vue plan') : tr('Vue satellite')}
          </button>
          {externalMapUrl && (
            <a
              className="btn small"
              href={externalMapUrl}
              target="_blank"
              rel="noopener noreferrer"
            >
              {tr('Ouvrir dans Google Maps')}
            </a>
          )}
        </div>
      </div>

      {/* Automatic location toolbar (GPS + Internet fallback) */}
      <div className="ag-map-toolbar">
        <div className="ag-map-locate-group">
          <button
            type="button"
            className="btn small primary"
            disabled={locating !== null}
            onClick={locateAutoGpsOrInternet}
          >
            {locating === 'gps'
              ? tr('Recherche GPS…')
              : tr('Localisation automatique (GPS)')}
          </button>
          <button
            type="button"
            className="btn small"
            disabled={locating !== null}
            onClick={() => locateViaInternet(false)}
          >
            {locating === 'internet'
              ? tr('Localisation Internet…')
              : tr('Via Internet')}
          </button>
        </div>

        {locationInfo && (
          <span className="ag-map-loc-badge">
            {locationInfo.source === 'gps' ? tr('GPS') : tr('Internet')}
            {locationInfo.accuracy != null ? ` · ±${locationInfo.accuracy} m` : ''}
          </span>
        )}
      </div>

      {/* Two options: 1) Coordinates from map  2) Draw farm border */}
      <div className="ag-map-mode-tabs" role="tablist" aria-label={tr('Mode de localisation')}>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'point'}
          className={`ag-map-mode-btn${mode === 'point' ? ' is-active' : ''}`}
          onClick={() => handleModeSwitch('point')}
        >
          <span className="ag-map-mode-num">1</span>
          <span>{tr('Coordonnées depuis la carte')}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'polygon'}
          className={`ag-map-mode-btn${mode === 'polygon' ? ' is-active' : ''}`}
          onClick={() => handleModeSwitch('polygon')}
        >
          <span className="ag-map-mode-num">2</span>
          <span>{tr('Tracer les limites de la ferme')}</span>
        </button>
      </div>

      {/* Mode instructions & point-count border controls */}
      {mode === 'point' ? (
        <div className="ag-map-hint-bar">
          <span>
            {tr('Cliquez sur votre terrain sur la carte ou déplacez le repère pour obtenir les coordonnées.')}
          </span>
        </div>
      ) : (
        <div className="ag-map-draw-panel">
          <div className="ag-map-draw-top">
            <div className="ag-map-point-picker">
              <span className="ag-map-point-label">{tr('Nombre de points')}</span>
              <div className="ag-map-stepper">
                <button
                  type="button"
                  className="btn small"
                  disabled={pointCount <= MIN_BORDER_POINTS}
                  onClick={() => handlePointCountChange(pointCount - 1)}
                  aria-label="-"
                >
                  −
                </button>
                <input
                  type="number"
                  min={MIN_BORDER_POINTS}
                  max={MAX_BORDER_POINTS}
                  value={pointCount}
                  onChange={(ev) => {
                    const val = Number(ev.target.value);
                    if (Number.isFinite(val)) handlePointCountChange(val);
                  }}
                />
                <button
                  type="button"
                  className="btn small"
                  disabled={pointCount >= MAX_BORDER_POINTS}
                  onClick={() => handlePointCountChange(pointCount + 1)}
                  aria-label="+"
                >
                  +
                </button>
              </div>
              <button
                type="button"
                className="btn small primary"
                onClick={() => placePolygonPoints(pointCount, true)}
              >
                {boundary.length >= 3
                  ? tr('Replacer les points')
                  : tr('Placer {n} points', { n: pointCount })}
              </button>
            </div>

            <div className="ag-map-draw-actions">
              <button
                type="button"
                className={`btn small${slowEditPan ? ' primary' : ''}`}
                aria-pressed={slowEditPan}
                onClick={() => setSlowEditPan((prev) => !prev)}
              >
                {slowEditPan ? tr('Déplacement lent') : tr('Déplacement normal')}
              </button>
              {boundary.length > 0 && (
                <button
                  type="button"
                  className="btn small ghost"
                  onClick={handleClearBoundary}
                >
                  {tr('Effacer tracé')}
                </button>
              )}
            </div>
          </div>
          <div className="ag-map-draw-hint">
            {boundary.length >= 3
              ? tr('Déplacez les {n} points numérotés sur la carte pour ajuster les limites de votre ferme.', { n: boundary.length })
              : tr('Nombre de points') + `: ${pointCount}`}
            {slowEditPan ? ` · ${tr('Mode édition lent actif : la carte se déplace doucement pour manipuler les points avec précision.')}` : ''}
          </div>
        </div>
      )}

      {statusError && (
        <div className="ag-map-error" role="status">
          {statusError}
        </div>
      )}

      {/* Map Container (Explicit height required per CF2) */}
      <div className="ag-plan-map-canvas-wrap">
        {apiKey === null ? (
          <div className="ag-plan-map-empty">{tr('Chargement de la carte…')}</div>
        ) : !apiKey ? (
          <div className="ag-plan-map-empty">
            {tr('Clé Google Maps non configurée. Saisissez les coordonnées manuellement.')}
          </div>
        ) : (
          <APIProvider
            apiKey={apiKey}
            libraries={['geometry', 'marker']}
            language={lang}
            region="DZ"
          >
            <GoogleMap
              defaultCenter={initialPoint || DEFAULT_CENTER}
              defaultZoom={initialPoint ? 16 : 6}
              mapId="DEMO_MAP_ID"
              gestureHandling="greedy"
              streetViewControl={false}
              mapTypeControl={false}
              fullscreenControl={true}
              internalUsageAttributionIds={['gmp_mcp_codeassist_v1_aistudio']}
              style={{ width: '100%', height: '100%' }}
            >
              <ParcelMapCanvas
                mode={mode}
                mapType={mapType}
                slowEditPan={slowEditPan}
                selectedPoint={selectedPoint}
                boundary={boundary}
                accuracyHighlight={locationInfo}
                focusTarget={focusTarget}
                onSelectPoint={handleSelectPoint}
                onMoveVertex={handleMoveVertex}
                onAreaMeasured={setMeasuredAreaHa}
                onMapReady={(m) => {
                  mapInstanceRef.current = m;
                }}
              />
            </GoogleMap>
          </APIProvider>
        )}
      </div>

      {/* Coordinates & Drawn Boundary Readout */}
      {(activePoint || boundary.length > 0) && (
        <div className="ag-map-coords-card">
          <div className="ag-map-coords-summary">
            {activePoint && (
              <div>
                <span className="ag-map-coords-label">{tr('Coordonnées du centre')}</span>
                <div className="ag-map-area-apply">
                  <strong className="num">{formatCoords(activePoint)}</strong>
                  <button
                    type="button"
                    className="btn small primary"
                    onClick={handleApplyCenterCoords}
                  >
                    {centerApplied
                      ? tr('Coordonnées du centre appliquées.')
                      : tr('Appliquer les coordonnées du centre')}
                  </button>
                </div>
              </div>
            )}
            {measuredAreaHa != null && (
              <div>
                <span className="ag-map-coords-label">{tr('Superficie mesurée')}</span>
                <div className="ag-map-area-apply">
                  <strong className="num">{measuredAreaHa.toFixed(3)} ha</strong>
                  <button
                    type="button"
                    className="btn small"
                    onClick={() => onApplyAreaRef.current?.(measuredAreaHa)}
                  >
                    {tr('Appliquer la superficie')}
                  </button>
                </div>
              </div>
            )}
            <button
              type="button"
              className="btn small"
              onClick={handleCopyCoordinates}
            >
              {copied ? tr('Copié') : tr('Copier')}
            </button>
          </div>

          {boundary.length > 0 && (
            <details className="ag-map-vertices-details" open={boundary.length >= 3}>
              <summary>
                {tr('Coordonnées des limites de la parcelle ({n} points)', { n: boundary.length })}
              </summary>
              <div className="ag-map-vertices-grid">
                {boundary.map((pt, idx) => (
                  <div key={`${idx}-${pt.lat}-${pt.lng}`} className="ag-map-vertex-row num">
                    <span>#{idx + 1}</span>
                    <code>{formatCoords(pt)}</code>
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      )}
    </div>
  );
};

const roots = new WeakMap<HTMLElement, Root>();

export function mount(container: HTMLElement | null, props: FarmMapPickerProps): void {
  if (!container) return;
  let root = roots.get(container);
  if (!root) {
    root = createRoot(container);
    roots.set(container, root);
  }
  root.render(<FarmMapPicker {...props} />);
}

export function unmount(container: HTMLElement | null): void {
  if (!container) return;
  const root = roots.get(container);
  if (root) {
    root.unmount();
    roots.delete(container);
  }
}

if (typeof window !== 'undefined') {
  window.FarmMapPicker = { mount, unmount };
}
