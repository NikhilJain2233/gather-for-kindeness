"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Crosshair, Maximize2 } from "lucide-react";
import type { LayerGroup, Map as LeafletMap, Marker, TileLayer } from "leaflet";
import type { DispatchRoute } from "../../lib/dispatch";
import {
  fetchDrivingRoute,
  isValidPoint,
  type RoadRouteResult,
} from "../../lib/routing";

export interface LiveTrackingMarker {
  runId: string;
  route: DispatchRoute | null;
  status: string;
  severity?: string | null;
  minTempC?: number | null;
  claimedQuantity?: number;
  currentLocation: { latitude: number; longitude: number } | null;
  locationUpdatedAt?: string | null;
}

function escapeHtml(raw: string): string {
  return raw
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function statusAccent(status: string, severity?: string | null): string {
  if (status === "REROUTE_NEEDED") return "#f5c84c";
  if (severity === "CRITICAL") return "#ff6f9d";
  if (severity === "HIGH") return "#f5c84c";
  return "#73d0f7";
}

function routeKeyForPoints(
  a: { lat: number; lng: number },
  b: { lat: number; lng: number }
): string {
  return `${a.lat.toFixed(4)},${a.lng.toFixed(4)}->${b.lat.toFixed(4)},${b.lng.toFixed(4)}`;
}

export default function LiveTrackingMap({
  markers,
  selectedRunId,
  onSelectRun,
  onRoadRoutes,
}: {
  markers: LiveTrackingMarker[];
  selectedRunId: string | null;
  onSelectRun: (runId: string) => void;
  onRoadRoutes?: (routes: Record<string, RoadRouteResult>) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const routesLayerRef = useRef<LayerGroup | null>(null);
  const pinsLayerRef = useRef<LayerGroup | null>(null);
  const gpsMarkersRef = useRef<Map<string, Marker>>(new Map());
  const onSelectRef = useRef(onSelectRun);
  const onRoadRoutesRef = useRef(onRoadRoutes);
  const lastFitSelectionRef = useRef<string | null>(null);
  const lastFitHadRoadRef = useRef(false);
  const prevSelectedRunIdRef = useRef<string | null>(null);
  const viewModeRef = useRef<"selected" | "all">("selected");
  const hasFittedInitiallyRef = useRef(false);
  const tileFallbackUsedRef = useRef(false);

  const [leaflet, setLeaflet] = useState<typeof import("leaflet") | null>(null);
  const [mapUnavailable, setMapUnavailable] = useState(false);
  const [primaryRoadRoutes, setPrimaryRoadRoutes] = useState<
    Record<string, RoadRouteResult>
  >({});
  const [suggestedRoadRoutes, setSuggestedRoadRoutes] = useState<
    Record<string, RoadRouteResult>
  >({});
  const [previousRoadRoutes, setPreviousRoadRoutes] = useState<
    Record<string, RoadRouteResult>
  >({});

  useEffect(() => {
    onSelectRef.current = onSelectRun;
  }, [onSelectRun]);

  useEffect(() => {
    onRoadRoutesRef.current = onRoadRoutes;
  }, [onRoadRoutes]);

  // Stable signature for static route endpoints so 15s GPS polling does not refetch OSRM.
  const geometrySignature = useMemo(
    () =>
      markers
        .map((m) => {
          const r = m.route;
          if (!r) return m.runId;
          const p = isValidPoint(r.pickup)
            ? `${r.pickup.lat.toFixed(4)},${r.pickup.lng.toFixed(4)}`
            : "x";
          const d = isValidPoint(r.destination)
            ? `${r.destination.lat.toFixed(4)},${r.destination.lng.toFixed(4)}`
            : "x";
          const s = isValidPoint(r.suggested_destination)
            ? `${r.suggested_destination.lat.toFixed(4)},${r.suggested_destination.lng.toFixed(4)}`
            : "x";
          const pv = isValidPoint(r.previous_destination)
            ? `${r.previous_destination.lat.toFixed(4)},${r.previous_destination.lng.toFixed(4)}`
            : "x";
          return `${m.runId}:${p}|${d}|${s}|${pv}`;
        })
        .join(";"),
    [markers]
  );

  // Initialize Leaflet map once with Esri Dark Gray Canvas tiles + automatic OSM dark-filtered fallback.
  useEffect(() => {
    let cancelled = false;
    let resizeObserver: ResizeObserver | null = null;
    const gpsMarkers = gpsMarkersRef.current;

    void import("leaflet")
      .then((L) => {
        if (cancelled || !containerRef.current) return;
        const map = L.map(containerRef.current, {
          scrollWheelZoom: true,
          zoomControl: false,
          attributionControl: true,
        });
        L.control.zoom({ position: "bottomright" }).addTo(map);
        map.setView([28.6139, 77.209], 11);

        let fallbackLayer: TileLayer | null = null;
        let labelsLayer: TileLayer | null = null;
        let errorCount = 0;

        // Esri ArcGIS Dark Gray Canvas + crisp transparent labels (zero API key, zero watermark).
        const darkTiles = L.tileLayer(
          "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
          {
            attribution:
              'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; Esri, HERE, Garmin, OpenStreetMap',
            maxNativeZoom: 16,
            maxZoom: 19,
            className: "zt-tiles-esri-dark",
          }
        ).addTo(map);

        labelsLayer = L.tileLayer(
          "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
          {
            maxNativeZoom: 16,
            maxZoom: 19,
            opacity: 0.92,
            className: "zt-tiles-esri-labels",
          }
        ).addTo(map);

        darkTiles.on("tileload", () => {
          if (!cancelled) setMapUnavailable(false);
        });
        darkTiles.on("tileerror", () => {
          errorCount += 1;
          if (!cancelled && errorCount >= 3 && !tileFallbackUsedRef.current) {
            tileFallbackUsedRef.current = true;
            darkTiles.removeFrom(map);
            labelsLayer?.removeFrom(map);
            fallbackLayer = L.tileLayer(
              "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
              {
                attribution:
                  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
                subdomains: "abc",
                maxZoom: 19,
                className: "zt-tiles-dark-fallback",
              }
            ).addTo(map);
            fallbackLayer.on("tileload", () => {
              if (!cancelled) setMapUnavailable(false);
            });
            fallbackLayer.on("tileerror", () => {
              if (!cancelled) setMapUnavailable(true);
            });
          }
        });

        routesLayerRef.current = L.layerGroup().addTo(map);
        pinsLayerRef.current = L.layerGroup().addTo(map);
        mapRef.current = map;

        if (typeof ResizeObserver !== "undefined") {
          resizeObserver = new ResizeObserver(() => {
            map.invalidateSize({ animate: false });
          });
          resizeObserver.observe(containerRef.current);
        }

        setLeaflet(L);
      })
      .catch(() => {
        if (!cancelled) setMapUnavailable(true);
      });

    return () => {
      cancelled = true;
      resizeObserver?.disconnect();
      gpsMarkers.clear();
      routesLayerRef.current = null;
      pinsLayerRef.current = null;
      mapRef.current?.remove();
      mapRef.current = null;
    };
  }, []);

  // Resolve OSRM road geometry whenever route endpoints change (cached in routing.ts).
  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    const tasks: Promise<void>[] = [];
    const nextPrimary: Record<string, RoadRouteResult> = {};
    const nextSuggested: Record<string, RoadRouteResult> = {};
    const nextPrevious: Record<string, RoadRouteResult> = {};
    const seenPrimary = new Map<string, Promise<RoadRouteResult>>();

    const fetchCached = (
      from: { lat: number; lng: number },
      to: { lat: number; lng: number }
    ) => {
      const k = routeKeyForPoints(from, to);
      const existing = seenPrimary.get(k);
      if (existing) return existing;
      const promise = fetchDrivingRoute(from, to, controller.signal);
      seenPrimary.set(k, promise);
      return promise;
    };

    for (const item of markers) {
      const r = item.route;
      if (!r) continue;
      if (isValidPoint(r.pickup) && isValidPoint(r.destination)) {
        tasks.push(
          fetchCached(r.pickup, r.destination).then((res) => {
            nextPrimary[item.runId] = res;
          })
        );
      }
      if (isValidPoint(r.suggested_destination)) {
        const origin = isValidPoint(r.destination)
          ? r.destination
          : isValidPoint(r.pickup)
            ? r.pickup
            : null;
        if (origin) {
          tasks.push(
            fetchCached(origin, r.suggested_destination).then((res) => {
              nextSuggested[item.runId] = res;
            })
          );
        }
      }
      if (isValidPoint(r.pickup) && isValidPoint(r.previous_destination)) {
        tasks.push(
          fetchCached(r.pickup, r.previous_destination).then((res) => {
            nextPrevious[item.runId] = res;
          })
        );
      }
    }

    void Promise.allSettled(tasks).then(() => {
      if (cancelled) return;
      setPrimaryRoadRoutes(nextPrimary);
      setSuggestedRoadRoutes(nextSuggested);
      setPreviousRoadRoutes(nextPrevious);
      onRoadRoutesRef.current?.(nextPrimary);
    });

    return () => {
      cancelled = true;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [geometrySignature]);

  // Draw highlighted road routes and static hub/shelter markers.
  useEffect(() => {
    const map = mapRef.current;
    const routesLayer = routesLayerRef.current;
    const pinsLayer = pinsLayerRef.current;
    if (!leaflet || !map || !routesLayer || !pinsLayer) return;

    routesLayer.clearLayers();
    pinsLayer.clearLayers();

    // Sort so selected route renders last (on top of all other corridors).
    const ordered = [...markers].sort((a, b) => {
      const aSel = a.runId === selectedRunId ? 1 : 0;
      const bSel = b.runId === selectedRunId ? 1 : 0;
      return aSel - bSel;
    });

    const drawnPickupKeys = new Set<string>();
    const drawnShelterKeys = new Set<string>();

    for (const item of ordered) {
      const isSelected = item.runId === selectedRunId;
      const r = item.route;
      if (!r) continue;

      // 1. Previous destination route (muted dotted slate)
      const prevRoad = previousRoadRoutes[item.runId];
      if (prevRoad && prevRoad.coordinates.length >= 2) {
        leaflet
          .polyline(prevRoad.coordinates, {
            color: "#6b7280",
            weight: isSelected ? 3 : 1.5,
            opacity: isSelected ? 0.7 : 0.35,
            dashArray: "4 7",
            lineCap: "round",
          })
          .addTo(routesLayer);
      }

      // 2. Primary route (halo + dark casing + luminous core)
      const primaryRoad = primaryRoadRoutes[item.runId];
      const fallbackLine: [number, number][] | null =
        isValidPoint(r.pickup) && isValidPoint(r.destination)
          ? [
              [r.pickup.lat, r.pickup.lng],
              [r.destination.lat, r.destination.lng],
            ]
          : null;
      const coords =
        primaryRoad && primaryRoad.coordinates.length >= 2
          ? primaryRoad.coordinates
          : fallbackLine;

      if (coords && coords.length >= 2) {
        const accent =
          item.status === "REROUTE_NEEDED"
            ? "#f5c84c"
            : isSelected
              ? "#c7f36b"
              : statusAccent(item.status, item.severity);

        if (isSelected) {
          // Soft glow halo
          leaflet
            .polyline(coords, {
              color: accent,
              weight: 14,
              opacity: 0.18,
              lineCap: "round",
              lineJoin: "round",
              interactive: false,
            })
            .addTo(routesLayer);
          // Crisp obsidian casing so roads cleanly separate at junctions
          leaflet
            .polyline(coords, {
              color: "#0a0a0a",
              weight: 7,
              opacity: 0.92,
              lineCap: "round",
              lineJoin: "round",
              interactive: false,
            })
            .addTo(routesLayer);
        }

        const core = leaflet
          .polyline(coords, {
            color: accent,
            weight: isSelected ? 4 : 2.5,
            opacity: isSelected ? 1 : 0.52,
            lineCap: "round",
            lineJoin: "round",
            dashArray: item.status === "REROUTE_NEEDED" && isSelected ? "10 8" : undefined,
          })
          .addTo(routesLayer);

        core.on("click", () => onSelectRef.current(item.runId));
        const distLabel = primaryRoad
          ? `${primaryRoad.distanceKm} km · ${primaryRoad.isRoad ? "road" : "est."}`
          : "";
        core.bindTooltip(
          `<div class="zt-tooltip"><strong>${escapeHtml(r.pickup.label)}</strong><span>&rarr; ${escapeHtml(r.destination.label)}</span>${distLabel ? `<small>${escapeHtml(distLabel)}</small>` : ""}</div>`,
          { sticky: true, direction: "top", opacity: 0.98 }
        );
      }

      // 3. Suggested reroute dashed amber road arc
      const sugRoad = suggestedRoadRoutes[item.runId];
      if (sugRoad && sugRoad.coordinates.length >= 2) {
        if (isSelected) {
          leaflet
            .polyline(sugRoad.coordinates, {
              color: "#f5c84c",
              weight: 10,
              opacity: 0.14,
              lineCap: "round",
              interactive: false,
            })
            .addTo(routesLayer);
        }
        const sugLine = leaflet
          .polyline(sugRoad.coordinates, {
            color: "#f5c84c",
            weight: isSelected ? 3.5 : 2,
            opacity: isSelected ? 0.95 : 0.45,
            dashArray: "8 8",
            lineCap: "round",
          })
          .addTo(routesLayer);
        sugLine.bindTooltip(
          `<div class="zt-tooltip"><strong>Suggested reroute</strong><span>${escapeHtml(r.suggested_destination?.label ?? "Alternate shelter")}</span>${sugRoad ? `<small>${sugRoad.distanceKm} km · ${sugRoad.durationMin} min</small>` : ""}</div>`,
          { sticky: true, direction: "top", opacity: 0.98 }
        );
      }

      // 4. Pickup hub marker (deduplicated per coordinate)
      if (isValidPoint(r.pickup)) {
        const pkKey = `${r.pickup.lat.toFixed(4)},${r.pickup.lng.toFixed(4)}`;
        if (!drawnPickupKeys.has(pkKey) || isSelected) {
          drawnPickupKeys.add(pkKey);
          const icon = leaflet.divIcon({
            className: "zt-pin-host",
            html: `<span class="zt-pin zt-pin--pickup${isSelected ? " is-active" : ""}"></span>`,
            iconSize: isSelected ? [20, 20] : [14, 14],
            iconAnchor: isSelected ? [10, 10] : [7, 7],
          });
          leaflet
            .marker([r.pickup.lat, r.pickup.lng], {
              icon,
              zIndexOffset: isSelected ? 700 : 300,
              title: r.pickup.label,
            })
            .bindTooltip(
              `<div class="zt-tooltip"><strong>${escapeHtml(r.pickup.label)}</strong><small>Collection hub · ${escapeHtml(r.pickup.city)}</small></div>`,
              { direction: "top", offset: [0, -10], opacity: 0.98 }
            )
            .on("click", () => onSelectRef.current(item.runId))
            .addTo(pinsLayer);
        }
      }

      // 5. Destination shelter marker (colored by severity/status)
      if (isValidPoint(r.destination)) {
        const shKey = `${r.destination.lat.toFixed(4)},${r.destination.lng.toFixed(4)}`;
        if (!drawnShelterKeys.has(shKey) || isSelected) {
          drawnShelterKeys.add(shKey);
          const mod =
            item.severity === "CRITICAL"
              ? "critical"
              : item.status === "REROUTE_NEEDED" || item.severity === "HIGH"
                ? "high"
                : "normal";
          const icon = leaflet.divIcon({
            className: "zt-pin-host",
            html: `<span class="zt-pin zt-pin--shelter zt-pin--${mod}${isSelected ? " is-active" : ""}"></span>`,
            iconSize: isSelected ? [22, 22] : [15, 15],
            iconAnchor: isSelected ? [11, 11] : [7.5, 7.5],
          });
          const tempNote =
            typeof item.minTempC === "number"
              ? ` · ${item.minTempC.toFixed(1)}°C low`
              : "";
          leaflet
            .marker([r.destination.lat, r.destination.lng], {
              icon,
              zIndexOffset: isSelected ? 800 : 400,
              title: r.destination.label,
            })
            .bindTooltip(
              `<div class="zt-tooltip"><strong>${escapeHtml(r.destination.label)}</strong><small>Shelter · ${escapeHtml(r.destination.city)}${escapeHtml(tempNote)}</small></div>`,
              { direction: "top", offset: [0, -12], opacity: 0.98 }
            )
            .on("click", () => onSelectRef.current(item.runId))
            .addTo(pinsLayer);
        }
      }

      // 6. Suggested reroute marker
      if (isValidPoint(r.suggested_destination) && isSelected) {
        const icon = leaflet.divIcon({
          className: "zt-pin-host",
          html: '<span class="zt-pin zt-pin--reroute"></span>',
          iconSize: [20, 20],
          iconAnchor: [10, 10],
        });
        leaflet
          .marker([r.suggested_destination.lat, r.suggested_destination.lng], {
            icon,
            zIndexOffset: 750,
            title: r.suggested_destination.label,
          })
          .bindTooltip(
            `<div class="zt-tooltip"><strong>${escapeHtml(r.suggested_destination.label)}</strong><small>Suggested reroute target</small></div>`,
            { direction: "top", offset: [0, -12], opacity: 0.98 }
          )
          .addTo(pinsLayer);
      }

      // 7. Previous destination marker
      if (isValidPoint(r.previous_destination) && isSelected) {
        const icon = leaflet.divIcon({
          className: "zt-pin-host",
          html: '<span class="zt-pin zt-pin--previous"></span>',
          iconSize: [14, 14],
          iconAnchor: [7, 7],
        });
        leaflet
          .marker([r.previous_destination.lat, r.previous_destination.lng], {
            icon,
            zIndexOffset: 350,
            title: r.previous_destination.label,
          })
          .bindTooltip(
            `<div class="zt-tooltip"><strong>${escapeHtml(r.previous_destination.label)}</strong><small>Previous destination</small></div>`,
            { direction: "top", offset: [0, -10], opacity: 0.98 }
          )
          .addTo(pinsLayer);
      }
    }
  }, [
    leaflet,
    markers,
    primaryRoadRoutes,
    previousRoadRoutes,
    selectedRunId,
    suggestedRoadRoutes,
  ]);

  // Update live opted-in volunteer GPS markers in-place (smooth, zero flicker/zoom jump).
  useEffect(() => {
    const map = mapRef.current;
    if (!leaflet || !map) return;

    const liveIds = new Set<string>();
    for (const item of markers) {
      if (!item.currentLocation) continue;
      liveIds.add(item.runId);
      const isSelected = item.runId === selectedRunId;
      const runSuffix = item.runId.slice(-6).toUpperCase();
      const icon = leaflet.divIcon({
        className: "zt-pin-host",
        html: `<span class="zt-gps${isSelected ? " is-active" : ""}"><i class="zt-gps-ring"></i><i class="zt-gps-core"></i></span>`,
        iconSize: [34, 34],
        iconAnchor: [17, 17],
      });
      const existing = gpsMarkersRef.current.get(item.runId);
      const tooltipHtml = `<div class="zt-tooltip"><strong>Live GPS · ${escapeHtml(runSuffix)}</strong><small>${escapeHtml(item.status.replaceAll("_", " "))}</small></div>`;
      if (existing) {
        existing.setLatLng([
          item.currentLocation.latitude,
          item.currentLocation.longitude,
        ]);
        existing.setIcon(icon);
        existing.setZIndexOffset(isSelected ? 1000 : 850);
        existing.setTooltipContent(tooltipHtml);
      } else {
        const marker = leaflet
          .marker(
            [item.currentLocation.latitude, item.currentLocation.longitude],
            {
              icon,
              zIndexOffset: isSelected ? 1000 : 850,
              title: `Live GPS ${runSuffix}`,
            }
          )
          .bindTooltip(tooltipHtml, {
            direction: "top",
            offset: [0, -14],
            opacity: 0.98,
          })
          .on("click", () => onSelectRef.current(item.runId))
          .addTo(map);
        gpsMarkersRef.current.set(item.runId, marker);
      }
    }

    for (const [id, marker] of gpsMarkersRef.current.entries()) {
      if (!liveIds.has(id)) {
        marker.removeFrom(map);
        gpsMarkersRef.current.delete(id);
      }
    }
  }, [leaflet, markers, selectedRunId]);

  function fitBoundsTo(mode: "selected" | "all", animate = true) {
    const map = mapRef.current;
    if (!leaflet || !map || markers.length === 0) return;

    viewModeRef.current = mode;
    const targetKey = mode === "all" ? "__ALL__" : selectedRunId ?? "__ALL__";
    const bounds = leaflet.latLngBounds([]);
    const scope =
      targetKey === "__ALL__"
        ? markers
        : markers.filter((m) => m.runId === targetKey);

    for (const item of scope) {
      const prim = primaryRoadRoutes[item.runId];
      if (prim && prim.coordinates.length > 0) {
        for (const pt of prim.coordinates) bounds.extend(pt);
      }
      const sug = suggestedRoadRoutes[item.runId];
      if (targetKey !== "__ALL__" && sug && sug.coordinates.length > 0) {
        for (const pt of sug.coordinates) bounds.extend(pt);
      }
      const r = item.route;
      if (r) {
        if (isValidPoint(r.pickup)) bounds.extend([r.pickup.lat, r.pickup.lng]);
        if (isValidPoint(r.destination))
          bounds.extend([r.destination.lat, r.destination.lng]);
        if (targetKey !== "__ALL__" && isValidPoint(r.suggested_destination)) {
          bounds.extend([
            r.suggested_destination.lat,
            r.suggested_destination.lng,
          ]);
        }
      }
      if (item.currentLocation) {
        bounds.extend([
          item.currentLocation.latitude,
          item.currentLocation.longitude,
        ]);
      }
    }

    if (bounds.isValid()) {
      hasFittedInitiallyRef.current = true;
      lastFitSelectionRef.current = targetKey;
      lastFitHadRoadRef.current =
        targetKey !== "__ALL__" &&
        Boolean(primaryRoadRoutes[targetKey]?.isRoad);
      map.fitBounds(bounds, {
        padding: [64, 64],
        maxZoom: targetKey === "__ALL__" ? 12 : 14,
        animate,
        duration: 0.45,
      });
    }
  }

  // Camera discipline: fit bounds ONLY on initial load, selection change, or road-geometry upgrade.
  useEffect(() => {
    const map = mapRef.current;
    if (!leaflet || !map || markers.length === 0) return;

    const prevSelectedChanged = prevSelectedRunIdRef.current !== selectedRunId;
    if (prevSelectedChanged) {
      prevSelectedRunIdRef.current = selectedRunId;
      viewModeRef.current = "selected";
    }

    const targetKey =
      viewModeRef.current === "all" ? "__ALL__" : selectedRunId ?? "__ALL__";
    const selectionChanged = lastFitSelectionRef.current !== targetKey;
    const selectedRoadReady =
      targetKey !== "__ALL__" && Boolean(primaryRoadRoutes[targetKey]?.isRoad);
    const roadJustUpgraded =
      targetKey !== "__ALL__" &&
      selectedRoadReady &&
      !lastFitHadRoadRef.current;
    const isInitial = !hasFittedInitiallyRef.current;

    if (!selectionChanged && !isInitial && !roadJustUpgraded) return;

    const bounds = leaflet.latLngBounds([]);
    const scope =
      targetKey === "__ALL__"
        ? markers
        : markers.filter((m) => m.runId === targetKey);

    for (const item of scope) {
      const prim = primaryRoadRoutes[item.runId];
      if (prim && prim.coordinates.length > 0) {
        for (const pt of prim.coordinates) bounds.extend(pt);
      }
      const sug = suggestedRoadRoutes[item.runId];
      if (targetKey !== "__ALL__" && sug && sug.coordinates.length > 0) {
        for (const pt of sug.coordinates) bounds.extend(pt);
      }
      const r = item.route;
      if (r) {
        if (isValidPoint(r.pickup)) bounds.extend([r.pickup.lat, r.pickup.lng]);
        if (isValidPoint(r.destination))
          bounds.extend([r.destination.lat, r.destination.lng]);
        if (targetKey !== "__ALL__" && isValidPoint(r.suggested_destination)) {
          bounds.extend([
            r.suggested_destination.lat,
            r.suggested_destination.lng,
          ]);
        }
      }
      if (item.currentLocation) {
        bounds.extend([
          item.currentLocation.latitude,
          item.currentLocation.longitude,
        ]);
      }
    }

    if (bounds.isValid()) {
      hasFittedInitiallyRef.current = true;
      lastFitSelectionRef.current = targetKey;
      lastFitHadRoadRef.current = selectedRoadReady;
      map.fitBounds(bounds, {
        padding: [64, 64],
        maxZoom: targetKey === "__ALL__" ? 12 : 14,
        animate: !isInitial,
        duration: 0.45,
      });
    }
  }, [leaflet, markers, primaryRoadRoutes, selectedRunId, suggestedRoadRoutes]);

  const hasAnyPoint = markers.some(
    (m) =>
      m.currentLocation ||
      isValidPoint(m.route?.pickup) ||
      isValidPoint(m.route?.destination)
  );

  return (
    <div className="zt-map-frame">
      <div
        ref={containerRef}
        className="zt-map-canvas"
        role="region"
        aria-label="Interactive dark dispatch route map"
      />

      <div className="zt-map-controls" role="group" aria-label="Map view controls">
        {selectedRunId && (
          <button
            type="button"
            onClick={() => fitBoundsTo("selected", true)}
            title="Fit selected route"
          >
            <Crosshair className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Fit route</span>
          </button>
        )}
        <button
          type="button"
          onClick={() => fitBoundsTo("all", true)}
          title="Fit all routes"
        >
          <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Fit all</span>
        </button>
      </div>

      {!hasAnyPoint && (
        <div className="zt-map-overlay" role="status">
          No map coordinates available for this view yet.
        </div>
      )}
      {mapUnavailable && (
        <div className="zt-map-overlay" role="alert">
          Map tiles could not be reached. Check your connection and retry.
        </div>
      )}
    </div>
  );
}
