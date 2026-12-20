"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ArrowUpRight, LocateFixed, MapPin, ShieldCheck } from "lucide-react";
import AppShell from "../components/AppShell";
import { SeverityBadge } from "../components/DispatchBadges";
import ExploreLeafletMap, {
  MapLocation,
} from "../components/ExploreLeafletMap";
import {
  ColdWaveSeverity,
  DispatchMatch,
  fetchDispatchMatches,
  fetchShelterNeeds,
  ShelterNeed,
} from "../../lib/dispatch";

type SeverityFilter = ColdWaveSeverity | "ALL";

export default function ExploreMapPage() {
  const [filter, setFilter] = useState<SeverityFilter>("ALL");
  const [matches, setMatches] = useState<DispatchMatch[]>([]);
  const [needs, setNeeds] = useState<ShelterNeed[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [needsUnavailable, setNeedsUnavailable] = useState(false);
  const [matchesUnavailable, setMatchesUnavailable] = useState(false);
  const [loading, setLoading] = useState(true);
  const [isLocating, setIsLocating] = useState(false);
  const [userLocation, setUserLocation] = useState<{
    latitude: number;
    longitude: number;
  } | null>(null);
  const [locationMessage, setLocationMessage] = useState(
    "Your device location is not requested unless you select Locate me."
  );
  const [locationError, setLocationError] = useState("");

  useEffect(() => {
    let cancelled = false;

    void Promise.allSettled([
      fetchDispatchMatches({ limit: 50 }),
      fetchShelterNeeds({ status: "OPEN", limit: 50 }),
    ]).then(([matchResult, needResult]) => {
      if (cancelled) return;
      if (matchResult.status === "fulfilled") setMatches(matchResult.value);
      else setMatchesUnavailable(true);
      if (needResult.status === "fulfilled") setNeeds(needResult.value);
      else setNeedsUnavailable(true);
      setLoading(false);
    });

    return () => {
      cancelled = true;
    };
  }, []);

  const mapLocations = useMemo(() => {
    const matchesByNeed = new Map<string, number>();
    for (const match of matches) {
      matchesByNeed.set(
        match.shelter_need_id,
        (matchesByNeed.get(match.shelter_need_id) ?? 0) + 1
      );
    }

    return needs.flatMap((need): MapLocation[] => {
      if (need.lat === null || need.lng === null) return [];
      return [
        {
          id: need.need_id,
          title: need.shelter_name,
          city: need.city,
          latitude: need.lat,
          longitude: need.lng,
          severity: need.severity,
          remainingNeed: need.remaining_unclaimed_need,
          minimumTemperature: need.min_temp_c,
          matchCount: matchesByNeed.get(need.need_id) ?? 0,
        },
      ];
    });
  }, [matches, needs]);

  const filtered = useMemo(
    () =>
      mapLocations.filter(
        (location) => filter === "ALL" || location.severity === filter
      ),
    [filter, mapLocations]
  );
  const selected = filtered.find((location) => location.id === selectedId);
  const needsWithoutCoordinates = needs.filter(
    (need) => need.lat === null || need.lng === null
  ).length;

  function locateMe() {
    setLocationError("");
    if (!navigator.geolocation) {
      setLocationError("This browser does not support device location.");
      return;
    }

    setIsLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setUserLocation({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        });
        setSelectedId(null);
        setLocationMessage(
          "Your location is shown on this map only for this browser session."
        );
        setIsLocating(false);
      },
      (error) => {
        const message =
          error.code === error.PERMISSION_DENIED
            ? "Location permission was denied. Allow it in your browser settings to locate yourself."
            : error.code === error.POSITION_UNAVAILABLE
              ? "Your device location is currently unavailable."
              : "Finding your location timed out. Please try again.";
        setLocationError(message);
        setIsLocating(false);
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
    );
  }

  function clearLocation() {
    setUserLocation(null);
    setLocationMessage("Your location was cleared from this map.");
  }

  return (
    <AppShell>
      <div>
        <h1 className="text-3xl font-extrabold">Explore shelter needs</h1>
        <p className="mt-1 text-sm text-slate-600">
          View shelters at their published coordinates on OpenStreetMap.
        </p>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-12">
        <section className="space-y-3 lg:col-span-4" aria-label="Shelter needs">
          <div className="card p-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400">
                  Public shelter locations
                </p>
                <p className="text-lg font-extrabold">
                  {loading ? "Loading locations" : `${filtered.length} on map`}
                </p>
              </div>
              <MapPin className="h-5 w-5 text-[var(--lime)]" aria-hidden="true" />
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {(
                [
                  ["ALL", "All"],
                  ["CRITICAL", "Critical"],
                  ["HIGH", "High"],
                  ["NORMAL", "Normal"],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => {
                    setFilter(value);
                    setSelectedId(null);
                  }}
                  aria-pressed={filter === value}
                  className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                    filter === value
                      ? "bg-[var(--lime)] text-[var(--ink)]"
                      : "bg-[var(--surface-raised)] text-[var(--muted)]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {needsUnavailable && (
            <div className="card p-5" role="alert">
              <p className="font-bold">Shelter locations couldn’t be loaded</p>
              <p className="mt-1 text-sm text-slate-500">
                Check your connection or open the dispatch board.
              </p>
              <Link href="/dispatch" className="btn-secondary mt-4 text-sm">
                Open dispatch
              </Link>
            </div>
          )}

          {!loading && !needsUnavailable && filtered.length === 0 && (
            <div className="card p-5" role="status">
              <p className="font-bold">
                {mapLocations.length === 0
                  ? "No shelter locations to show"
                  : "No locations match this filter"}
              </p>
              <p className="mt-1 text-sm text-slate-500">
                {mapLocations.length === 0
                  ? "Shelters will appear here when they publish map coordinates for an open need."
                  : "Try another severity filter."}
              </p>
            </div>
          )}

          {filtered.map((location) => {
            const active = selected?.id === location.id;
            return (
              <button
                key={location.id}
                type="button"
                onClick={() => setSelectedId(location.id)}
                aria-pressed={active}
                className={`card w-full p-4 text-left transition ${
                  active
                    ? "border-2 border-[var(--lime)] bg-[var(--surface-raised)]"
                    : "hover:bg-[var(--surface-raised)]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <SeverityBadge severity={location.severity} />
                  <span className="text-xs font-semibold text-slate-500">
                    {location.matchCount}{" "}
                    {location.matchCount === 1 ? "match" : "matches"}
                  </span>
                </div>
                <p className="mt-2 font-extrabold">{location.title}</p>
                <p className="mt-0.5 text-xs text-slate-500">
                  {location.city} · {location.remainingNeed} items needed
                </p>
              </button>
            );
          })}

          {!loading && needsWithoutCoordinates > 0 && (
            <p className="px-1 text-xs leading-relaxed text-slate-500">
              {needsWithoutCoordinates} open{" "}
              {needsWithoutCoordinates === 1 ? "need has" : "needs have"} no
              published coordinates and aren’t placed on the map.
            </p>
          )}
        </section>

        <section className="card min-w-0 p-4 sm:p-5 lg:col-span-8" aria-label="Map">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs font-semibold text-slate-600">
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-red-600" />
                Critical
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-orange-500" />
                High
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-[var(--lime)]" />
                Other shelter needs
              </span>
            </div>
            <div className="flex items-center gap-2">
              {userLocation && (
                <button
                  type="button"
                  className="btn-secondary text-xs"
                  onClick={clearLocation}
                >
                  Clear location
                </button>
              )}
              <button
                type="button"
                className="btn-primary text-xs"
                onClick={locateMe}
                disabled={isLocating}
              >
                <LocateFixed className="h-4 w-4" aria-hidden="true" />
                {isLocating
                  ? "Locating..."
                  : userLocation
                    ? "Update location"
                    : "Locate me"}
              </button>
            </div>
          </div>

          <div className="mt-3 flex items-start gap-2 rounded-xl bg-[var(--surface-raised)] p-3 text-xs leading-relaxed text-slate-600">
            <ShieldCheck
              className="mt-0.5 h-4 w-4 shrink-0 text-[var(--lime)]"
              aria-hidden="true"
            />
            <div aria-live="polite">
              <p>{locationMessage}</p>
              <p className="mt-1 text-[11px]">
                Device coordinates stay in this page session and aren’t sent to
                the app backend. OpenStreetMap receives tile requests for the
                map area you view.
              </p>
            </div>
          </div>
          {locationError && (
            <p className="mt-3 text-sm text-red-700" role="alert">
              {locationError}
            </p>
          )}
          {matchesUnavailable && !needsUnavailable && (
            <p className="mt-3 text-sm text-amber-700" role="status">
              Match counts couldn’t be loaded; shelter locations are still
              available.
            </p>
          )}

          <div className="relative mt-4 overflow-hidden rounded-2xl border border-[var(--line)] bg-[var(--surface)]">
            <ExploreLeafletMap
              locations={filtered}
              selectedId={selected?.id ?? null}
              userLocation={userLocation}
              onSelect={setSelectedId}
            />
            {!loading && filtered.length === 0 && !needsUnavailable && (
              <div className="map-empty-pill pointer-events-none absolute inset-x-4 top-4 rounded-xl p-3 text-center text-xs font-semibold shadow">
                No shelter coordinates are available for this view.
              </div>
            )}
          </div>

          {selected && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[var(--line)] bg-[var(--surface-raised)] p-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-base font-extrabold">{selected.title}</p>
                  <SeverityBadge severity={selected.severity} />
                </div>
                <p className="mt-1 text-xs text-slate-600">
                  {selected.city} · {selected.remainingNeed} items needed ·
                  minimum temperature {selected.minimumTemperature}°C
                </p>
              </div>
              <Link href="/dispatch" className="btn-secondary text-xs">
                <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                Open dispatch board
              </Link>
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
