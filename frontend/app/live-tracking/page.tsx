"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  ExternalLink,
  GitBranch,
  LocateFixed,
  MapPin,
  Navigation,
  RefreshCw,
  Search,
  ShieldCheck,
  Snowflake,
  Truck,
  X,
} from "lucide-react";
import AppShell from "../components/AppShell";
import LiveTrackingMap, {
  type LiveTrackingMarker,
} from "../components/LiveTrackingMap";
import {
  type DispatchMatch,
  type DispatchRoute,
  type DispatchTrackingMember,
  fetchDispatchMatches,
  fetchDispatchRoute,
  fetchDispatchTrackingGroup,
  fetchMyRuns,
  fetchPublicDonation,
  fetchShelterNeeds,
  shareDispatchLocation,
  stopSharingDispatchLocation,
} from "../../lib/dispatch";
import {
  formatDuration,
  googleMapsDirectionsUrl,
  isValidPoint,
  type RoadRouteResult,
} from "../../lib/routing";

type Mode = "campaign" | "corridors";
type ListFilter = "ALL" | "PRIORITY" | "ALERTS";

interface UnifiedItem {
  id: string;
  title: string;
  subtitle: string;
  originLabel: string;
  originCity: string;
  destinationLabel: string;
  destinationCity: string;
  status: string;
  badgeText: string;
  badgeTone: "lime" | "pink" | "yellow" | "sky";
  quantity: number;
  unitLabel: string;
  vehicleLabel: string;
  distanceKm: number | null;
  minTempC: number | null;
  severity: string | null;
  route: DispatchRoute | null;
  currentLocation: { latitude: number; longitude: number } | null;
  locationUpdatedAt: string | null;
  updatedAt: string;
  isOwnRun: boolean;
  hasReroute: boolean;
  surplusQuantity: number;
  matchScore: number | null;
}

function formatClock(value: string | null | undefined): string {
  if (!value) return "--:--";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "--:--";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function timeAgoLabel(value: string | null | undefined): string {
  if (!value) return "No live GPS";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "No live GPS";
  const sec = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
  if (sec < 15) return "Live now";
  if (sec < 60) return `${sec}s ago`;
  return `${Math.round(sec / 60)}m ago`;
}

function buildPublicCorridorItems(
  matches: DispatchMatch[],
  needsById: Map<string, { lat: number | null; lng: number | null; city: string; shelter_name: string; min_temp_c: number; severity: string }>,
  donationsById: Map<string, { title: string; pickup_city: string; lat: number | null; lng: number | null }>
): UnifiedItem[] {
  // Prefer distinct shelter destinations so the map shows broad coverage cleanly.
  const seenShelters = new Set<string>();
  const picked: DispatchMatch[] = [];
  for (const m of matches) {
    if (seenShelters.has(m.shelter_need_id)) continue;
    seenShelters.add(m.shelter_need_id);
    picked.push(m);
    if (picked.length >= 10) break;
  }

  return picked.map((m) => {
    const need = needsById.get(m.shelter_need_id);
    const don = donationsById.get(m.donation_id);
    const sev = m.cold_wave_severity || need?.severity || "NORMAL";
    const temp = need?.min_temp_c ?? m.min_temp_c;
    const tone: UnifiedItem["badgeTone"] =
      sev === "CRITICAL" ? "pink" : sev === "HIGH" ? "yellow" : "lime";
    return {
      id: `${m.donation_id}__${m.shelter_need_id}`,
      title: m.shelter_name,
      subtitle: don?.title ?? m.donation_title,
      originLabel: don?.title ?? m.donation_title,
      originCity: don?.pickup_city ?? m.city,
      destinationLabel: m.shelter_name,
      destinationCity: m.city,
      status: sev,
      badgeText: `${sev} · ${temp.toFixed(1)}°C`,
      badgeTone: tone,
      quantity: m.recommended_quantity,
      unitLabel: "items",
      vehicleLabel: "CORRIDOR",
      distanceKm: m.distance_km,
      minTempC: temp,
      severity: sev,
      route: {
        run_id: `${m.donation_id}__${m.shelter_need_id}`,
        pickup: {
          label: don?.title ?? m.donation_title,
          city: don?.pickup_city ?? m.city,
          lat: don?.lat ?? null,
          lng: don?.lng ?? null,
        },
        destination: {
          label: m.shelter_name,
          city: m.city,
          lat: need?.lat ?? null,
          lng: need?.lng ?? null,
        },
        suggested_destination: null,
        previous_destination: null,
      },
      currentLocation: null,
      locationUpdatedAt: null,
      updatedAt: new Date().toISOString(),
      isOwnRun: false,
      hasReroute: false,
      surplusQuantity: 0,
      matchScore: m.match_score,
    };
  });
}

function buildCampaignItems(
  runs: DispatchTrackingMember[],
  routes: Record<string, DispatchRoute>,
  currentUserRunId: string | null,
  userLocation: { latitude: number; longitude: number } | null
): UnifiedItem[] {
  return runs.map((run) => {
    const isOwn = run.run_id === currentUserRunId;
    const isReroute = run.status === "REROUTE_NEEDED";
    const loc =
      isOwn && userLocation
        ? userLocation
        : run.location_latitude !== null && run.location_longitude !== null
          ? {
              latitude: run.location_latitude,
              longitude: run.location_longitude,
            }
          : null;
    const r = routes[run.run_id] ?? null;
    return {
      id: run.run_id,
      title: r?.destination.label ?? run.shelter_name,
      subtitle: `${isOwn ? "Your run" : "Campaign teammate"} · ${run.vehicle_type}`,
      originLabel: r?.pickup.label ?? "Collection hub",
      originCity: r?.pickup.city ?? "",
      destinationLabel: r?.destination.label ?? run.shelter_name,
      destinationCity: r?.destination.city ?? "",
      status: run.status,
      badgeText: isReroute ? "REROUTE NEEDED" : "IN TRANSIT",
      badgeTone: isReroute ? "yellow" : "sky",
      quantity: run.claimed_quantity,
      unitLabel: "blankets",
      vehicleLabel: run.vehicle_type,
      distanceKm: run.distance_km,
      minTempC: null,
      severity: isReroute ? "HIGH" : null,
      route: r,
      currentLocation: loc,
      locationUpdatedAt: isOwn && userLocation ? new Date().toISOString() : run.location_updated_at,
      updatedAt: run.updated_at,
      isOwnRun: isOwn,
      hasReroute: isReroute,
      surplusQuantity: run.surplus_quantity,
      matchScore: null,
    };
  });
}

export default function LiveTrackingPage() {
  const [mode, setMode] = useState<Mode>("corridors");
  const [items, setItems] = useState<UnifiedItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filter, setFilter] = useState<ListFilter>("ALL");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [liveConnected, setLiveConnected] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [signedIn, setSignedIn] = useState(false);

  const [currentUserRunId, setCurrentUserRunId] = useState<string | null>(null);
  const [userLocation, setUserLocation] = useState<{
    latitude: number;
    longitude: number;
  } | null>(null);
  const [locationSharing, setLocationSharing] = useState(false);
  const [roadRoutes, setRoadRoutes] = useState<Record<string, RoadRouteResult>>(
    {}
  );

  const inFlightRef = useRef(false);
  const watchIdRef = useRef<number | null>(null);
  const userLocationRef = useRef<{ latitude: number; longitude: number } | null>(null);
  const lastLocationSentAtRef = useRef(0);
  const hasLoadedRef = useRef(false);

  const loadCorridors = useCallback(async () => {
    const [matches, needs] = await Promise.all([
      fetchDispatchMatches({ limit: 40 }),
      fetchShelterNeeds({ status: "OPEN", limit: 50 }),
    ]);
    const needsById = new Map(needs.map((n) => [n.need_id, n]));
    const uniqueDonationIds = Array.from(
      new Set(matches.slice(0, 20).map((m) => m.donation_id))
    ).slice(0, 10);
    const donationResults = await Promise.allSettled(
      uniqueDonationIds.map((id) => fetchPublicDonation(id))
    );
    const donationsById = new Map<
      string,
      { title: string; pickup_city: string; lat: number | null; lng: number | null }
    >();
    for (const res of donationResults) {
      if (res.status === "fulfilled") {
        donationsById.set(res.value.donation_id, res.value);
      }
    }
    const corridorItems = buildPublicCorridorItems(
      matches,
      needsById,
      donationsById
    );
    setMode("corridors");
    setItems(corridorItems);
    setCurrentUserRunId(null);
    userLocationRef.current = null;
    setUserLocation(null);
    setLocationSharing(false);
    setSelectedId((prev) =>
      corridorItems.some((it) => it.id === prev)
        ? prev
        : (corridorItems[0]?.id ?? null)
    );
    setLastUpdated(new Date());
    setLiveConnected(true);
  }, []);

  const loadData = useCallback(
    async (isBackground = false) => {
      if (inFlightRef.current) return;
      inFlightRef.current = true;
      if (!hasLoadedRef.current) setLoading(true);
      else if (!isBackground) setRefreshing(true);
      setError("");

      try {
        const token =
          typeof window !== "undefined"
            ? localStorage.getItem("blanket-run-token")
            : null;
        setSignedIn(Boolean(token));

        if (token) {
          try {
            const myRuns = await fetchMyRuns();
            const ownActiveRuns = myRuns.filter(
              (run) =>
                run.status === "IN_TRANSIT" || run.status === "REROUTE_NEEDED"
            );
            const trackingRunParam =
              typeof window !== "undefined"
                ? new URLSearchParams(window.location.search).get("run")
                : null;
            const anchorRun =
              ownActiveRuns.find((run) => run.run_id === trackingRunParam) ??
              ownActiveRuns[0];

            if (anchorRun) {
              const groupRuns = await fetchDispatchTrackingGroup(
                anchorRun.run_id
              );
              const routeEntries = await Promise.all(
                groupRuns.map(
                  async (run) =>
                    [run.run_id, await fetchDispatchRoute(run.run_id)] as const
                )
              );
              const routeMap = Object.fromEntries(routeEntries);
              const ownMember = groupRuns.find(
                (r) => r.run_id === anchorRun.run_id
              );
              const sharedFromServer =
                ownMember &&
                ownMember.location_latitude !== null &&
                ownMember.location_longitude !== null &&
                ownMember.location_updated_at
                  ? {
                      latitude: ownMember.location_latitude,
                      longitude: ownMember.location_longitude,
                    }
                  : null;
              const activeOwnLocation =
                watchIdRef.current !== null && userLocationRef.current
                  ? userLocationRef.current
                  : sharedFromServer;
              userLocationRef.current = activeOwnLocation;
              setUserLocation(activeOwnLocation);
              setLocationSharing(
                watchIdRef.current !== null ||
                  Boolean(ownMember?.location_updated_at)
              );
              setCurrentUserRunId(anchorRun.run_id);
              const campaignItems = buildCampaignItems(
                groupRuns,
                routeMap,
                anchorRun.run_id,
                activeOwnLocation
              );
              setMode("campaign");
              setItems(campaignItems);
              setSelectedId((prev) =>
                campaignItems.some((it) => it.id === prev)
                  ? prev
                  : anchorRun.run_id
              );
              setLastUpdated(new Date());
              setLiveConnected(true);
              return;
            }
          } catch {
            // Token expired or campaign unavailable — gracefully fall back to public corridors.
          }
        }

        await loadCorridors();
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Live tracking data could not be loaded."
        );
        setLiveConnected(false);
      } finally {
        hasLoadedRef.current = true;
        inFlightRef.current = false;
        setLoading(false);
        setRefreshing(false);
      }
    },
    [loadCorridors]
  );

  useEffect(() => {
    const initialTimer = window.setTimeout(() => void loadData(false), 0);
    const interval = window.setInterval(() => void loadData(true), 15_000);
    return () => {
      window.clearTimeout(initialTimer);
      window.clearInterval(interval);
    };
  }, [loadData]);

  useEffect(
    () => () => {
      if (watchIdRef.current !== null) {
        navigator.geolocation.clearWatch(watchIdRef.current);
      }
    },
    []
  );

  function startSharingLocation() {
    if (!currentUserRunId) return;
    if (!navigator.geolocation) {
      setError("Device location is not supported in this browser.");
      return;
    }
    setError("");
    setLocationSharing(true);
    lastLocationSentAtRef.current = 0;

    watchIdRef.current = navigator.geolocation.watchPosition(
      (position) => {
        const nextLoc = {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        };
        userLocationRef.current = nextLoc;
        setUserLocation(nextLoc);
        setItems((prev) =>
          prev.map((it) =>
            it.id === currentUserRunId
              ? {
                  ...it,
                  currentLocation: nextLoc,
                  locationUpdatedAt: new Date().toISOString(),
                }
              : it
          )
        );
        const now = Date.now();
        if (now - lastLocationSentAtRef.current < 10_000) return;
        lastLocationSentAtRef.current = now;
        void shareDispatchLocation(currentUserRunId, nextLoc).catch(
          (err: unknown) => {
            setError(
              err instanceof Error
                ? err.message
                : "Could not publish your live location."
            );
            setLocationSharing(false);
            if (watchIdRef.current !== null) {
              navigator.geolocation.clearWatch(watchIdRef.current);
              watchIdRef.current = null;
            }
          }
        );
      },
      (geoError) => {
        setError(
          geoError.code === geoError.PERMISSION_DENIED
            ? "Location permission denied. Allow browser location access to share live GPS."
            : "Current GPS position is unavailable."
        );
        setLocationSharing(false);
        if (watchIdRef.current !== null) {
          navigator.geolocation.clearWatch(watchIdRef.current);
          watchIdRef.current = null;
        }
      },
      { enableHighAccuracy: false, maximumAge: 10_000 }
    );
  }

  async function stopSharingLocation() {
    if (watchIdRef.current !== null) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    if (!currentUserRunId) return;
    try {
      await stopSharingDispatchLocation(currentUserRunId);
      setLocationSharing(false);
      userLocationRef.current = null;
      setUserLocation(null);
      setItems((prev) =>
        prev.map((it) =>
          it.id === currentUserRunId
            ? { ...it, currentLocation: null, locationUpdatedAt: null }
            : it
        )
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not stop sharing your location."
      );
    }
  }

  const handleRoadRoutes = useCallback(
    (resolved: Record<string, RoadRouteResult>) => {
      setRoadRoutes((prev) => ({ ...prev, ...resolved }));
    },
    []
  );

  const filteredItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((item) => {
      const filterOk =
        filter === "ALL" ||
        (mode === "campaign"
          ? filter === "PRIORITY"
            ? item.status === "IN_TRANSIT"
            : item.hasReroute
          : filter === "PRIORITY"
            ? item.severity === "CRITICAL"
            : item.severity === "HIGH" || item.severity === "CRITICAL");
      const searchOk =
        !q ||
        `${item.title} ${item.subtitle} ${item.originLabel} ${item.destinationCity} ${item.badgeText}`
          .toLowerCase()
          .includes(q);
      return filterOk && searchOk;
    });
  }, [filter, items, mode, search]);

  const mapMarkers: LiveTrackingMarker[] = useMemo(
    () =>
      filteredItems.map((it) => ({
        runId: it.id,
        route: it.route,
        status: it.status,
        severity: it.severity,
        minTempC: it.minTempC,
        claimedQuantity: it.quantity,
        currentLocation: it.currentLocation,
        locationUpdatedAt: it.locationUpdatedAt,
      })),
    [filteredItems]
  );

  const selectedItem =
    items.find((it) => it.id === selectedId) ?? filteredItems[0] ?? null;
  const selectedRoad = selectedItem ? roadRoutes[selectedItem.id] : undefined;
  const mapsUrl = googleMapsDirectionsUrl(
    isValidPoint(selectedItem?.route?.pickup)
      ? selectedItem.route.pickup
      : null,
    isValidPoint(selectedItem?.route?.destination)
      ? selectedItem.route.destination
      : null
  );

  const stats = useMemo(() => {
    if (mode === "campaign") {
      return [
        { label: "Active runs", value: items.length },
        {
          label: "Live GPS",
          value: items.filter((i) => i.currentLocation !== null).length,
        },
        {
          label: "Blankets",
          value: items.reduce((s, i) => s + i.quantity, 0),
        },
        {
          label: "Reroutes",
          value: items.filter((i) => i.hasReroute).length,
        },
      ];
    }
    return [
      { label: "Corridors", value: items.length },
      {
        label: "Critical",
        value: items.filter((i) => i.severity === "CRITICAL").length,
      },
      {
        label: "Units queued",
        value: items.reduce((s, i) => s + i.quantity, 0),
      },
      {
        label: "Cities",
        value: new Set(items.map((i) => i.destinationCity.toLowerCase())).size,
      },
    ];
  }, [items, mode]);

  const countPriority = items.filter((i) =>
    mode === "campaign" ? i.status === "IN_TRANSIT" : i.severity === "CRITICAL"
  ).length;
  const countAlerts = items.filter((i) =>
    mode === "campaign"
      ? i.hasReroute
      : i.severity === "HIGH" || i.severity === "CRITICAL"
  ).length;

  return (
    <AppShell wideContent>
      <div className="zt-shell">
        {/* Top Command Bar — docked cleanly above workspace, zero overlap */}
        <header className="zt-topbar">
          <div className="zt-topbar-left">
            <span
              className={`zt-mode-pill ${mode === "campaign" ? "is-campaign" : "is-corridors"}`}
            >
              <i aria-hidden="true" />
              {mode === "campaign" ? "LIVE CAMPAIGN" : "PUBLIC CORRIDORS"}
            </span>
            <label className="zt-search">
              <Search className="h-4 w-4 shrink-0" aria-hidden="true" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search shelters, hubs, cities..."
                aria-label="Search routes and shelters"
              />
            </label>
          </div>

          <div className="zt-stats" aria-label="Tracking summary">
            {stats.map((st) => (
              <div key={st.label} className="zt-stat">
                <strong>{st.value}</strong>
                <span>{st.label}</span>
              </div>
            ))}
          </div>

          <div className="zt-topbar-right">
            <div className="zt-sync-meta">
              <span className={liveConnected ? "is-live" : ""}>
                {liveConnected ? "Synced" : "Offline"}
              </span>
              <small>
                {lastUpdated
                  ? `${formatClock(lastUpdated.toISOString())} · 15s`
                  : "Loading..."}
              </small>
            </div>
            <button
              type="button"
              className="zt-icon-btn"
              onClick={() => void loadData(false)}
              disabled={refreshing || loading}
              aria-label="Refresh tracking data"
              title="Refresh now"
            >
              <RefreshCw
                className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
            </button>
            {mode === "campaign" && currentUserRunId ? (
              <button
                type="button"
                className={`zt-cta-btn ${locationSharing ? "is-active" : ""}`}
                onClick={() =>
                  void (locationSharing
                    ? stopSharingLocation()
                    : startSharingLocation())
                }
              >
                <LocateFixed className="h-4 w-4" aria-hidden="true" />
                <span>{locationSharing ? "Stop GPS" : "Share GPS"}</span>
              </button>
            ) : (
              <Link href={signedIn ? "/dispatch" : "/login"} className="zt-cta-btn">
                <Navigation className="h-4 w-4" aria-hidden="true" />
                <span>{signedIn ? "Claim a run" : "Sign in for GPS"}</span>
              </Link>
            )}
          </div>
        </header>

        {error && (
          <div className="zt-banner zt-banner--error" role="alert">
            <span>{error}</span>
            <button type="button" onClick={() => void loadData(false)}>
              Retry
            </button>
          </div>
        )}

        {/* Docked 3-Column Command Cockpit */}
        <div
          className={`zt-workspace${selectedItem ? " has-inspector" : ""}`}
        >
          {/* Left Route / Fleet Rail */}
          <aside className="zt-rail" aria-label="Tracked routes">
            <div className="zt-rail-head">
              <div>
                <p>
                  {mode === "campaign" ? "Campaign Fleet" : "Relief Corridors"}
                </p>
                <small>
                  {loading
                    ? "Loading routes..."
                    : mode === "campaign"
                      ? `${items.length} active ${items.length === 1 ? "run" : "runs"}`
                      : "OSRM road-routed hubs to shelters"}
                </small>
              </div>
            </div>

            <div className="zt-filters" role="group" aria-label="Filter routes">
              <button
                type="button"
                className={filter === "ALL" ? "is-active" : ""}
                aria-pressed={filter === "ALL"}
                onClick={() => setFilter("ALL")}
              >
                All <span>{items.length}</span>
              </button>
              <button
                type="button"
                className={filter === "PRIORITY" ? "is-active" : ""}
                aria-pressed={filter === "PRIORITY"}
                onClick={() => setFilter("PRIORITY")}
              >
                {mode === "campaign" ? "Transit" : "Critical"}{" "}
                <span>{countPriority}</span>
              </button>
              <button
                type="button"
                className={filter === "ALERTS" ? "is-active" : ""}
                aria-pressed={filter === "ALERTS"}
                onClick={() => setFilter("ALERTS")}
              >
                {mode === "campaign" ? "Reroute" : "Urgent"}{" "}
                <span>{countAlerts}</span>
              </button>
            </div>

            <div className="zt-list">
              {loading && (
                <div className="zt-empty-rail" role="status">
                  Loading live corridors...
                </div>
              )}
              {!loading && filteredItems.length === 0 && (
                <div className="zt-empty-rail" role="status">
                  No routes match your filter.
                </div>
              )}
              {!loading &&
                filteredItems.map((item) => {
                  const active = selectedItem?.id === item.id;
                  const road = roadRoutes[item.id];
                  const dist = road?.distanceKm ?? item.distanceKm;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedId(item.id)}
                      className={`zt-card${active ? " is-selected" : ""}`}
                    >
                      <div className="zt-card-top">
                        <span className={`zt-chip zt-chip--${item.badgeTone}`}>
                          {item.badgeText}
                        </span>
                        <span className="zt-card-metric">
                          {dist !== null ? `${dist} km` : "--"}
                        </span>
                      </div>
                      <strong className="zt-card-title">{item.title}</strong>
                      <span className="zt-card-sub">
                        {item.originLabel}
                      </span>
                      <div className="zt-card-foot">
                        <span>
                          {item.quantity} {item.unitLabel}
                        </span>
                        <span>
                          {mode === "campaign"
                            ? timeAgoLabel(item.locationUpdatedAt)
                            : road
                              ? formatDuration(road.durationMin)
                              : item.destinationCity}
                        </span>
                      </div>
                    </button>
                  );
                })}
            </div>
          </aside>

          {/* Center Dark Map Canvas */}
          <main className="zt-map-stage">
            <LiveTrackingMap
              markers={mapMarkers}
              selectedRunId={selectedItem?.id ?? null}
              onSelectRun={(id) => setSelectedId(id)}
              onRoadRoutes={handleRoadRoutes}
            />

            <div className="zt-legend" aria-label="Map legend">
              <span>
                <i className="zt-dot zt-dot--route" />
                Active route
              </span>
              <span>
                <i className="zt-dot zt-dot--pickup" />
                Hub
              </span>
              <span>
                <i className="zt-dot zt-dot--shelter" />
                Shelter
              </span>
              {mode === "campaign" ? (
                <>
                  <span>
                    <i className="zt-dot zt-dot--gps" />
                    Live GPS
                  </span>
                  <span>
                    <i className="zt-dot zt-dot--reroute" />
                    Reroute
                  </span>
                </>
              ) : (
                <span>
                  <i className="zt-dot zt-dot--critical" />
                  Critical
                </span>
              )}
            </div>
          </main>

          {/* Right Inspector Drawer */}
          {selectedItem && (
            <aside className="zt-inspector" aria-label="Selected route details">
              <div className="zt-inspector-head">
                <div className="min-w-0">
                  <span
                    className={`zt-chip zt-chip--${selectedItem.badgeTone}`}
                  >
                    {selectedItem.badgeText}
                  </span>
                  <h2>{selectedItem.title}</h2>
                </div>
                <button
                  type="button"
                  className="zt-icon-btn"
                  onClick={() => setSelectedId(null)}
                  aria-label="Close details panel"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>

              <div className="zt-privacy-box">
                <ShieldCheck className="h-4 w-4 shrink-0 text-[var(--lime)]" />
                <p>
                  {mode === "campaign"
                    ? selectedItem.isOwnRun && userLocation
                      ? `Your live GPS is active (${userLocation.latitude.toFixed(4)}, ${userLocation.longitude.toFixed(4)}). Only opted-in campaign volunteers share coordinates.`
                      : "Only opted-in campaign volunteers share live GPS coordinates."
                    : "Public corridor preview: real hub-to-shelter road routes with zero personal GPS shared."}
                </p>
              </div>

              <div className="zt-metrics-grid">
                <div className="zt-metric-tile">
                  <small>
                    {selectedRoad?.isRoad ? "Road dist." : "Est. dist."}
                  </small>
                  <strong>
                    {selectedRoad
                      ? `${selectedRoad.distanceKm} km`
                      : selectedItem.distanceKm !== null
                        ? `${selectedItem.distanceKm} km`
                        : "--"}
                  </strong>
                </div>
                <div className="zt-metric-tile">
                  <small>Drive ETA</small>
                  <strong>
                    {selectedRoad
                      ? formatDuration(selectedRoad.durationMin)
                      : "--"}
                  </strong>
                </div>
                <div className="zt-metric-tile">
                  <small>{mode === "campaign" ? "Cargo" : "Suggested"}</small>
                  <strong>{selectedItem.quantity}</strong>
                </div>
                <div className="zt-metric-tile">
                  <small>
                    {mode === "campaign" ? "Vehicle" : "Overnight low"}
                  </small>
                  <strong>
                    {mode === "campaign" ? (
                      selectedItem.vehicleLabel
                    ) : selectedItem.minTempC !== null ? (
                      <span className="inline-flex items-center gap-1">
                        <Snowflake className="h-3.5 w-3.5 text-[var(--sky)]" />
                        {selectedItem.minTempC.toFixed(1)}°C
                      </span>
                    ) : (
                      "--"
                    )}
                  </strong>
                </div>
              </div>

              <div className="zt-timeline">
                <p className="zt-section-label">Route Stops</p>
                <ol>
                  <li className="is-done">
                    <span className="zt-node" />
                    <div>
                      <strong>{selectedItem.originLabel}</strong>
                      <small>
                        Collection hub
                        {selectedItem.originCity
                          ? ` · ${selectedItem.originCity}`
                          : ""}
                      </small>
                    </div>
                  </li>
                  {selectedItem.route?.previous_destination && (
                    <li className="is-muted">
                      <span className="zt-node" />
                      <div>
                        <strong>
                          {selectedItem.route.previous_destination.label}
                        </strong>
                        <small>Previous destination</small>
                      </div>
                    </li>
                  )}
                  <li className="is-active">
                    <span className="zt-node" />
                    <div>
                      <strong>{selectedItem.destinationLabel}</strong>
                      <small>
                        {selectedItem.hasReroute
                          ? `${selectedItem.surplusQuantity} surplus flagged`
                          : "Target shelter"}
                        {selectedItem.destinationCity
                          ? ` · ${selectedItem.destinationCity}`
                          : ""}
                      </small>
                    </div>
                  </li>
                  {selectedItem.route?.suggested_destination && (
                    <li className="is-reroute">
                      <span className="zt-node" />
                      <div>
                        <strong>
                          {selectedItem.route.suggested_destination.label}
                        </strong>
                        <small>Suggested reroute shelter</small>
                      </div>
                    </li>
                  )}
                </ol>
              </div>

              <div className="zt-actions">
                {selectedItem.hasReroute && (
                  <Link
                    href={`/mid-route?run=${encodeURIComponent(selectedItem.id)}`}
                    className="btn-primary w-full justify-center text-sm"
                  >
                    <GitBranch className="h-4 w-4" aria-hidden="true" />
                    Review mid-route reroute
                  </Link>
                )}
                {mode === "corridors" && (
                  <Link
                    href="/dispatch"
                    className="btn-primary w-full justify-center text-sm"
                  >
                    <Truck className="h-4 w-4" aria-hidden="true" />
                    Claim on dispatch board
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                )}
                {mapsUrl && (
                  <a
                    href={mapsUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="btn-secondary w-full justify-center text-sm"
                  >
                    <MapPin className="h-4 w-4" aria-hidden="true" />
                    Open in Google Maps
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                  </a>
                )}
                {mode === "campaign" && !selectedItem.hasReroute && (
                  <Link
                    href="/dispatch"
                    className="btn-secondary w-full justify-center text-sm"
                  >
                    Manage run on dispatch
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                )}
              </div>
            </aside>
          )}
        </div>
      </div>
    </AppShell>
  );
}
