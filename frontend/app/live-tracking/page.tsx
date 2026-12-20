"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Clock3,
  LocateFixed,
  MapPin,
  Package,
  Search,
  Truck,
  X,
} from "lucide-react";
import AppShell from "../components/AppShell";
import LiveTrackingMap, { LiveTrackingMarker } from "../components/LiveTrackingMap";
import {
  DispatchTrackingMember,
  DispatchRoute,
  fetchDispatchRoute,
  fetchDispatchTrackingGroup,
  fetchMyRuns,
  shareDispatchLocation,
  stopSharingDispatchLocation,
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

function runLabel(run: DispatchTrackingMember) {
  return `${run.vehicle_type} · ${run.run_id.slice(-6).toUpperCase()}`;
}

function driverLabel(run: DispatchTrackingMember, currentUserRunId: string | null) {
  return run.run_id === currentUserRunId ? "You" : "Campaign volunteer";
}

export default function LiveTrackingPage() {
  const [runs, setRuns] = useState<DispatchTrackingMember[]>([]);
  const [routes, setRoutes] = useState<Record<string, DispatchRoute>>({});
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [filter, setFilter] = useState<FleetFilter>("ALL");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [authRequired, setAuthRequired] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [liveConnected, setLiveConnected] = useState(false);
  const [userLocation, setUserLocation] = useState<{ latitude: number; longitude: number } | null>(null);
  const [currentUserRunId, setCurrentUserRunId] = useState<string | null>(null);
  const [locationSharing, setLocationSharing] = useState(false);
  const hasLoadedRef = useRef(false);
  const requestInFlightRef = useRef(false);
  const watchIdRef = useRef<number | null>(null);
  const lastLocationSentAtRef = useRef(0);

  const loadData = useCallback(async () => {
    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;
    if (!hasLoadedRef.current) setLoading(true);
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
        setLocationSharing(false);
        setLastUpdated(new Date());
        setLiveConnected(true);
        return;
      }

      const nextRuns = await fetchDispatchTrackingGroup(anchorRun.run_id);
      if (!nextRuns.some((run) => run.run_id === anchorRun.run_id)) {
        throw new Error("The active campaign did not return your assigned run.");
      }
      const routeEntries = await Promise.all(
        nextRuns.map(async (run) => [run.run_id, await fetchDispatchRoute(run.run_id)] as const)
      );
      const nextRoutes = Object.fromEntries(routeEntries);
      setRuns(nextRuns);
      setCurrentUserRunId(anchorRun.run_id);
      setSelectedRunId((current) =>
        nextRuns.some((run) => run.run_id === current) ? current : anchorRun.run_id
      );
      const currentMember = nextRuns.find((run) => run.run_id === anchorRun.run_id);
      const hasSharedLocation = Boolean(currentMember?.location_updated_at);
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
      setLocationSharing(watchIdRef.current !== null || hasSharedLocation);
      setRoutes(nextRoutes);
      setLastUpdated(new Date());
      setLiveConnected(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Live tracking data could not be loaded.");
      setLiveConnected(false);
    } finally {
      hasLoadedRef.current = true;
      requestInFlightRef.current = false;
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    let interval: number | undefined;
    const checkAuthentication = async () => {
      await Promise.resolve();
      if (cancelled) return;
      if (!localStorage.getItem("blanket-run-token")) {
        setAuthRequired(true);
        setLoading(false);
        return;
      }
      void loadData();
      interval = window.setInterval(() => void loadData(), 15_000);
    };
    void checkAuthentication();
    return () => {
      cancelled = true;
      if (interval !== undefined) window.clearInterval(interval);
    };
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
        const now = Date.now();
        if (now - lastLocationSentAtRef.current < 10_000) return;
        lastLocationSentAtRef.current = now;
        void shareDispatchLocation(currentUserRunId, location)
          .then(() => setUserLocation(location))
          .catch((err: unknown) => {
            setError(err instanceof Error ? err.message : "Your location could not be shared.");
            setLocationSharing(false);
            setUserLocation(null);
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
    if (currentUserRunId) {
      try {
        await stopSharingDispatchLocation(currentUserRunId);
        setLocationSharing(false);
        setUserLocation(null);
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
  const selectedDriver = selectedRun
    ? driverLabel(selectedRun, currentUserRunId)
    : "";

  const mapMarkers: LiveTrackingMarker[] = useMemo(
    () => runs.map((run) => ({
      runId: run.run_id,
      route: routes[run.run_id] ?? null,
      status: run.status,
      currentLocation: run.run_id === currentUserRunId && userLocation
        ? userLocation
        : run.location_latitude !== null && run.location_longitude !== null
          ? { latitude: run.location_latitude, longitude: run.location_longitude }
          : null,
    })),
    [currentUserRunId, routes, runs, userLocation]
  );

  if (authRequired || loading || (activeRuns.length === 0 && !error)) {
    return (
      <AppShell wideContent>
        <div className="live-tracking-shell grid place-items-center p-6">
          <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-lg">
            <div className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-[var(--normal-fill)] text-[var(--lime)]">
              <Truck className="h-6 w-6" />
            </div>
            <h1 className="mt-4 text-xl font-extrabold">
              {authRequired
                ? "Sign in to view live tracking"
                : loading
                  ? "Loading your campaign"
                  : "No active campaign"}
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              {authRequired
                ? "Only signed-in volunteers with an active run can view locations shared by participants in the same campaign."
                : loading
                  ? "Checking your assigned runs and their campaign members."
                  : "A run appears here after pickup is verified. Campaign members only appear when they opt in to sharing their location."}
            </p>
            {authRequired ? (
              <Link href="/login" className="btn-primary mt-5">
                Sign in
              </Link>
            ) : !loading ? (
              <Link href="/dispatch" className="btn-primary mt-5">
                Open Missions &amp; Dispatch
              </Link>
            ) : (
              <span className="mt-5 inline-block text-sm text-slate-500" role="status">
                Loading…
              </span>
            )}
          </div>
        </div>
      </AppShell>
    );
  }

  if (!loading && activeRuns.length === 0 && error) {
    return (
      <AppShell wideContent>
        <div className="live-tracking-shell grid place-items-center p-6">
          <div className="max-w-md rounded-2xl border border-rose-200 bg-white p-8 text-center shadow-lg">
            <h1 className="text-xl font-extrabold">Tracking could not be loaded</h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">{error}</p>
            <button type="button" className="btn-primary mt-5" onClick={() => void loadData()}>
              Try again
            </button>
          </div>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell wideContent>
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
            <span className={liveConnected ? "is-live" : ""}>
              {liveConnected ? "Synced" : "Offline"}
            </span>
            <small>
              {lastUpdated
                ? `Updated ${formatTimestamp(lastUpdated.toISOString())} · every 15 sec`
                : "Updating..."}
            </small>
            <button
              type="button"
              disabled={!currentUserRunId}
              onClick={() => void (locationSharing ? stopSharingLocation() : startSharingLocation())}
              aria-label={
                locationSharing
                  ? "Stop sharing my live location"
                  : "Start sharing my live location"
              }
              title={
                locationSharing
                  ? "Stop sharing location"
                  : "Share my location"
              }
            >
              <LocateFixed className="h-4 w-4" />
              <span>{locationSharing ? "Stop sharing" : "Share location"}</span>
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
          Only opted-in campaign volunteers share locations. Lines connect pickup and destination points.
        </p>

        <div className="live-workspace">
          <aside className="live-fleet" aria-label="Volunteer fleet">
            <div className="live-fleet-heading">
              <div>
                <p>Volunteer Fleet</p>
                <strong>
                  {loading
                    ? "Loading"
                    : `${runs.length} active runs`}
                </strong>
              </div>
              <button
                type="button"
                onClick={() => void loadData()}
                aria-label="Refresh fleet"
              >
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
                  <p>No campaign runs match this view.</p>
                </div>
              )}
              {filteredRuns.map((run) => {
                const moving = isMoving(run.status);
                const driver = driverLabel(run, currentUserRunId);
                return (
                  <button
                    key={run.run_id}
                    type="button"
                    className={`live-fleet-card ${selectedRunId === run.run_id ? "is-selected" : ""}`}
                    onClick={() => setSelectedRunId(run.run_id)}
                  >
                    <span className={`live-avatar ${moving ? "is-moving" : ""}`}>
                      {driver.split(" ").map((part) => part[0]).join("").slice(0, 2).toUpperCase()}
                    </span>
                    <span className="live-fleet-card-body">
                      <span className="live-fleet-card-title">
                        <strong>{runLabel(run)}</strong>
                        <time
                          title={
                            run.location_updated_at
                              ? `Location updated ${formatTimestamp(run.location_updated_at)}`
                              : "This volunteer has not shared a location"
                          }
                        >
                          {run.location_updated_at
                            ? formatTimestamp(run.location_updated_at)
                            : "No location"}
                        </time>
                      </span>
                      <span className="live-fleet-card-subtitle">
                        {driver}{run.run_id === currentUserRunId ? " · Your run" : ""}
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
              selectedRunId={selectedRunId}
              onSelectRun={setSelectedRunId}
            />
            <div className="live-map-legend" aria-label="Map legend">
              <span><i className="legend-volunteer" />Volunteer</span>
              <span><i className="legend-pickup" />Collection</span>
              <span><i className="legend-shelter" />Destination</span>
            </div>
          </main>

          {selectedRun && (
            <aside className="live-detail" aria-label="Selected run details">
              <div className="live-detail-header">
                <div>
                  <p>{runLabel(selectedRun)}</p>
                  <strong>{statusLabel(selectedRun.status)}</strong>
                </div>
                <button type="button" onClick={() => setSelectedRunId(null)} aria-label="Close run details">
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="live-detail-profile">
                <span>{selectedDriver.split(" ").map((part) => part[0]).join("").slice(0, 2).toUpperCase()}</span>
                <div>
                  <strong>{selectedDriver}</strong>
                  <small>
                    {selectedRun.location_updated_at
                      ? `Location shared ${formatTimestamp(selectedRun.location_updated_at)}`
                      : "Location not shared"}
                  </small>
                </div>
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
                  <span>{selectedRun.status === "DELIVERED" ? "Complete" : "Campaign route"}</span>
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
