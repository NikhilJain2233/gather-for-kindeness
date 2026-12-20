"use client";

import { useEffect, useRef, useState } from "react";
import type { Map as LeafletMap } from "leaflet";
import type { DispatchRoute } from "../../lib/dispatch";

export interface LiveTrackingMarker {
  runId: string;
  route: DispatchRoute | null;
  status: string;
  currentLocation: { latitude: number; longitude: number } | null;
}

export default function LiveTrackingMap({
  markers,
  selectedRunId,
  onSelectRun,
}: {
  markers: LiveTrackingMarker[];
  selectedRunId: string | null;
  onSelectRun: (runId: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const onSelectRef = useRef(onSelectRun);
  const [leaflet, setLeaflet] = useState<typeof import("leaflet") | null>(null);
  const [mapUnavailable, setMapUnavailable] = useState(false);
  const hasMapData = markers.some((item) => {
    const routePoints = item.route
      ? [item.route.pickup, item.route.destination]
      : [];
    return Boolean(
      item.currentLocation ||
        routePoints.some(
          (point) =>
            point.lat !== null &&
            point.lng !== null &&
            Number.isFinite(point.lat) &&
            Number.isFinite(point.lng)
        )
    );
  });

  useEffect(() => {
    onSelectRef.current = onSelectRun;
  }, [onSelectRun]);

  useEffect(() => {
    let cancelled = false;
    void import("leaflet")
      .then((L) => {
        if (cancelled || !containerRef.current) return;
        const map = L.map(containerRef.current, { scrollWheelZoom: true });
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
    if (!hasMapData || !leaflet || !map) return;
    const markersLayer = leaflet.layerGroup().addTo(map);
    const bounds = leaflet.latLngBounds([]);

    for (const item of markers) {
      const points = item.route
        ? [item.route.pickup, item.route.destination]
        : [];
      const validPoints = points.filter(
        (point) =>
          point.lat !== null &&
          point.lng !== null &&
          Number.isFinite(point.lat) &&
          Number.isFinite(point.lng)
      );

      if (validPoints.length >= 2) {
        const line = validPoints.map(
          (point) => [point.lat as number, point.lng as number] as [number, number]
        );
        leaflet
          .polyline(line, {
            color: item.runId === selectedRunId ? "#c7f36b" : "#73d0f7",
            weight: item.runId === selectedRunId ? 5 : 3,
            opacity: item.runId === selectedRunId ? 1 : 0.72,
          })
          .addTo(markersLayer);
      }

      for (const point of validPoints) {
        if (item.route && point === item.route.pickup) {
          const icon = leaflet.divIcon({
            className: "live-map-marker-icon",
            html: '<span class="live-map-marker live-map-marker--pickup" aria-hidden="true"></span>',
            iconSize: [24, 24],
            iconAnchor: [12, 12],
          });
          leaflet
            .marker([point.lat as number, point.lng as number], { icon, title: point.label })
            .addTo(markersLayer);
        } else {
          const icon = leaflet.divIcon({
            className: "live-map-marker-icon",
            html: '<span class="live-map-marker live-map-marker--destination" aria-hidden="true"></span>',
            iconSize: [24, 24],
            iconAnchor: [12, 12],
          });
          leaflet
            .marker([point.lat as number, point.lng as number], { icon, title: point.label })
            .addTo(markersLayer);
        }
        bounds.extend([point.lat as number, point.lng as number]);
      }

      if (item.currentLocation) {
        const runSuffix = item.runId.split("-").pop() ?? item.runId.slice(0, 8);
        const icon = leaflet.divIcon({
          className: "live-map-marker-icon",
          html: '<span class="live-map-marker live-map-marker--volunteer" aria-hidden="true"></span>',
          iconSize: [34, 34],
          iconAnchor: [17, 17],
        });
        const marker = leaflet.marker(
          [item.currentLocation.latitude, item.currentLocation.longitude],
          {
            icon,
            title: `Volunteer · Run ${runSuffix} · ${item.status}`,
            zIndexOffset: item.runId === selectedRunId ? 1000 : 0,
          }
        );
        marker.on("click", () => onSelectRef.current(item.runId));
        marker.addTo(markersLayer);
        bounds.extend([
          item.currentLocation.latitude,
          item.currentLocation.longitude,
        ]);
      }
    }

    if (selectedRunId) {
      const selected = markers.find((item) => item.runId === selectedRunId);
      if (selected) {
        const routePoints = selected.route
          ? [selected.route.pickup, selected.route.destination].filter(
          (point) =>
            point.lat !== null &&
            point.lng !== null &&
            Number.isFinite(point.lat) &&
            Number.isFinite(point.lng)
            )
          : [];
        if (routePoints.length > 0) {
          const latlngs = routePoints.map((point) => [
            point.lat as number,
            point.lng as number,
          ]);
          map.fitBounds(latlngs as [number, number][], {
            padding: [80, 80],
            maxZoom: 13,
          });
        }
        if (selected.currentLocation) {
          map.panTo([
            selected.currentLocation.latitude,
            selected.currentLocation.longitude,
          ]);
        }
      }
    } else if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 12 });
    }

    return () => {
      markersLayer.removeFrom(map);
    };
  }, [hasMapData, leaflet, markers, selectedRunId]);

  return (
    <div className="live-map-canvas">
      <div ref={containerRef} className="h-full w-full" role="region" aria-label="Live OpenStreetMap" />
      {!hasMapData && (
        <div className="live-map-no-data" role="status">
          Campaign location data will appear here when a route has coordinates or a volunteer shares their location.
        </div>
      )}
      {mapUnavailable && (
        <div className="live-map-unavailable">
          The map could not be loaded. Check your internet connection and try again.
        </div>
      )}
    </div>
  );
}
