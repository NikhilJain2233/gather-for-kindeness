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
  const [matchesUnavailable, setMatchesUnavailable] = useState(false);
  const [activityUnavailable, setActivityUnavailable] = useState(false);
  const [runsUnavailable, setRunsUnavailable] = useState(false);
  const [activeFilter, setActiveFilter] = useState<MissionFilter>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [savedMissions, setSavedMissions] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!localStorage.getItem("blanket-run-token")) {
      router.replace("/login");
      return;
    }
    // Reveal the dashboard only after the client-side auth check succeeds.
    // eslint-disable-next-line react-hooks/set-state-in-effect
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
