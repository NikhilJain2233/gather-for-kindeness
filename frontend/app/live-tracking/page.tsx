"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Clock3,
  LocateFixed,
  MapPin,
  Package,
  Phone,
  Search,
  Truck,
  X,
} from "lucide-react";
import AppShell from "../components/AppShell";
import LiveTrackingMap, { LiveTrackingMarker } from "../components/LiveTrackingMap";
import { apiFetch } from "../../lib/api";
import {
  DispatchTrackingMember,
  DispatchRoute,
  fetchDispatchRoute,
  fetchDispatchTrackingGroup,
  fetchMyRuns,
  fetchShelterNeeds,
  shareDispatchLocation,
  stopSharingDispatchLocation,
  ShelterNeed,
} from "../../lib/dispatch";

type FleetFilter = "ALL" | "MOVING" | "DELAYED";

function statusLabel(status: string) {
  return status.replaceAll("_", " ");
}

function isMoving(status: string) {
  return status === "IN_TRANSIT" || status === "REROUTE_NEEDED";
}

function formatTimestamp(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Time unavailable";
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export default function LiveTrackingPage() {
  const [runs, setRuns] = useState<DispatchTrackingMember[]>([]);
  const [needs, setNeeds] = useState<ShelterNeed[]>([]);
  const [routes, setRoutes] = useState<Record<string, DispatchRoute>>({});
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [filter, setFilter] = useState<FleetFilter>("ALL");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [liveConnected, setLiveConnected] = useState(true);
  const [userLocation, setUserLocation] = useState<{ latitude: number; longitude: number } | null>(null);
  const [profileName, setProfileName] = useState("");
  const [currentUserRunId, setCurrentUserRunId] = useState<string | null>(null);
  const [locationSharing, setLocationSharing] = useState(false);
  const watchIdRef = useRef<number | null>(null);
  const lastLocationSentAtRef = useRef(0);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const myRuns = await fetchMyRuns();
      const ownActiveRuns = myRuns.filter(
        (run) => run.status === "IN_TRANSIT" || run.status === "REROUTE_NEEDED"
      );
      const trackingRunId = new URLSearchParams(window.location.search).get("run");
      const anchorRun = ownActiveRuns.find((run) => run.run_id === trackingRunId) ?? ownActiveRuns[0];
      if (!anchorRun) {
        setRuns([]);
        setRoutes({});
        setCurrentUserRunId(null);
        setUserLocation(null);
        return;
      }

      const [groupResult, needResult] = await Promise.allSettled([
        fetchDispatchTrackingGroup(anchorRun.run_id),
        fetchShelterNeeds({ status: "OPEN", limit: 50 }),
      ]);
      if (groupResult.status !== "fulfilled") throw groupResult.reason;
      const nextRuns: DispatchTrackingMember[] = groupResult.value;
      setRuns(nextRuns);
      setNeeds(needResult.status === "fulfilled" ? needResult.value : []);
      setCurrentUserRunId(anchorRun.run_id);
      setSelectedRunId((current) =>
        nextRuns.some((run) => run.run_id === current) ? current : anchorRun.run_id
      );
      const currentMember = nextRuns.find((run) => run.run_id === anchorRun.run_id);
      setUserLocation(
        currentMember &&
          currentMember.location_latitude !== null &&
          currentMember.location_longitude !== null
          ? {
              latitude: currentMember.location_latitude,
              longitude: currentMember.location_longitude,
            }
          : null
      );

      const routeEntries = await Promise.allSettled(
        nextRuns.map(async (run) => [run.run_id, await fetchDispatchRoute(run.run_id)] as const)
      );
      const nextRoutes: Record<string, DispatchRoute> = {};
      for (const entry of routeEntries) {
        if (entry.status === "fulfilled") nextRoutes[entry.value[0]] = entry.value[1];
      }
      setRoutes(nextRoutes);
      setLastUpdated(new Date());
      setLiveConnected(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Live tracking data could not be loaded.");
      setLiveConnected(false);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Initial campaign data is fetched after the client mounts.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadData();
    const interval = window.setInterval(() => void loadData(), 15_000);
    apiFetch("/v1/users/me")
      .then((response) => (response.ok ? response.json() : null))
      .then((body) => {
        if (body?.data?.full_name) setProfileName(body.data.full_name);
      })
      .catch(() => {});
    return () => window.clearInterval(interval);
  }, [loadData]);

  function startSharingLocation() {
    if (!currentUserRunId) {
      setError("An active delivery run is required before sharing location.");
      return;
    }
    if (!navigator.geolocation) {
      setError("Device location is not supported by this browser.");
      return;
    }
    setError("");
    setLocationSharing(true);
    lastLocationSentAtRef.current = 0;
    watchIdRef.current = navigator.geolocation.watchPosition(
      (position) => {
        const location = {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        };
        setUserLocation(location);
        const now = Date.now();
        if (now - lastLocationSentAtRef.current < 10_000) return;
        lastLocationSentAtRef.current = now;
        void shareDispatchLocation(currentUserRunId, location).catch((err: unknown) => {
          setError(err instanceof Error ? err.message : "Your location could not be shared.");
          setLocationSharing(false);
          if (watchIdRef.current !== null) {
            navigator.geolocation.clearWatch(watchIdRef.current);
            watchIdRef.current = null;
          }
        });
      },
      (geoError) => {
        setError(
          geoError.code === geoError.PERMISSION_DENIED
            ? "Location permission was denied. Allow it in your browser settings to share your live location."
            : "Your live location is currently unavailable."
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
    setLocationSharing(false);
    setUserLocation(null);
    if (currentUserRunId) {
      try {
        await stopSharingDispatchLocation(currentUserRunId);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Your shared location could not be removed.");
      }
    }
  }

  useEffect(() => () => {
    if (watchIdRef.current !== null) navigator.geolocation.clearWatch(watchIdRef.current);
  }, []);

  const filteredRuns = useMemo(() => {
    const query = search.trim().toLowerCase();
    return runs.filter((run) => {
      const filterMatch =
        filter === "ALL" ||
        (filter === "MOVING" && isMoving(run.status)) ||
        (filter === "DELAYED" && run.status === "REROUTE_NEEDED");
      const searchMatch =
        !query ||
        `${run.run_id} ${run.shelter_name} ${run.vehicle_type} ${run.status}`
          .toLowerCase()
          .includes(query);
      return filterMatch && searchMatch;
    });
  }, [runs, filter, search]);

  const activeRuns = runs;
  const delayedRuns = runs.filter((run) => run.status === "REROUTE_NEEDED");
  const sharedLocations = runs.filter(
    (run) => run.location_latitude !== null && run.location_longitude !== null
  ).length;
  const goodsInTransit = runs.reduce((sum, run) => sum + run.claimed_quantity, 0);
  const selectedRun = runs.find((run) => run.run_id === selectedRunId) ?? null;
  const selectedRoute = selectedRun ? routes[selectedRun.run_id] ?? null : null;

  const mapMarkers: LiveTrackingMarker[] = runs
    .map((run) => ({
      runId: run.run_id,
      route: routes[run.run_id] ?? null,
      status: run.status,
      currentLocation: run.run_id === currentUserRunId && userLocation
        ? userLocation
        : run.location_latitude !== null && run.location_longitude !== null
          ? { latitude: run.location_latitude, longitude: run.location_longitude }
          : null,
    }));

  if (!loading && activeRuns.length === 0 && !error) {
    return (
      <AppShell onSearch={setSearch}>
        <div className="live-tracking-shell grid place-items-center p-6">
          <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-lg">
            <div className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-[var(--normal-fill)] text-[var(--lime)]">
              <Truck className="h-6 w-6" />
            </div>
            <h1 className="mt-4 text-xl font-extrabold">No active campaign</h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              Live tracking starts after you verify pickup for a claimed run. Complete an active campaign to enable tracking.
            </p>
            <Link href="/dispatch" className="btn-primary mt-5">
              Open Missions &amp; Dispatch
            </Link>
          </div>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell onSearch={setSearch}>
      <div className="live-tracking-shell">
        <section className="live-statbar" aria-label="Operational statistics">
          <label className="live-search">
            <Search className="h-4 w-4" aria-hidden="true" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search runs, shelters, parcel IDs"
              aria-label="Search live tracking"
            />
          </label>
          <div className="live-stats">
            <div><strong>{activeRuns.length}</strong><span>Active runs</span></div>
            <div><strong>{sharedLocations}</strong><span>Sharing location</span></div>
            <div><strong>{goodsInTransit}</strong><span>Goods in transit</span></div>
            <div><strong>{delayedRuns.length}</strong><span>Route alerts</span></div>
          </div>
          <div className="live-status">
            <span className={liveConnected ? "is-live" : ""}>{liveConnected ? "Live" : "Offline"}</span>
            <small>{lastUpdated ? `Updated ${formatTimestamp(lastUpdated.toISOString())}` : "Updating..."}</small>
            <button
              type="button"
              onClick={() => void (locationSharing ? stopSharingLocation() : startSharingLocation())}
              aria-label={locationSharing ? "Stop sharing my live location" : "Start sharing my live location"}
              title={locationSharing ? "Stop sharing location" : "Share my location"}
            >
              <LocateFixed className="h-4 w-4" />
              <span>{locationSharing ? "Sharing" : "Share"}</span>
            </button>
          </div>
        </section>

        {error && (
          <div className="live-error" role="alert">
            {error}
          </div>
        )}
        <p className="sr-only" aria-live="polite">
          {locationSharing ? "Your live location is being shared with opted-in volunteers on this campaign." : "Your live location is not being shared."}
        </p>
        <p className="live-map-note absolute left-5 top-[92px] z-20 rounded-lg px-3 py-2 text-[11px] shadow">
          Location sharing is optional. Only volunteers on this same donation and shelter campaign can view opted-in locations.
        </p>

        <div className="live-workspace">
          <aside className="live-fleet" aria-label="Volunteer fleet">
            <div className="live-fleet-heading">
              <div>
                <p>Volunteer Fleet</p>
                <strong>{loading ? "Loading" : `${runs.length} runs`}</strong>
              </div>
              <button type="button" onClick={() => void loadData()} aria-label="Refresh fleet">
                <Clock3 className="h-4 w-4" />
              </button>
            </div>
            <div className="live-filters" role="group" aria-label="Fleet status filter">
              {(["ALL", "MOVING", "DELAYED"] as FleetFilter[]).map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={filter === value}
                  className={filter === value ? "is-active" : ""}
                  onClick={() => setFilter(value)}
                >
                  {value === "ALL" ? "All" : value.charAt(0) + value.slice(1).toLowerCase()}
                  <span>
                    {value === "ALL"
                      ? runs.length
                      : value === "MOVING"
                        ? runs.filter((run) => isMoving(run.status)).length
                          : delayedRuns.length}
                  </span>
                </button>
              ))}
            </div>
            <div className="live-fleet-list">
              {!loading && filteredRuns.length === 0 && (
                <div className="live-empty">
                  <Package className="h-5 w-5" />
                  <p>No dispatch runs match this view.</p>
                </div>
              )}
              {filteredRuns.map((run) => {
                const moving = isMoving(run.status);
                const progress =
                  run.status === "REROUTE_NEEDED" ? 75 : 65;
                return (
                  <button
                    key={run.run_id}
                    type="button"
                    className={`live-fleet-card ${selectedRunId === run.run_id ? "is-selected" : ""}`}
                    onClick={() => setSelectedRunId(run.run_id)}
                  >
                    <span className={`live-avatar ${moving ? "is-moving" : ""}`}>
                      {(profileName || "BR").split(" ").map((part) => part[0]).join("").slice(0, 2).toUpperCase()}
                    </span>
                    <span className="live-fleet-card-body">
                      <span className="live-fleet-card-title">
                        <strong>RUN-{run.run_id.slice(0, 4).toUpperCase()}</strong>
                        <time>{formatTimestamp(run.updated_at)}</time>
                      </span>
                      <span className="live-fleet-card-subtitle">
                        {run.run_id === currentUserRunId
                          ? `${profileName || "You"} · Your run`
                          : "Campaign volunteer"}
                      </span>
                      <span className="live-progress">
                        <span style={{ width: `${progress}%` }} />
                      </span>
                      <span className="live-fleet-card-meta">
                        <span>{statusLabel(run.status)}</span>
                        <span>{run.claimed_quantity} parcels</span>
                      </span>
                    </span>
                    <Truck className="live-card-icon" />
                  </button>
                );
              })}
            </div>
          </aside>

          <main className="live-map">
            <LiveTrackingMap
              markers={mapMarkers}
              needs={needs}
              selectedRunId={selectedRunId}
              onSelectRun={setSelectedRunId}
            />
            <div className="live-map-legend" aria-label="Map legend">
              <span><i className="legend-volunteer" />Volunteer</span>
              <span><i className="legend-pickup" />Collection</span>
              <span><i className="legend-shelter" />Shelter</span>
            </div>
          </main>

          {selectedRun && (
            <aside className="live-detail" aria-label="Selected run details">
              <div className="live-detail-header">
                <div>
                  <p>RUN-{selectedRun.run_id.slice(0, 4).toUpperCase()}</p>
                  <strong>{statusLabel(selectedRun.status)}</strong>
                </div>
                <button type="button" onClick={() => setSelectedRunId(null)} aria-label="Close run details">
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="live-detail-profile">
                <span>{selectedRun.run_id === currentUserRunId ? "YOU" : "BR"}</span>
                <div>
                  <strong>{selectedRun.run_id === currentUserRunId ? profileName || "You" : "Campaign volunteer"}</strong>
                  <small>Updated {formatTimestamp(selectedRun.updated_at)}</small>
                </div>
                <Phone className="h-4 w-4" aria-hidden="true" />
              </div>

              <div className="live-next-stop">
                <div>
                  <span>Next destination</span>
                  {selectedRun.status === "REROUTE_NEEDED" && <b>Reroute</b>}
                </div>
                <strong>{selectedRoute?.destination.label ?? selectedRun.shelter_name}</strong>
                <p>
                  <MapPin className="h-3.5 w-3.5" />
                  {selectedRoute?.destination.city ?? "Address unavailable"}
                </p>
                <div className="live-next-metrics">
                  <span><small>Parcel count</small><strong>{selectedRun.claimed_quantity}</strong></span>
                  <span><small>Vehicle</small><strong>{selectedRun.vehicle_type}</strong></span>
                  <span><small>Distance</small><strong>{selectedRun.distance_km !== null ? `${selectedRun.distance_km} km` : "Unavailable"}</strong></span>
                </div>
              </div>

              <div className="live-stops">
                <div className="live-stops-heading">
                  <strong>Stops</strong>
                  <span>{selectedRun.status === "DELIVERED" ? "Complete" : "Active route"}</span>
                </div>
                {selectedRoute && (
                  <ol>
                    <li className="is-complete">
                      <i />
                      <div>
                        <strong>{selectedRoute.pickup.label}</strong>
                        <small>Collection point</small>
                      </div>
                      <time>{formatTimestamp(selectedRun.created_at)}</time>
                    </li>
                    {selectedRoute.previous_destination && (
                      <li className="is-complete">
                        <i />
                        <div>
                          <strong>{selectedRoute.previous_destination.label}</strong>
                          <small>Previous destination</small>
                        </div>
                      </li>
                    )}
                    <li className={selectedRun.status === "DELIVERED" ? "is-complete" : "is-current"}>
                      <i />
                      <div>
                        <strong>{selectedRoute.destination.label}</strong>
                        <small>{selectedRoute.destination.city}</small>
                      </div>
                    </li>
                  </ol>
                )}
              </div>
            </aside>
          )}
        </div>
      </div>
    </AppShell>
  );
}
