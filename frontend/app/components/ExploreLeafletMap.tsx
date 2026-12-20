"use client";

import { useEffect, useRef, useState } from "react";
import type { Map as LeafletMap } from "leaflet";

export interface MapLocation {
  id: string;
  title: string;
  city: string;
  latitude: number;
  longitude: number;
  severity: string;
  remainingNeed: number;
  minimumTemperature: number;
  matchCount: number;
}

interface ExploreLeafletMapProps {
  locations: MapLocation[];
  selectedId: string | null;
  userLocation: { latitude: number; longitude: number } | null;
  onSelect: (id: string) => void;
}

export default function ExploreLeafletMap({
  locations,
  selectedId,
  userLocation,
  onSelect,
}: ExploreLeafletMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const onSelectRef = useRef(onSelect);
  const [leaflet, setLeaflet] = useState<typeof import("leaflet") | null>(null);
  const [mapUnavailable, setMapUnavailable] = useState(false);

  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  useEffect(() => {
    let cancelled = false;

    void import("leaflet")
      .then((L) => {
        if (cancelled || !containerRef.current) return;

        const map = L.map(containerRef.current, {
          scrollWheelZoom: false,
        });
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

    const markers = leaflet.layerGroup().addTo(map);
    const bounds = leaflet.latLngBounds([]);

    for (const location of locations) {
      const severity =
        location.severity === "CRITICAL"
          ? "critical"
          : location.severity === "HIGH"
            ? "high"
            : "normal";
      const icon = leaflet.divIcon({
        className: "explore-map-marker-icon",
        html: `<span class="explore-map-marker explore-map-marker--${severity}" aria-hidden="true"><span></span></span>`,
        iconSize: [36, 42],
        iconAnchor: [18, 38],
      });
      const marker = leaflet.marker(
        [location.latitude, location.longitude],
        { icon, title: location.title, alt: `Shelter need: ${location.title}` }
      );
      marker.bindTooltip(location.title, { direction: "top", offset: [0, -30] });
      marker.on("click", () => onSelectRef.current(location.id));
      marker.addTo(markers);
      bounds.extend([location.latitude, location.longitude]);
    }

    if (userLocation) {
      const userIcon = leaflet.divIcon({
        className: "explore-map-user-icon",
        html: '<span class="explore-map-user-marker" aria-hidden="true"></span>',
        iconSize: [32, 32],
        iconAnchor: [16, 16],
      });
      leaflet
        .marker([userLocation.latitude, userLocation.longitude], {
          icon: userIcon,
          title: "Your location, shown only in this browser session",
          alt: "Your current device location",
          zIndexOffset: 1000,
        })
        .bindTooltip("Your location", { direction: "top" })
        .addTo(markers);
      bounds.extend([userLocation.latitude, userLocation.longitude]);
    }

    const selected = locations.find((location) => location.id === selectedId);
    if (selected) {
      map.setView([selected.latitude, selected.longitude], 14);
    } else if (userLocation) {
      map.setView([userLocation.latitude, userLocation.longitude], 14);
    } else if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 13 });
    }

    return () => {
      markers.removeFrom(map);
    };
  }, [leaflet, locations, selectedId, userLocation]);

  return (
    <div className="explore-map-canvas">
      <div
        ref={containerRef}
        className="h-full w-full"
        role="region"
        aria-label="Interactive OpenStreetMap showing shelter locations"
      />
      {mapUnavailable && (
        <div className="absolute inset-0 grid place-items-center bg-slate-100 p-6 text-center text-sm text-slate-600">
          The map couldn’t be loaded. Check your internet connection and try again.
        </div>
      )}
    </div>
  );
}
