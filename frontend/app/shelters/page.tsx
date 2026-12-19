"use client";

import { useCallback, useEffect, useState } from "react";
import { CloudSnow, Plus, RefreshCw } from "lucide-react";
import AppShell from "../components/AppShell";
import { RunStatusBadge, SeverityBadge } from "../components/DispatchBadges";
import {
  adjustShelterNeed,
  createShelterNeed,
  DispatchRun,
  fetchMyOrganizations,
  fetchOrgIncomingRuns,
  fetchOrgNeeds,
  fetchShelterNeeds,
  OrganizationSummary,
  ShelterNeed,
  syncWeatherPriority,
  WinterItemCategory,
} from "../../lib/dispatch";

export default function SheltersPage() {
  const [publicNeeds, setPublicNeeds] = useState<ShelterNeed[]>([]);
  const [orgs, setOrgs] = useState<OrganizationSummary[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [orgNeeds, setOrgNeeds] = useState<ShelterNeed[]>([]);
  const [incomingRuns, setIncomingRuns] = useState<DispatchRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncingWeather, setSyncingWeather] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Create need form
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<WinterItemCategory>("HEAVY_BLANKETS");
  const [neededQty, setNeededQty] = useState(25);
  const [minTempC, setMinTempC] = useState(6.5);
  const [creating, setCreating] = useState(false);

  // Adjust need inline
  const [adjustingNeedId, setAdjustingNeedId] = useState<string | null>(null);
  const [adjustQty, setAdjustQty] = useState<number>(10);
  const [adjustReason, setAdjustReason] = useState("");

  const fetchShelterSnapshot = useCallback(async () => {
    const needsRes = await fetchShelterNeeds({ status: "OPEN", limit: 50 });
    const token =
      typeof window !== "undefined" ? localStorage.getItem("blanket-run-token") : null;
    if (!token) {
      return {
        needsRes,
        myOrgs: [] as OrganizationSummary[],
        orgId: "",
        oNeeds: [] as ShelterNeed[],
        oRuns: [] as DispatchRun[],
      };
    }
    const myOrgs = await fetchMyOrganizations();
    const orgId = selectedOrgId || myOrgs[0]?.organization_id || "";
    if (!orgId) {
      return {
        needsRes,
        myOrgs,
        orgId: "",
        oNeeds: [] as ShelterNeed[],
        oRuns: [] as DispatchRun[],
      };
    }
    const [oNeeds, oRuns] = await Promise.all([
      fetchOrgNeeds(orgId),
      fetchOrgIncomingRuns(orgId),
    ]);
    return { needsRes, myOrgs, orgId, oNeeds, oRuns };
  }, [selectedOrgId]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const snap = await fetchShelterSnapshot();
      setPublicNeeds(snap.needsRes);
      if (snap.myOrgs.length > 0 || snap.orgId) {
        setOrgs(snap.myOrgs);
        if (snap.orgId) {
          setSelectedOrgId(snap.orgId);
          setOrgNeeds(snap.oNeeds);
          setIncomingRuns(snap.oRuns);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load shelters.");
    } finally {
      setLoading(false);
    }
  }, [fetchShelterSnapshot]);

  useEffect(() => {
    let cancelled = false;
    fetchShelterSnapshot()
      .then((snap) => {
        if (cancelled) return;
        setPublicNeeds(snap.needsRes);
        if (snap.myOrgs.length > 0 || snap.orgId) {
          setOrgs(snap.myOrgs);
          if (snap.orgId) {
            setSelectedOrgId(snap.orgId);
            setOrgNeeds(snap.oNeeds);
            setIncomingRuns(snap.oRuns);
          }
        }
        setError("");
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load shelters.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [fetchShelterSnapshot]);

  async function runWeatherSync(simulateColdWave: boolean) {
    setSyncingWeather(true);
    setError("");
    setNotice("");
    try {
      const res = await syncWeatherPriority({ simulate_cold_wave: simulateColdWave });
      setNotice(
        `Weather sync (${res.source}): updated ${res.updated_count} needs, ${res.critical_need_ids.length} CRITICAL cold-wave alerts.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Weather sync failed (requires manager role).");
    } finally {
      setSyncingWeather(false);
    }
  }

  async function handleCreateNeed(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedOrgId) {
      setError("Select or create an organization first.");
      return;
    }
    setCreating(true);
    setError("");
    setNotice("");
    try {
      await createShelterNeed(selectedOrgId, {
        title,
        item_category: category,
        needed_quantity: neededQty,
        min_temp_c: minTempC,
      });
      setTitle("");
      setNotice("Shelter winter need registered.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create shelter need.");
    } finally {
      setCreating(false);
    }
  }

  async function handleAdjustNeed(e: React.FormEvent, need: ShelterNeed) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const res = await adjustShelterNeed(need.organization_id, need.need_id, {
        needed_quantity: adjustQty,
        expected_version: need.version,
        reason: adjustReason || undefined,
      });
      setAdjustingNeedId(null);
      setNotice(
        res.surplus_detected > 0
          ? `Need updated. Detected ${res.surplus_detected} surplus items across ${res.flagged_runs.length} active run(s) — flagged for mid-route reroute!`
          : "Shelter need updated."
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Adjustment failed.");
    }
  }

  return (
    <AppShell>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Cold-Wave Triage</p>
          <h1 className="mt-1 text-3xl font-extrabold">Shelters &amp; Weather Sync</h1>
          <p className="mt-1 text-sm text-slate-600">
            Monitor Open-Meteo cold-wave severity, register shelter blanket needs, and inspect incoming runs.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={syncingWeather}
            onClick={() => void runWeatherSync(false)}
            className="btn-secondary text-xs"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Sync Open-Meteo
          </button>
          <button
            type="button"
            disabled={syncingWeather}
            onClick={() => void runWeatherSync(true)}
            className="btn-primary text-xs"
          >
            <CloudSnow className="h-3.5 w-3.5" />
            Simulate Cold Wave
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-5 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </div>
      )}
      {notice && (
        <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      {/* Open Needs Board */}
      <section className="mt-8">
        <h2 className="text-xl font-extrabold">Prioritized Shelter Needs</h2>
        {loading ? (
          <p className="mt-3 text-sm text-slate-500">Loading shelter needs...</p>
        ) : publicNeeds.length === 0 ? (
          <div className="card mt-3 p-6 text-sm text-slate-600">
            No open shelter needs right now.
          </div>
        ) : (
          <div className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {publicNeeds.map((need) => {
              const pct = Math.min(
                100,
                Math.round(
                  ((need.fulfilled_quantity + need.in_transit_quantity) /
                    Math.max(1, need.needed_quantity)) *
                    100
                )
              );
              return (
                <div key={need.need_id} className="card p-5">
                  <div className="flex items-center justify-between">
                    <SeverityBadge severity={need.severity} />
                    <span className="text-xs font-bold text-slate-500">
                      {need.min_temp_c.toFixed(1)}°C
                    </span>
                  </div>
                  <h3 className="mt-3 text-base font-extrabold">{need.shelter_name}</h3>
                  <p className="text-xs text-slate-500">
                    {need.city} · {need.item_category.replaceAll("_", " ")}
                  </p>
                  <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div className="h-full rounded-full bg-[#0b6e4f]" style={{ width: `${pct}%` }} />
                  </div>
                  <div className="mt-2 flex justify-between text-xs text-slate-600">
                    <span>Remaining: {need.remaining_unclaimed_need}</span>
                    <span>In transit: {need.in_transit_quantity}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Organization Shelter Manager Console */}
      {orgs.length > 0 && (
        <section className="mt-10 grid gap-6 lg:grid-cols-12">
          <div className="card p-6 lg:col-span-5">
            <h2 className="text-lg font-extrabold">Register Shelter Need</h2>
            <form onSubmit={handleCreateNeed} className="mt-4 space-y-3">
              <label className="block text-xs font-bold text-slate-600">
                Organization
                <select
                  value={selectedOrgId}
                  onChange={(e) => setSelectedOrgId(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  {orgs.map((o) => (
                    <option key={o.organization_id} value={o.organization_id}>
                      {o.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs font-bold text-slate-600">
                Need Title
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Night Shelter Heavy Blankets"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  required
                />
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label className="block text-xs font-bold text-slate-600">
                  Category
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value as WinterItemCategory)}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="HEAVY_BLANKETS">Heavy Blankets</option>
                    <option value="THERMAL_JACKETS">Thermal Jackets</option>
                    <option value="KIDS_WOOLENS">Kids Woolens</option>
                    <option value="SHAWLS_GLOVES">Shawls &amp; Gloves</option>
                    <option value="CLOTHING">Clothing</option>
                  </select>
                </label>
                <label className="block text-xs font-bold text-slate-600">
                  Quantity
                  <input
                    type="number"
                    min={1}
                    max={10000}
                    value={neededQty}
                    onChange={(e) => setNeededQty(Number(e.target.value))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    required
                  />
                </label>
              </div>
              <label className="block text-xs font-bold text-slate-600">
                Night Temperature (°C)
                <input
                  type="number"
                  step="0.5"
                  value={minTempC}
                  onChange={(e) => setMinTempC(Number(e.target.value))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </label>
              <button type="submit" disabled={creating} className="btn-primary w-full text-sm">
                <Plus className="h-4 w-4" />
                {creating ? "Registering..." : "Publish Shelter Need"}
              </button>
            </form>
          </div>

          <div className="space-y-5 lg:col-span-7">
            <div className="card p-6">
              <h2 className="text-lg font-extrabold">Organization Needs (Adjust Capacity)</h2>
              <div className="mt-3 space-y-3">
                {orgNeeds.length === 0 ? (
                  <p className="text-sm text-slate-500">No needs registered for this organization.</p>
                ) : (
                  orgNeeds.map((n) => (
                    <div key={n.need_id} className="rounded-xl border border-slate-200 p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <span className="font-bold">{n.shelter_name}</span>
                          <span className="ml-2 text-xs text-slate-500">
                            Need {n.needed_quantity} · In transit {n.in_transit_quantity}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            setAdjustingNeedId(n.need_id);
                            setAdjustQty(n.needed_quantity);
                          }}
                          className="btn-secondary px-3 py-1.5 text-xs"
                        >
                          Adjust Qty
                        </button>
                      </div>
                      {adjustingNeedId === n.need_id && (
                        <form
                          onSubmit={(e) => handleAdjustNeed(e, n)}
                          className="mt-3 flex flex-wrap items-end gap-2 border-t border-slate-100 pt-3"
                        >
                          <input
                            type="number"
                            min={0}
                            value={adjustQty}
                            onChange={(e) => setAdjustQty(Number(e.target.value))}
                            className="w-24 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                            required
                          />
                          <input
                            type="text"
                            value={adjustReason}
                            onChange={(e) => setAdjustReason(e.target.value)}
                            placeholder="Reason (e.g. received local drop-off)"
                            className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                          />
                          <button type="submit" className="btn-primary px-3 py-1.5 text-xs">
                            Save
                          </button>
                        </form>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="card p-6">
              <h2 className="text-lg font-extrabold">Incoming Volunteer Runs</h2>
              <div className="mt-3 space-y-2.5">
                {incomingRuns.length === 0 ? (
                  <p className="text-sm text-slate-500">No incoming runs for this shelter yet.</p>
                ) : (
                  incomingRuns.map((run) => (
                    <div
                      key={run.run_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 text-sm"
                    >
                      <div>
                        <span className="font-mono text-xs text-slate-500">
                          #{run.run_id.slice(0, 8)}
                        </span>
                        <span className="ml-2 font-bold">
                          {run.claimed_quantity} items ({run.vehicle_type})
                        </span>
                      </div>
                      <RunStatusBadge status={run.status} />
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </section>
      )}
    </AppShell>
  );
}
