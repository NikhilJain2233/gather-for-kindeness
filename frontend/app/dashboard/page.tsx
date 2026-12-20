"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Bookmark,
  HeartHandshake,
  MapPin,
  PackageCheck,
} from "lucide-react";
import AppShell from "../components/AppShell";
import { apiFetch } from "../../lib/api";
import { fetchDispatchMatches, fetchMyRuns } from "../../lib/dispatch";
import type { DispatchMatch, DispatchRun } from "../../lib/dispatch";

interface MissionParticipation {
  status: string;
}

const localPreviewMatches: DispatchMatch[] = [
  {
    donation_id: "preview-donation-1",
    donation_title: "Community Blanket Drive",
    available_quantity: 80,
    donation_version: 1,
    shelter_need_id: "preview-need-1",
    shelter_name: "Seva Night Shelter",
    remaining_unclaimed_need: 34,
    need_version: 1,
    city: "Delhi",
    distance_km: 3.2,
    recommended_quantity: 20,
    cold_wave_severity: "CRITICAL",
    min_temp_c: 2,
    match_score: 98,
    reason_tags: ["nearby", "urgent need", "cold wave"],
  },
  {
    donation_id: "preview-donation-2",
    donation_title: "Warm Nights Collection",
    available_quantity: 45,
    donation_version: 1,
    shelter_need_id: "preview-need-2",
    shelter_name: "Hope Community Shelter",
    remaining_unclaimed_need: 28,
    need_version: 1,
    city: "Noida",
    distance_km: 8.6,
    recommended_quantity: 18,
    cold_wave_severity: "HIGH",
    min_temp_c: 5,
    match_score: 86,
    reason_tags: ["high need", "nearby"],
  },
  {
    donation_id: "preview-donation-3",
    donation_title: "Winter Essentials Fund",
    available_quantity: 60,
    donation_version: 1,
    shelter_need_id: "preview-need-3",
    shelter_name: "Nayi Subah Care Center",
    remaining_unclaimed_need: 42,
    need_version: 1,
    city: "Gurugram",
    distance_km: 12.4,
    recommended_quantity: 16,
    cold_wave_severity: "NORMAL",
    min_temp_c: 9,
    match_score: 72,
    reason_tags: ["stock available", "shelter match"],
  },
];

const localPreviewRuns: DispatchRun[] = [
  {
    run_id: "preview-run-1",
    donation_id: "preview-donation-1",
    donation_org_id: "preview-donor-org",
    shelter_need_id: "preview-need-1",
    shelter_org_id: "preview-shelter-org",
    shelter_name: "Seva Night Shelter",
    volunteer_id: "preview-volunteer",
    vehicle_type: "BIKE",
    claimed_quantity: 12,
    collected_quantity: 12,
    delivered_quantity: null,
    surplus_quantity: 0,
    suggested_reroute_need_id: null,
    rerouted_from_need_id: null,
    status: "IN_TRANSIT",
    proof_object_keys: [],
    discrepancy_reason: null,
    cancel_reason: null,
    distance_km: 3.2,
    version: 1,
    created_at: "2026-12-20T08:30:00Z",
    updated_at: "2026-12-20T09:10:00Z",
    delivered_at: null,
  },
  {
    run_id: "preview-run-2",
    donation_id: "preview-donation-2",
    donation_org_id: "preview-donor-org",
    shelter_need_id: "preview-need-2",
    shelter_org_id: "preview-shelter-org",
    shelter_name: "Hope Community Shelter",
    volunteer_id: "preview-volunteer-2",
    vehicle_type: "CAR",
    claimed_quantity: 18,
    collected_quantity: null,
    delivered_quantity: null,
    surplus_quantity: 0,
    suggested_reroute_need_id: null,
    rerouted_from_need_id: null,
    status: "CLAIMED",
    proof_object_keys: [],
    discrepancy_reason: null,
    cancel_reason: null,
    distance_km: null,
    version: 1,
    created_at: "2026-12-20T09:00:00Z",
    updated_at: "2026-12-20T09:00:00Z",
    delivered_at: null,
  },
];

const localPreviewParticipations: MissionParticipation[] = [
  { status: "COMPLETED" },
  { status: "IN_PROGRESS" },
  { status: "SUBMITTED" },
];

type MissionFilter = "ALL" | "CRITICAL" | "HIGH" | "NORMAL";

const missionFilters: { label: string; value: MissionFilter }[] = [
  { label: "All missions", value: "ALL" },
  { label: "Critical", value: "CRITICAL" },
  { label: "High priority", value: "HIGH" },
  { label: "Standard", value: "NORMAL" },
];

const missionAccents = ["lime", "pink", "blue"] as const;

function getMissionKey(mission: DispatchMatch) {
  return `${mission.donation_id}-${mission.shelter_need_id}`;
}

function MatchSignalStack({ count }: { count: number }) {
  const signals = [MapPin, PackageCheck, HeartHandshake];

  return (
    <div className="dashboard-signal-group" aria-label={`${count} match reasons`}>
      <div className="dashboard-signal-stack" aria-hidden="true">
        {signals.map((Signal, index) => (
          <span key={index} className="dashboard-signal-avatar">
            <Signal className="h-3.5 w-3.5" />
          </span>
        ))}
      </div>
      <span className="dashboard-signal-count" aria-hidden="true">+{count}</span>
    </div>
  );
}

function MissionCard({
  mission,
  accent,
  saved,
  onToggleSaved,
}: {
  mission: DispatchMatch;
  accent: (typeof missionAccents)[number];
  saved: boolean;
  onToggleSaved: () => void;
}) {
  const need = Math.max(mission.remaining_unclaimed_need, 0);
  const coverage = need > 0
    ? Math.min((mission.recommended_quantity / need) * 100, 100)
    : 0;

  return (
    <article className={`dashboard-match-card dashboard-match-card--${accent}`}>
      <div className="flex items-center justify-between gap-3">
        <span className="dashboard-match-tag">
          {mission.cold_wave_severity.replaceAll("_", " ")}
        </span>
        <button
          type="button"
          className="dashboard-bookmark"
          aria-label={saved ? "Remove saved mission" : "Save mission"}
          aria-pressed={saved}
          onClick={onToggleSaved}
        >
          <Bookmark className="h-5 w-5" fill={saved ? "currentColor" : "none"} />
        </button>
      </div>

      <div className="mt-3 min-h-[78px]">
        <h2 className="dashboard-match-title">{mission.shelter_name}</h2>
        <p className="dashboard-match-subtitle">{mission.donation_title}</p>
      </div>

      <div className="mt-4">
        <div className="dashboard-match-progress-label">
          <span>Suggested share of need</span>
          <span>{mission.recommended_quantity}/{need} blankets</span>
        </div>
        <div
          className="dashboard-match-progress"
          role="progressbar"
          aria-label={`Suggested delivery share for ${mission.shelter_name}`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(coverage)}
        >
          <span style={{ width: `${coverage}%` }} />
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between gap-3">
        <MatchSignalStack count={mission.reason_tags.length} />
        <Link href="/dispatch" className="dashboard-match-action">
          Continue <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    </article>
  );
}

export default function Dashboard() {
  const router = useRouter();
  const [matches, setMatches] = useState<DispatchMatch[]>([]);
  const [runs, setRuns] = useState<DispatchRun[]>([]);
  const [participations, setParticipations] = useState<MissionParticipation[]>([]);
  const [loading, setLoading] = useState(true);
  const [accessChecked, setAccessChecked] = useState(false);
  const [localPreview, setLocalPreview] = useState(false);
  const [matchesUnavailable, setMatchesUnavailable] = useState(false);
  const [activityUnavailable, setActivityUnavailable] = useState(false);
  const [runsUnavailable, setRunsUnavailable] = useState(false);
  const [activeFilter, setActiveFilter] = useState<MissionFilter>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [savedMissions, setSavedMissions] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!localStorage.getItem("blanket-run-token")) {
      if (process.env.NODE_ENV === "development") {
        // Keep local dashboard work possible when auth services are unavailable.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setLocalPreview(true);
        setMatches(localPreviewMatches);
        setRuns(localPreviewRuns);
        setParticipations(localPreviewParticipations);
        setLoading(false);
        setAccessChecked(true);
        return;
      }
      router.replace("/login");
      return;
    }
    // Reveal the dashboard only after the client-side auth check succeeds.
    setAccessChecked(true);

    let cancelled = false;
    async function loadDashboard() {
      const [matchResult, activityResult, runResult] = await Promise.allSettled([
        fetchDispatchMatches({ limit: 8 }),
        apiFetch("/v1/users/me/missions/progress?limit=100").then(async (response) => {
          if (!response.ok) throw new Error("Mission activity could not be loaded.");
          const body = await response.json();
          return body.data as MissionParticipation[];
        }),
        fetchMyRuns(),
      ]);

      if (cancelled) return;
      if (matchResult.status === "fulfilled") {
        setMatches(matchResult.value);
      } else {
        setMatchesUnavailable(true);
      }
      if (activityResult.status === "fulfilled") {
        setParticipations(activityResult.value);
      } else {
        setActivityUnavailable(true);
      }
      if (runResult.status === "fulfilled") {
        setRuns(runResult.value);
      } else {
        setRunsUnavailable(true);
      }
      setLoading(false);
    }

    void loadDashboard();
    return () => {
      cancelled = true;
    };
  }, [router]);

  const query = searchQuery.trim().toLowerCase();
  const filteredMatches = matches.filter((mission) => {
    const matchesFilter =
      activeFilter === "ALL" || mission.cold_wave_severity === activeFilter;
    const matchesSearch =
      !query ||
      `${mission.shelter_name} ${mission.donation_title} ${mission.city} ${mission.cold_wave_severity}`
        .toLowerCase()
        .includes(query);
    return matchesFilter && matchesSearch;
  });
  const featuredMatches = filteredMatches.slice(0, 3);
  const upcomingRuns = runs.slice(0, 5);
  const completedCount = participations.filter((item) =>
    ["COMPLETED", "APPROVED"].includes(item.status)
  ).length;
  const inProgressCount = participations.filter((item) =>
    ["JOINED", "IN_PROGRESS"].includes(item.status)
  ).length;
  const awaitingReviewCount = participations.filter((item) => item.status === "SUBMITTED").length;

  if (!accessChecked) {
    return (
      <main className="dashboard-guard" role="status" aria-label="Loading dashboard">
        <div className="dashboard-guard-card">
          <span className="dashboard-guard-indicator" aria-hidden="true" />
          <p>Opening your dashboard…</p>
        </div>
      </main>
    );
  }

  return (
    <AppShell onSearch={setSearchQuery}>
      {localPreview && (
        <p className="dashboard-preview-notice" role="note">
          Local development preview - sample data only; authentication and APIs are not connected.
        </p>
      )}
      <div className="dashboard-content space-y-6 sm:space-y-7">
        <section className="dashboard-heading-row">
          <div>
            <p className="dashboard-eyebrow">Good to have you here</p>
            <h1>Find your next way to help</h1>
          </div>
          <div className="dashboard-filters" role="group" aria-label="Filter missions">
            {missionFilters.map((filter) => (
              <button
                key={filter.value}
                type="button"
                aria-pressed={activeFilter === filter.value}
                className={`dashboard-filter ${activeFilter === filter.value ? "is-active" : ""}`}
                onClick={() => setActiveFilter(filter.value)}
              >
                {filter.label}
              </button>
            ))}
          </div>
        </section>

        <section aria-label="Recommended delivery matches">
          <div className="grid gap-4 lg:grid-cols-3">
            {featuredMatches.map((mission, index) => {
              const key = getMissionKey(mission);
              return (
                <MissionCard
                  key={key}
                  mission={mission}
                  accent={missionAccents[index]}
                  saved={Boolean(savedMissions[key])}
                  onToggleSaved={() =>
                    setSavedMissions((current) => ({
                      ...current,
                      [key]: !current[key],
                    }))
                  }
                />
              );
            })}
          </div>
          {featuredMatches.length === 0 && (
            <div className="dashboard-empty-card" role="status">
              <p className="dashboard-eyebrow">
                {loading ? "Finding nearby deliveries" : "Mission board"}
              </p>
              <h2>
                {loading
                  ? "Checking current shelter needs…"
                  : matchesUnavailable
                    ? "Missions couldn’t be loaded"
                    : "No matching deliveries right now"}
              </h2>
              <p>
                {matchesUnavailable
                  ? "The dispatch service is unavailable. Open the mission board to try again."
                  : "Try another filter or browse the mission board for more ways to help."}
              </p>
              <Link href="/dispatch" className="dashboard-text-link">
                Open mission board <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          )}
        </section>

        <section className="dashboard-lower-grid" aria-label="Your missions and impact">
          <article className="dashboard-list-card">
            <div className="dashboard-list-heading">
              <h2>My next missions</h2>
              <Link href="/dispatch" className="dashboard-text-link">
                View all <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <div className="dashboard-run-grid dashboard-run-columns" aria-hidden="true">
              <span>Delivery</span>
              <span className="dashboard-run-distance">Distance</span>
              <span className="text-right">Status</span>
            </div>

            {loading ? (
              <p className="dashboard-list-message" role="status">Loading your deliveries…</p>
            ) : runsUnavailable ? (
              <p className="dashboard-list-message" role="status">
                Your deliveries are unavailable right now.
              </p>
            ) : upcomingRuns.length === 0 ? (
              <div className="dashboard-list-message">
                <p>No active deliveries yet.</p>
                <Link href="/dispatch" className="dashboard-text-link">
                  Find a mission <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            ) : (
              <div>
                {upcomingRuns.map((run, index) => (
                  <div
                    key={run.run_id}
                    className={`dashboard-run-grid dashboard-run-row ${index === upcomingRuns.length - 1 ? "is-last" : ""}`}
                  >
                    <div className="min-w-0">
                      <p className="dashboard-run-title">{run.shelter_name}</p>
                      <p className="dashboard-run-subtitle">
                        {run.claimed_quantity} blankets · {run.vehicle_type.replaceAll("_", " ")}
                      </p>
                    </div>
                    <span className="dashboard-run-distance">
                      {run.distance_km == null ? "Route pending" : `${run.distance_km} km`}
                    </span>
                    <span className="dashboard-run-status">{run.status.replaceAll("_", " ")}</span>
                  </div>
                ))}
              </div>
            )}
          </article>

          <aside className="dashboard-impact-card">
            <p className="dashboard-eyebrow">Your impact</p>
            <span className="dashboard-impact-tag">COMMUNITY</span>
            <h2>Small acts make warmer nights.</h2>
            {activityUnavailable ? (
              <p className="dashboard-impact-copy" role="status">
                Your activity summary is unavailable right now.
              </p>
            ) : (
              <>
                <p className="dashboard-impact-copy">
                  {completedCount} completed · {inProgressCount} in progress
                </p>
                <div className="dashboard-impact-stats">
                  <span><strong>{completedCount}</strong> completed</span>
                  <span><strong>{inProgressCount}</strong> in progress</span>
                  <span><strong>{awaitingReviewCount}</strong> awaiting review</span>
                </div>
              </>
            )}
            <Link href="/dispatch" className="dashboard-impact-action">
              Explore missions <ArrowRight className="h-4 w-4" />
            </Link>
          </aside>
        </section>
      </div>
    </AppShell>
  );
}
