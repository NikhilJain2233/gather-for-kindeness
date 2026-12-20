"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ArrowRight, GitBranch, Truck } from "lucide-react";
import AppShell from "../components/AppShell";
import { RunStatusBadge, SeverityBadge } from "../components/DispatchBadges";
import {
  DispatchRun,
  fetchMyRuns,
  fetchShelterNeeds,
  rerouteRun,
  ShelterNeed,
} from "../../lib/dispatch";

export default function MidRoutePage() {
  const router = useRouter();
  const [runs, setRuns] = useState<DispatchRun[]>([]);
  const [needs, setNeeds] = useState<ShelterNeed[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const token =
        typeof window !== "undefined" ? localStorage.getItem("blanket-run-token") : null;
      if (token) {
        const myRuns = await fetchMyRuns();
        const active = myRuns.filter((r) => r.status === "REROUTE_NEEDED");
        setRuns(active);
        const openNeeds = await fetchShelterNeeds({ status: "OPEN", limit: 50 });
        setNeeds(openNeeds);
        const requestedRunId = new URLSearchParams(window.location.search).get("run");
        const prioritized =
          active.find((run) => run.run_id === requestedRunId) ?? active[0];
        if (prioritized) {
          setSelectedRunId(prioritized.run_id);
        }
      } else {
        setRuns([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load mid-route runs.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Load active reroutes after the client mounts.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const activeRun = runs.find((r) => r.run_id === selectedRunId) ?? runs[0];
  const suggestedNeed =
    needs.find((n) => n.need_id === activeRun?.suggested_reroute_need_id);

  if (loading || !activeRun) {
    return (
      <AppShell>
        <section className="card mx-auto max-w-3xl p-6 text-center sm:p-8">
          <p className="eyebrow">Delivery notification</p>
          <h1 className="mt-2 text-2xl font-extrabold">
            {loading
              ? "Checking active deliveries…"
              : error
                ? "Active deliveries couldn’t be loaded"
                : "No delivery destination changes"}
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            {loading
              ? "We’re checking your current deliveries for route changes."
              : error
                ? "Check the dispatch connection and try again."
                : "A notification will appear here if a destination changes during your delivery."}
          </p>
          {error && <p className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
          {!loading && !error && !activeRun && (
            <div
              className="mt-7 grid items-center gap-3 sm:grid-cols-[1fr_auto_1fr_auto_1fr]"
              aria-label="How mid-route rerouting works"
            >
              <div className="rounded-2xl border border-[var(--transit-border)] bg-[var(--transit-fill)] p-4">
                <Truck className="mx-auto h-5 w-5 text-[var(--sky)]" aria-hidden="true" />
                <p className="mt-2 text-sm font-bold text-[var(--cream)]">In Transit</p>
              </div>
              <ArrowRight className="mx-auto h-5 w-5 rotate-90 text-[var(--muted)] sm:rotate-0" aria-hidden="true" />
              <div className="rounded-2xl border border-[var(--high-border)] bg-[var(--high-fill)] p-4">
                <p className="text-sm font-bold text-[var(--yellow)]">Shelter Need Drops</p>
              </div>
              <ArrowRight className="mx-auto h-5 w-5 rotate-90 text-[var(--muted)] sm:rotate-0" aria-hidden="true" />
              <div className="rounded-2xl border border-[var(--normal-border)] bg-[var(--normal-fill)] p-4">
                <GitBranch className="mx-auto h-5 w-5 text-[var(--lime)]" aria-hidden="true" />
                <p className="mt-2 text-sm font-bold text-[var(--cream)]">Surplus Rerouted</p>
              </div>
            </div>
          )}
          <Link href="/dispatch" className="btn-primary mt-5">
            Open dispatch board <ArrowRight className="h-4 w-4" />
          </Link>
        </section>
      </AppShell>
    );
  }

  async function acceptReroute() {
    if (!activeRun) return;
    setSubmitting(true);
    setError("");
    try {
      if (!activeRun.suggested_reroute_need_id) {
        throw new Error("No replacement destination is attached to this notification.");
      }
      const res = await rerouteRun(activeRun.run_id, {
        target_shelter_need_id: activeRun.suggested_reroute_need_id,
        split_quantity:
          activeRun.surplus_quantity > 0
            ? activeRun.surplus_quantity
            : undefined,
      });
      const destinationRun = res.split_run ?? res.primary_run;
      router.push(
        `/live-tracking?run=${encodeURIComponent(destinationRun.run_id)}`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reroute failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl">
        {/* Top Active Delivery Pill */}
        <div className="card flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <Link href="/dispatch" className="btn-secondary px-3 py-1.5 text-xs">
              ← Dispatch
            </Link>
            <div>
              <p className="text-sm font-extrabold">
                {activeRun.shelter_name} · Active delivery
              </p>
              <p className="text-xs text-slate-500">
                Cargo: {activeRun.claimed_quantity} items · Run #{activeRun.run_id.slice(0, 8)}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <RunStatusBadge status={activeRun.status} />
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {error}
          </div>
        )}
        {/* Mission Update Modal Card */}
        <div className="card mt-5 overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--line)] bg-[var(--high-fill)] px-6 py-3">
            <div className="flex items-center gap-2.5">
              <div className="grid h-8 w-8 place-items-center rounded-lg bg-[var(--yellow)] text-[var(--ink)]">
                <GitBranch className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-extrabold text-[var(--yellow)]">Reroute opportunity</p>
                <p className="text-sm text-[var(--muted)]">
                  A shelter need changed during this delivery.
                </p>
              </div>
            </div>
          </div>

          <div className="p-6">
            <h1 className="text-2xl font-extrabold">Destination changed during delivery</h1>
            <p className="mt-1 text-sm text-slate-600">
              Review the suggested destination and continue this delivery there.
            </p>

            {runs.length > 1 && (
              <label className="mt-4 block text-xs font-bold text-slate-600">
                Select Active Run
                <select
                  value={selectedRunId}
                  onChange={(e) => {
                    setSelectedRunId(e.target.value);
                  }}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  {runs.map((r) => (
                    <option key={r.run_id} value={r.run_id}>
                      {r.shelter_name} · {r.claimed_quantity} items ({r.status})
                    </option>
                  ))}
                </select>
              </label>
            )}

            {/* Destination Comparison */}
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-raised)] p-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-extrabold uppercase text-slate-400">
                    Current Destination
                  </span>
                  <span className="rounded-full border border-[var(--line)] bg-[var(--surface)] px-2 py-1 text-sm font-bold text-slate-600">
                    {activeRun.status === "REROUTE_NEEDED" ? "Surplus flagged" : "In transit"}
                  </span>
                </div>
                <p className="mt-1 font-extrabold text-[var(--cream)]">
                  {activeRun.shelter_name}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  Surplus: {activeRun.surplus_quantity} of {activeRun.claimed_quantity} items
                </p>
              </div>

              <div className="rounded-xl border border-[var(--normal-border)] bg-[var(--normal-fill)] p-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-extrabold uppercase text-[var(--lime)]">
                    Suggested New Destination
                  </span>
                  {suggestedNeed && <SeverityBadge severity={suggestedNeed.severity} />}
                </div>
                <p className="mt-1 font-extrabold text-[var(--cream)]">
                  {suggestedNeed?.shelter_name ?? "Suggested shelter"}
                </p>
                <p className="mt-2 text-sm font-semibold text-[var(--lime)]">
                  {suggestedNeed
                    ? `Remaining need: ${suggestedNeed.remaining_unclaimed_need} blankets`
                    : "Destination details are temporarily unavailable."}
                </p>
              </div>
            </div>

            <div className="mt-6 flex flex-wrap gap-3">
              {activeRun ? (
                <button
                  type="button"
                  disabled={submitting || loading || !activeRun.suggested_reroute_need_id}
                  onClick={() => void acceptReroute()}
                  className="btn-primary flex-1 text-sm"
                >
                  <Truck className="h-4 w-4" />
                  {submitting
                    ? "Starting new destination..."
                    : "Start my destination at new location"}
                </button>
              ) : (
                <Link href="/dispatch" className="btn-primary flex-1 text-sm">
                  Go to Dispatch Board
                  <ArrowRight className="h-4 w-4" />
                </Link>
              )}
              <Link href="/dispatch" className="btn-secondary flex-1 text-sm">
                View Run Details
              </Link>
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
