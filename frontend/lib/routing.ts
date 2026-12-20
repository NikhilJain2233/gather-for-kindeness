export interface LatLngPoint {
  lat: number;
  lng: number;
}

export interface RoadRouteResult {
  coordinates: [number, number][];
  distanceKm: number;
  durationMin: number;
  isRoad: boolean;
}

const routeCache = new Map<string, RoadRouteResult>();

function roundCoord(n: number): string {
  return n.toFixed(4);
}

export function haversineKm(a: LatLngPoint, b: LatLngPoint): number {
  const r = 6371;
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const sinLat = Math.sin(dLat / 2);
  const sinLng = Math.sin(dLng / 2);
  const h =
    sinLat * sinLat +
    Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * sinLng * sinLng;
  return Math.round(2 * r * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h)) * 10) / 10;
}

export function isValidPoint(
  p: { lat: number | null | undefined; lng: number | null | undefined } | null | undefined
): p is LatLngPoint {
  return Boolean(
    p &&
      typeof p.lat === "number" &&
      typeof p.lng === "number" &&
      Number.isFinite(p.lat) &&
      Number.isFinite(p.lng)
  );
}

export async function fetchDrivingRoute(
  from: LatLngPoint,
  to: LatLngPoint,
  signal?: AbortSignal
): Promise<RoadRouteResult> {
  const key = `${roundCoord(from.lat)},${roundCoord(from.lng)}->${roundCoord(to.lat)},${roundCoord(to.lng)}`;
  const cached = routeCache.get(key);
  if (cached) return cached;

  const fallbackDist = haversineKm(from, to);
  const fallback: RoadRouteResult = {
    coordinates: [
      [from.lat, from.lng],
      [to.lat, to.lng],
    ],
    distanceKm: fallbackDist,
    durationMin: Math.max(4, Math.round((fallbackDist / 24) * 60)),
    isRoad: false,
  };

  if (fallbackDist < 0.05) {
    routeCache.set(key, fallback);
    return fallback;
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 4500);
  const onAbort = () => controller.abort();
  signal?.addEventListener("abort", onAbort);

  try {
    const url =
      `https://router.project-osrm.org/route/v1/driving/` +
      `${from.lng},${from.lat};${to.lng},${to.lat}` +
      `?overview=full&geometries=geojson`;
    const res = await fetch(url, { signal: controller.signal });
    if (!res.ok) return fallback;
    const json = (await res.json()) as {
      code?: string;
      routes?: {
        distance?: number;
        duration?: number;
        geometry?: { coordinates?: [number, number][] };
      }[];
    };
    const route = json.routes?.[0];
    const coords = route?.geometry?.coordinates;
    if (json.code !== "Ok" || !coords || coords.length < 2) {
      return fallback;
    }
    const result: RoadRouteResult = {
      coordinates: coords.map(([lng, lat]) => [lat, lng]),
      distanceKm: Math.round(((route.distance ?? 0) / 1000) * 10) / 10,
      durationMin: Math.max(1, Math.round((route.duration ?? 0) / 60)),
      isRoad: true,
    };
    routeCache.set(key, result);
    return result;
  } catch {
    return fallback;
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener("abort", onAbort);
  }
}

export function formatDuration(minutes: number): string {
  if (!Number.isFinite(minutes) || minutes <= 0) return "--";
  if (minutes < 60) return `${Math.round(minutes)} min`;
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return m === 0 ? `${h} hr` : `${h}h ${String(m).padStart(2, "0")}m`;
}

export function googleMapsDirectionsUrl(
  from: LatLngPoint | null | undefined,
  to: LatLngPoint | null | undefined
): string | null {
  if (!to) return null;
  const dest = `${to.lat},${to.lng}`;
  if (!from) {
    return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(dest)}`;
  }
  const orig = `${from.lat},${from.lng}`;
  return `https://www.google.com/maps/dir/?api=1&origin=${encodeURIComponent(orig)}&destination=${encodeURIComponent(dest)}&travelmode=driving`;
}
