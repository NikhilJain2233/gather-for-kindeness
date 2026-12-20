"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { Map as LeafletMap } from "leaflet";
import type { DispatchRoute, DispatchRoutePoint } from "../../lib/dispatch";

type RoutePointRole = "pickup" | "destination" | "suggested" | "previous";

interface RouteMapPoint {
  id: RoutePointRole;
  role: RoutePointRole;
  point: DispatchRoutePoint;
}

export default function DispatchRouteMap({
  route,
}: {
  route: DispatchRoute | null;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const [leaflet, setLeaflet] = useState<typeof import("leaflet") | null>(null);
  const [mapUnavailable, setMapUnavailable] = useState(false);

  const points = useMemo<RouteMapPoint[]>(() => {
    if (!route) return [];
    return [
      { id: "pickup", role: "pickup", point: route.pickup },
      { id: "destination", role: "destination", point: route.destination },
      ...(route.suggested_destination
        ? [{ id: "suggested" as const, role: "suggested" as const, point: route.suggested_destination }]
        : []),
      ...(route.previous_destination
        ? [{ id: "previous" as const, role: "previous" as const, point: route.previous_destination }]
        : []),
    ];
  }, [route]);

  useEffect(() => {
    let cancelled = false;

    void import("leaflet")
      .then((L) => {
        if (cancelled || !containerRef.current) return;

        const map = L.map(containerRef.current, { scrollWheelZoom: false });
        const tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          attribution:
            '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
          subdomains: "abc",
          maxZoom: 19,
        }).addTo(map);
        tiles.on("tileerror", () => {
          if (!cancelled) setMapUnavailable(true);
        });
        tiles.on("tileload", () => {
          if (!cancelled) setMapUnavailable(false);
        });
        map.setView([20, 0], 2);
        mapRef.current = map;
        setLeaflet(L);
      })
      .catch(() => {
        if (!cancelled) setMapUnavailable(true);
      });

    return () => {
      cancelled = true;
      mapRef.current?.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!leaflet || !map) return;

    const markers = leaflet.layerGroup().addTo(map);
    const bounds = leaflet.latLngBounds([]);

    for (const routePoint of points) {
      const { point, role } = routePoint;
      if (
        point.lat === null ||
        point.lng === null ||
        !Number.isFinite(point.lat) ||
        !Number.isFinite(point.lng)
      ) {
        continue;
      }

      const icon = leaflet.divIcon({
        className: "dispatch-route-marker-icon",
        html: `<span class="dispatch-route-marker dispatch-route-marker--${role}" aria-hidden="true"></span>`,
        iconSize: [34, 34],
        iconAnchor: [17, 17],
      });
      leaflet
        .marker([point.lat, point.lng], {
          icon,
          title: `${point.label} (${routePoint.id})`,
          alt: `${routePoint.id} point: ${point.label}`,
        })
        .bindTooltip(`${point.label} · ${point.city}`, { direction: "top" })
        .addTo(markers);
      bounds.extend([point.lat, point.lng]);
    }

    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 13 });
    } else {
      map.setView([20, 0], 2);
    }

    return () => {
      markers.removeFrom(map);
    };
  }, [leaflet, points]);

  const hasCoordinates = points.some(
    ({ point }) =>
      point.lat !== null &&
      point.lng !== null &&
      Number.isFinite(point.lat) &&
      Number.isFinite(point.lng)
  );

  return (
    <div className="dispatch-route-map-canvas">
      <div
        ref={containerRef}
        className="h-full w-full"
        role="region"
        aria-label="OpenStreetMap showing delivery pickup and destination points"
      />
      {mapUnavailable && (
        <div className="absolute inset-0 grid place-items-center bg-[var(--surface)] p-6 text-center text-sm text-[var(--muted)]">
          The map couldn’t be loaded. Check your internet connection and try again.
        </div>
      )}
      {route && !hasCoordinates && (
        <div className="dispatch-map-note pointer-events-none absolute inset-x-4 top-4 rounded-xl p-3 text-center text-xs font-semibold shadow">
          Coordinates aren’t available for this pickup or destination yet.
        </div>
      )}
    </div>
  );
}
