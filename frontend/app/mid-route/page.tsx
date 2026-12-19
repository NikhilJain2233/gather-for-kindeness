"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowRight, GitBranch, Truck } from "lucide-react";
import AppShell from "../components/AppShell";
import DispatchRouteMap from "../components/DispatchRouteMap";
import { RunStatusBadge, SeverityBadge } from "../components/DispatchBadges";
import {
  DispatchRoute,
  DispatchRun,
  fetchDispatchRoute,
  fetchMyRuns,
  fetchShelterNeeds,
  rerouteRun,
  ShelterNeed,
} from "../../lib/dispatch";

export default function MidRoutePage() {
  const [runs, setRuns] = useState<DispatchRun[]>([]);
  const [needs, setNeeds] = useState<ShelterNeed[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>("");
  const [targetNeedId, setTargetNeedId] = useState<string>("");
  const [splitQty, setSplitQty] = useState<string>("");
  const [routeResult, setRouteResult] = useState<{
    runId: string;
    version: number;
    route: DispatchRoute | null;
    error: string;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const fetchMidRouteSnapshot = useCallback(async () => {
    const openNeeds = await fetchShelterNeeds({ status: "OPEN", limit: 50 });
    const token =
      typeof window !== "undefined" ? localStorage.getItem("blanket-run-token") : null;
    const myRuns = token ? await fetchMyRuns() : [];
    const active = myRuns.filter(
      (r) => r.status === "REROUTE_NEEDED" || r.status === "IN_TRANSIT"
    );
    return { openNeeds, active };
  }, []);

  const applySnapshot = useCallback(
    (openNeeds: ShelterNeed[], active: DispatchRun[]) => {
      setNeeds(openNeeds);
      setRuns(active);
      if (active.length > 0) {
        const prioritized =
          active.find((r) => r.status === "REROUTE_NEEDED") ?? active[0];
        setSelectedRunId(prioritized.run_id);
        setTargetNeedId(prioritized.suggested_reroute_need_id ?? "");
        setSplitQty(
          prioritized.surplus_quantity > 0 ? String(prioritized.surplus_quantity) : ""
        );
      }
    },
    []
  );

  const load = useCallback(async () => {
    try {
      const { openNeeds, active } = await fetchMidRouteSnapshot();
      applySnapshot(openNeeds, active);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load mid-route runs.");
    } finally {
      setLoading(false);
    }
  }, [applySnapshot, fetchMidRouteSnapshot]);

  useEffect(() => {
    let cancelled = false;
    fetchMidRouteSnapshot()
      .then(({ openNeeds, active }) => {
        if (!cancelled) applySnapshot(openNeeds, active);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load mid-route runs.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [applySnapshot, fetchMidRouteSnapshot]);

  const activeRun = runs.find((r) => r.run_id === selectedRunId) ?? runs[0];
  const activeRunId = activeRun?.run_id;
  const activeRunVersion = activeRun?.version;
  const routeResultMatches = Boolean(
    routeResult &&
      activeRunId &&
      routeResult.runId === activeRunId &&
      routeResult.version === activeRunVersion
  );
  const route =
    routeResultMatches && routeResult ? routeResult.route : null;
  const routeLoading = Boolean(activeRunId && !routeResultMatches);
  const routeError =
    routeResultMatches && routeResult ? routeResult.error : "";
  const suggestedNeed =
    needs.find((n) => n.need_id === (targetNeedId || activeRun?.suggested_reroute_need_id)) ??
    needs.find((n) => n.need_id !== activeRun?.shelter_need_id);

  useEffect(() => {
    if (!activeRunId) return;

    let cancelled = false;
    void fetchDispatchRoute(activeRunId)
      .then((data) => {
        if (!cancelled) {
          setRouteResult({
            runId: activeRunId,
            version: activeRunVersion,
            route: data,
            error: "",
          });
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setRouteResult({
            runId: activeRunId,
            version: activeRunVersion,
            route: null,
            error:
              err instanceof Error
                ? err.message
                : "Route points couldn’t be loaded.",
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [activeRunId, activeRunVersion]);

  if (loading || !activeRun) {
    return (
      <AppShell>
        <section className="card mx-auto max-w-2xl p-6 sm:p-8">
          <p className="eyebrow">Mid-route support</p>
          <h1 className="mt-2 text-2xl font-extrabold">
            {loading
              ? "Checking active deliveries…"
              : error
                ? "Active deliveries couldn’t be loaded"
                : "No reroute is needed right now"}
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            {loading
              ? "We’re checking your current deliveries for route changes."
              : error
                ? "Check the dispatch connection and try again."
                : "When a delivery needs a new destination, its verified route options will appear here."}
          </p>
          {error && <p className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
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
    setNotice("");
    try {
      const res = await rerouteRun(activeRun.run_id, {
        target_shelter_need_id: targetNeedId || undefined,
        split_quantity: splitQty.trim() ? Number(splitQty) : undefined,
      });
      setNotice(
        `Rerouted ${res.rerouted_quantity} blankets to ${res.target_shelter_need.shelter_name}.`
      );
      await load();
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
        {notice && (
          <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
            {notice}
          </div>
        )}

        {/* Mission Update Modal Card */}
        <div className="card mt-5 overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-100 bg-amber-50/70 px-6 py-3">
            <div className="flex items-center gap-2.5">
              <div className="grid h-8 w-8 place-items-center rounded-lg bg-orange-500 text-white">
                <GitBranch className="h-4 w-4" />
              </div>
              <div>
                <p className="text-xs font-extrabold text-orange-800">Reroute opportunity</p>
                <p className="text-[11px] text-orange-700">
                  A shelter need changed during this delivery.
                </p>
              </div>
            </div>
          </div>

          <div className="p-6">
            <h1 className="text-2xl font-extrabold">Mission Update!</h1>
            <p className="mt-1 text-sm text-slate-600">
              Review the available shelter needs before rerouting this delivery.
            </p>

            {runs.length > 1 && (
              <label className="mt-4 block text-xs font-bold text-slate-600">
                Select Active Run
                <select
                  value={selectedRunId}
                  onChange={(e) => {
                    const run = runs.find((candidate) => candidate.run_id === e.target.value);
                    setSelectedRunId(e.target.value);
                    setTargetNeedId(run?.suggested_reroute_need_id ?? "");
                    setSplitQty(
                      run && run.surplus_quantity > 0
                        ? String(run.surplus_quantity)
                        : ""
                    );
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

            <section
              className="mt-5 rounded-2xl border border-slate-200 bg-[#f4f7f5] p-4"
              aria-label="Delivery route map"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-slate-500">
                <span>Pickup and drop-off points</span>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                  <span className="text-blue-700">● Pickup</span>
                  <span className="text-[#0b6e4f]">● Current destination</span>
                  {route?.suggested_destination && (
                    <span className="text-orange-700">● Suggested destination</span>
                  )}
                  {route?.previous_destination && (
                    <span className="text-slate-500">● Previous destination</span>
                  )}
                </div>
              </div>
              <div className="relative mt-3 overflow-hidden rounded-xl border border-slate-200 bg-[#eef3f0]">
                {routeLoading ? (
                  <div className="grid h-[300px] place-items-center text-sm text-slate-600">
                    Loading pickup and destination points…
                  </div>
                ) : routeError ? (
                  <div
                    className="grid min-h-[300px] place-items-center p-6 text-center text-sm text-red-700"
                    role="alert"
                  >
                    {routeError}
                  </div>
                ) : (
                  <DispatchRouteMap route={route} />
                )}
              </div>
              <p className="mt-2 text-[11px] text-slate-500">
                This map shows saved pickup and delivery points. It does not
                continuously track the volunteer or provide turn-by-turn routing.
              </p>
            </section>

            {/* Destination Comparison */}
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-extrabold uppercase text-slate-400">
                    Current Destination
                  </span>
                  <span className="rounded-full bg-slate-200 px-2 py-0.5 text-[10px] font-bold text-slate-600">
                    {activeRun.status === "REROUTE_NEEDED" ? "Surplus flagged" : "In transit"}
                  </span>
                </div>
                <p className="mt-1 font-extrabold text-slate-600">
                  {activeRun.shelter_name}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  Surplus: {activeRun.surplus_quantity} of {activeRun.claimed_quantity} items
                </p>
              </div>

              <div className="rounded-xl border border-[#bfe6d6] bg-[#eef8f3] p-4">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-extrabold uppercase text-[#0b6e4f]">
                    Suggested New Destination
                  </span>
                  {suggestedNeed && <SeverityBadge severity={suggestedNeed.severity} />}
                </div>
                <p className="mt-1 font-extrabold text-[#172b4d]">
                  {suggestedNeed?.shelter_name ?? "No alternate shelter selected"}
                </p>
                <p className="mt-2 text-xs font-semibold text-[#0b6e4f]">
                  {suggestedNeed ? `Remaining need: ${suggestedNeed.remaining_unclaimed_need} blankets` : "No alternate need is available yet."}
                </p>
              </div>
            </div>

            {activeRun && (
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <label className="text-xs font-bold text-slate-600">
                  Target Shelter Need
                  <select
                    value={targetNeedId}
                    onChange={(e) => setTargetNeedId(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="">Auto-select best fallback shelter</option>
                    {needs
                      .filter((n) => n.need_id !== activeRun.shelter_need_id)
                      .map((n) => (
                        <option key={n.need_id} value={n.need_id}>
                          {n.shelter_name} ({n.city}, need {n.remaining_unclaimed_need})
                        </option>
                      ))}
                  </select>
                </label>
                <label className="text-xs font-bold text-slate-600">
                  Split Quantity (blank = reroute all)
                  <input
                    type="number"
                    min={1}
                    max={activeRun.claimed_quantity}
                    value={splitQty}
                    onChange={(e) => setSplitQty(e.target.value)}
                    placeholder="All items"
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </label>
              </div>
            )}

            <div className="mt-6 flex flex-wrap gap-3">
              {activeRun ? (
                <button
                  type="button"
                  disabled={submitting || loading}
                  onClick={() => void acceptReroute()}
                  className="btn-primary flex-1 text-sm"
                >
                  <Truck className="h-4 w-4" />
                  {submitting ? "Rerouting..." : "Accept New Route"}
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
