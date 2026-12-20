"use client";

import { useEffect, useRef, useState } from "react";
import type { Map as LeafletMap } from "leaflet";
import type { DispatchRoute, ShelterNeed } from "../../lib/dispatch";

export interface LiveTrackingMarker {
  runId: string;
  route: DispatchRoute | null;
  status: string;
  currentLocation: { latitude: number; longitude: number } | null;
}

export default function LiveTrackingMap({
  markers,
  needs,
  selectedRunId,
  onSelectRun,
}: {
  markers: LiveTrackingMarker[];
  needs: ShelterNeed[];
  selectedRunId: string | null;
  onSelectRun: (runId: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const onSelectRef = useRef(onSelectRun);
  const [leaflet, setLeaflet] = useState<typeof import("leaflet") | null>(null);
  const [mapUnavailable, setMapUnavailable] = useState(false);

  useEffect(() => {
    onSelectRef.current = onSelectRun;
  }, [onSelectRun]);

  useEffect(() => {
    let cancelled = false;
    void import("leaflet")
      .then((L) => {
        if (cancelled || !containerRef.current) return;
        const map = L.map(containerRef.current, { scrollWheelZoom: true });
        L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
          attribution:
            '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>',
          maxZoom: 19,
        }).addTo(map);
        map.setView([28.6139, 77.209], 11);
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
    const markersLayer = leaflet.layerGroup().addTo(map);
    const bounds = leaflet.latLngBounds([]);

    for (const need of needs) {
      if (need.lat === null || need.lng === null) continue;
      const icon = leaflet.divIcon({
        className: "live-map-marker-icon",
        html: '<span class="live-map-marker live-map-marker--shelter" aria-hidden="true"></span>',
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      });
      leaflet
        .marker([need.lat, need.lng], { icon, title: need.shelter_name })
        .bindTooltip(`${need.shelter_name} · ${need.remaining_unclaimed_need} needed`, {
          direction: "top",
        })
        .addTo(markersLayer);
      bounds.extend([need.lat, need.lng]);
    }

    for (const item of markers) {
      const points = item.route
        ? [
            item.route.pickup,
            item.route.destination,
            ...(item.route.suggested_destination
              ? [item.route.suggested_destination]
              : []),
          ]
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
            title: `Volunteer · Run ${item.runId.slice(0, 8)} · ${item.status}`,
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
  }, [leaflet, markers, needs, selectedRunId]);

  return (
    <div className="live-map-canvas">
      <div ref={containerRef} className="h-full w-full" role="region" aria-label="Live OpenStreetMap" />
      {mapUnavailable && (
        <div className="live-map-unavailable">
          The map could not be loaded. Check your internet connection and try again.
        </div>
      )}
    </div>
  );
}
