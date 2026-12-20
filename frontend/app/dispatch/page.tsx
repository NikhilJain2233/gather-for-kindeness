"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import AppShell from "../components/AppShell";
import { RunStatusBadge, SeverityBadge } from "../components/DispatchBadges";
import {
  cancelRun,
  claimPoolRun,
  DispatchClaimResponse,
  DispatchEvent,
  DispatchMatch,
  DispatchRun,
  fetchDispatchEvents,
  fetchDispatchMatches,
  fetchMyRuns,
  fetchShelterNeeds,
  presignProofUpload,
  rerouteRun,
  ShelterNeed,
  VEHICLE_CAPACITY_MAP,
  VehicleType,
  verifyRunDelivery,
  verifyRunPickup,
} from "../../lib/dispatch";

const eventLabels: Record<string, string> = {
  POOL_CLAIM_COMMITTED: "Pool claim committed",
  MIDROUTE_REROUTE_SPLIT: "Mid-route reroute split",
  COLD_WAVE_ALERT: "Cold-wave alert",
};

function formatEventType(value: string) {
  return eventLabels[value] ??
    value.toLowerCase().split("_").map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join(" ");
}

function MatchCardSkeleton() {
  return (
    <div className="card animate-pulse p-5" aria-hidden="true">
      <div className="h-5 w-24 rounded bg-[var(--surface-raised)]" />
      <div className="mt-4 h-6 w-2/3 rounded bg-[var(--surface-raised)]" />
      <div className="mt-2 h-4 w-1/2 rounded bg-[var(--surface-raised)]" />
      <div className="mt-5 h-16 rounded-xl bg-[var(--surface-raised)]" />
      <div className="mt-5 h-10 rounded-full bg-[var(--surface-raised)]" />
    </div>
  );
}

export default function DispatchPage() {
  const [city, setCity] = useState("");
  const [vehicleType, setVehicleType] = useState<VehicleType>("AUTO");
  const [matches, setMatches] = useState<DispatchMatch[]>([]);
  const [runs, setRuns] = useState<DispatchRun[]>([]);
  const [openNeeds, setOpenNeeds] = useState<ShelterNeed[]>([]);
  const [events, setEvents] = useState<DispatchEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [signedIn, setSignedIn] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Claim drawer state
  const [selectedMatch, setSelectedMatch] = useState<DispatchMatch | null>(null);
  const [claimQty, setClaimQty] = useState(1);
  const [claiming, setClaiming] = useState(false);
  const [lastClaim, setLastClaim] = useState<DispatchClaimResponse | null>(null);

  // Per-run inline action state
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [actionMode, setActionMode] = useState<
    "pickup" | "delivery" | "reroute" | "cancel" | null
  >(null);
  const [otpInput, setOtpInput] = useState("");
  const [pinInput, setPinInput] = useState("");
  const [actualQtyInput, setActualQtyInput] = useState<number>(1);
  const [targetNeedId, setTargetNeedId] = useState("");
  const [splitQtyInput, setSplitQtyInput] = useState<string>("");
  const [cancelReason, setCancelReason] = useState("");
  const [proofKeys, setProofKeys] = useState<string[]>([]);
  const [uploadingProof, setUploadingProof] = useState(false);
  const [submittingAction, setSubmittingAction] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [matchRes, needsRes, eventsRes] = await Promise.all([
        fetchDispatchMatches({ city: city.trim() || undefined, vehicleType, limit: 12 }),
        fetchShelterNeeds({ status: "OPEN", limit: 50 }),
        fetchDispatchEvents(20),
      ]);
      setMatches(matchRes);
      setOpenNeeds(needsRes);
      setEvents(eventsRes);

      const token =
        typeof window !== "undefined" ? localStorage.getItem("blanket-run-token") : null;
      setSignedIn(Boolean(token));
      if (token) {
        const myRunsRes = await fetchMyRuns();
        setRuns(myRunsRes);
      } else {
        setRuns([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dispatch board.");
    } finally {
      setLoading(false);
    }
  }, [city, vehicleType]);

  useEffect(() => {
    // Load dispatch matches and runs after the client mounts.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadData();
  }, [loadData]);

  function openClaim(match: DispatchMatch) {
    setSelectedMatch(match);
    setClaimQty(Math.max(1, match.recommended_quantity));
    setError("");
    setNotice("");
  }

  async function submitClaim(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedMatch) return;
    setClaiming(true);
    setError("");
    setNotice("");
    try {
      const res = await claimPoolRun({
        donation_id: selectedMatch.donation_id,
        shelter_need_id: selectedMatch.shelter_need_id,
        quantity: claimQty,
        vehicle_type: vehicleType,
        expected_donation_version: selectedMatch.donation_version,
        expected_need_version: selectedMatch.need_version,
      });
      setLastClaim(res);
      setSelectedMatch(null);
      setNotice(
        `Claimed ${res.run.claimed_quantity} items for ${res.run.shelter_name}. Save your OTP & PIN below.`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Claim failed.");
    } finally {
      setClaiming(false);
    }
  }

  function openRunAction(
    run: DispatchRun,
    mode: "pickup" | "delivery" | "reroute" | "cancel"
  ) {
    setActiveRunId(run.run_id);
    setActionMode(mode);
    setOtpInput("");
    setPinInput("");
    setActualQtyInput(run.collected_quantity ?? run.claimed_quantity);
    setTargetNeedId(run.suggested_reroute_need_id ?? "");
    setSplitQtyInput(run.surplus_quantity > 0 ? String(run.surplus_quantity) : "");
    setCancelReason("");
    setProofKeys([]);
    setError("");
  }

  async function handleProofFile(runId: string, file: File) {
    if (
      file.type !== "image/jpeg" &&
      file.type !== "image/png" &&
      file.type !== "image/webp"
    ) {
      setError("Proof image must be JPEG, PNG, or WebP.");
      return;
    }
    setUploadingProof(true);
    setError("");
    try {
      const presigned = await presignProofUpload({
        run_id: runId,
        content_type: file.type,
        filename: file.name,
      });
      const putRes = await fetch(presigned.upload_url, {
        method: "PUT",
        headers: presigned.required_headers,
        body: file,
      });
      if (!putRes.ok) {
        throw new Error(`S3 upload failed (${putRes.status})`);
      }
      setProofKeys((prev) => [...prev, presigned.object_key]);
      setNotice(`Uploaded proof photo (${file.name}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Proof upload failed.");
    } finally {
      setUploadingProof(false);
    }
  }

  async function submitRunAction(e: React.FormEvent, run: DispatchRun) {
    e.preventDefault();
    setSubmittingAction(true);
    setError("");
    setNotice("");
    try {
      if (actionMode === "pickup") {
        await verifyRunPickup(run.run_id, {
          otp: otpInput.trim(),
          actual_quantity: actualQtyInput,
        });
        setNotice(`Run ${run.run_id.slice(0, 8)} verified for pickup (IN_TRANSIT).`);
      } else if (actionMode === "delivery") {
        await verifyRunDelivery(run.run_id, {
          pin: pinInput.trim(),
          actual_received_quantity: actualQtyInput,
          proof_object_keys: proofKeys,
        });
        setNotice(`Run ${run.run_id.slice(0, 8)} delivered!`);
      } else if (actionMode === "reroute") {
        const splitQty = splitQtyInput.trim() ? Number(splitQtyInput) : undefined;
        const res = await rerouteRun(run.run_id, {
          target_shelter_need_id: targetNeedId || undefined,
          split_quantity: splitQty,
        });
        setNotice(
          `Rerouted ${res.rerouted_quantity} items to ${res.target_shelter_need.shelter_name}.`
        );
      } else if (actionMode === "cancel") {
        await cancelRun(run.run_id, cancelReason.trim());
        setNotice(`Run ${run.run_id.slice(0, 8)} cancelled and stock restored.`);
      }
      setActiveRunId(null);
      setActionMode(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setSubmittingAction(false);
    }
  }

  return (
    <AppShell>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Winter Blanket Relief</p>
          <h1 className="mt-1 text-3xl font-extrabold">Dispatch Board</h1>
          <p className="mt-1 text-sm text-slate-600">
            Atomic partial pool claims, cold-wave priority matching, and custody verification.
          </p>
        </div>

        <div className="dispatch-filter-bar">
          <input
            type="text"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="Filter city (e.g. Delhi)"
            className="dispatch-filter-city"
          />
          <select
            value={vehicleType}
            onChange={(e) => setVehicleType(e.target.value as VehicleType)}
            className="dispatch-filter-vehicle"
          >
            {(Object.keys(VEHICLE_CAPACITY_MAP) as VehicleType[]).map((vt) => (
              <option key={vt} value={vt}>
                {vt} (max {VEHICLE_CAPACITY_MAP[vt]})
              </option>
            ))}
          </select>
          <button type="button" onClick={() => void loadData()} className="btn-secondary dispatch-filter-refresh">
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-5 rounded-xl border border-red-200 bg-red-50 p-3 text-sm font-medium text-red-800">
          {error}
        </div>
      )}
      {notice && (
        <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm font-medium text-emerald-800">
          {notice}
        </div>
      )}

      {lastClaim && (
        <div className="dispatch-claim-confirmation mt-5 rounded-2xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-extrabold text-[var(--lime)]">
              Atomic Claim Confirmed — {lastClaim.run.shelter_name}
            </h2>
            <button
              type="button"
              onClick={() => setLastClaim(null)}
            className="text-sm font-bold text-[var(--lime)] underline"
            >
              Dismiss
            </button>
          </div>
          <p className="mt-1 text-sm text-slate-700">
            Save these one-time custody codes. They are only shown once at claim time:
          </p>
          <div className="mt-3 flex flex-wrap items-start gap-4">
            <div className="rounded-xl bg-white px-4 py-2">
              <span className="text-sm font-bold uppercase text-slate-500">Pickup OTP</span>
              <p className="font-mono text-xl font-extrabold text-[var(--cream)]">
                {lastClaim.pickup_otp}
              </p>
            </div>
            <div className="rounded-xl bg-[var(--surface-raised)] p-3 text-center">
              <QRCodeSVG
                value={JSON.stringify({
                  run_id: lastClaim.run.run_id,
                  pickup_otp: lastClaim.pickup_otp,
                })}
                size={144}
                bgColor="#f5f0e1"
                fgColor="#0a0a0a"
                level="Q"
                aria-label={`Pickup handoff QR for run ${lastClaim.run.run_id}`}
              />
              <p className="mt-2 text-sm font-bold text-[var(--cream)]">Pickup handoff QR</p>
            </div>
            <div className="rounded-xl bg-white px-4 py-2">
              <span className="text-sm font-bold uppercase text-slate-500">Delivery PIN</span>
              <p className="font-mono text-xl font-extrabold text-[var(--cream)]">
                {lastClaim.delivery_pin}
              </p>
            </div>
          </div>
        </div>
      )}

      {selectedMatch && (
        <form onSubmit={submitClaim} className="card mt-6 border-2 border-[var(--lime)] p-6">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="eyebrow">Claim Blanket Pool</p>
              <h2 className="mt-1 text-xl font-bold">
                {selectedMatch.donation_title} → {selectedMatch.shelter_name}
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Available pool: {selectedMatch.available_quantity} | Remaining shelter need:{" "}
                {selectedMatch.remaining_unclaimed_need} | Vehicle cap:{" "}
                {VEHICLE_CAPACITY_MAP[vehicleType]}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedMatch(null)}
              className="text-sm font-semibold text-slate-500"
            >
              Close
            </button>
          </div>
          <div className="mt-4 flex flex-wrap items-end gap-4">
            <label className="text-sm font-bold">
              Quantity to claim
              <input
                type="number"
                min={1}
                max={Math.min(
                  VEHICLE_CAPACITY_MAP[vehicleType],
                  selectedMatch.available_quantity,
                  selectedMatch.remaining_unclaimed_need
                )}
                value={claimQty}
                onChange={(e) => setClaimQty(Number(e.target.value))}
                className="mt-1 block w-36 rounded-xl border border-slate-300 px-3 py-2"
                required
              />
            </label>
            <button type="submit" disabled={claiming} className="btn-primary">
              {claiming ? "Claiming..." : "Confirm Atomic Claim"}
            </button>
          </div>
        </form>
      )}

      <section className="mt-8">
        <h2 className="text-xl font-extrabold">Cold-Wave Priority Matches</h2>
        {loading ? (
          <div className="mt-4 grid gap-4 md:grid-cols-2" role="status" aria-label="Loading dispatch matches">
            {[0, 1, 2, 3].map((item) => <MatchCardSkeleton key={item} />)}
          </div>
        ) : matches.length === 0 ? (
          <div className="card mt-3 p-6">
            <h3 className="text-lg font-bold">No active dispatch matches</h3>
            <p className="mt-2 text-sm text-[var(--muted)]">
              Register available donation stock and an open shelter need to create a match.
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              {!signedIn && (
                <Link href="/login" className="btn-primary">Sign in to claim</Link>
              )}
              {signedIn && (
                <Link href="/donor/new" className="btn-primary">Register a donation</Link>
              )}
              <Link href="/explore" className="btn-secondary">Explore map</Link>
            </div>
          </div>
        ) : (
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {matches.map((m) => (
              <div
                key={`${m.donation_id}-${m.shelter_need_id}`}
                className="card flex flex-col justify-between p-5"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <SeverityBadge severity={m.cold_wave_severity} />
                    <span className="text-xs font-bold text-slate-500">
                      Score {m.match_score.toFixed(1)} · {m.min_temp_c.toFixed(1)}°C
                      {m.distance_km !== null ? ` · ${m.distance_km} km` : ""}
                    </span>
                  </div>
                  <h3 className="mt-3 text-lg font-bold">{m.shelter_name}</h3>
                  <p className="text-sm text-slate-600">
                    From hub: <span className="font-semibold">{m.donation_title}</span> ({m.city})
                  </p>
                  <div className="dispatch-stock-grid mt-3 rounded-xl p-3">
                    <div>
                      <span>Available</span>
                      <p>{m.available_quantity}</p>
                    </div>
                    <div>
                      <span>In transit</span>
                      <p>{openNeeds.find((need) => need.need_id === m.shelter_need_id)?.in_transit_quantity ?? 0}</p>
                    </div>
                    <div>
                      <span>Need remaining</span>
                      <p>{m.remaining_unclaimed_need}</p>
                    </div>
                    <div>
                      <span>Inventory versions</span>
                      <p>v{m.donation_version} / v{m.need_version}</p>
                    </div>
                  </div>
                  {m.reason_tags.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {m.reason_tags.map((tag) => (
                        <span
                          key={tag}
                          className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600"
                        >
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div className="mt-4">
                  <button
                    type="button"
                    onClick={() => openClaim(m)}
                    className="btn-primary w-full text-sm"
                  >
                    Claim Pool Run ({m.recommended_quantity} items)
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="mt-10">
        <h2 className="text-xl font-extrabold">My Active & Recent Runs</h2>
        {runs.length === 0 ? (
          <div className="card mt-3 p-6 text-sm text-slate-600">
            No runs assigned to your account yet (sign in and claim a match above).
          </div>
        ) : (
          <div className="mt-4 grid gap-4">
            {runs.map((run) => {
              const isSelected = activeRunId === run.run_id;
              const isTerminal = run.status === "DELIVERED" || run.status === "CANCELLED";
              return (
                <div key={run.run_id} className="card p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <RunStatusBadge status={run.status} />
                        <span className="font-mono text-xs text-slate-500">
                          {run.run_id.slice(0, 8)}
                        </span>
                        <span className="text-xs font-semibold text-slate-600">
                          {run.vehicle_type} · {run.claimed_quantity} claimed
                          {run.surplus_quantity > 0 && ` · ${run.surplus_quantity} surplus`}
                        </span>
                      </div>
                      <h3 className="mt-2 text-lg font-bold">{run.shelter_name}</h3>
                    </div>

                    {!isTerminal && (
                      <div className="flex flex-wrap gap-2">
                        {run.status === "CLAIMED" && (
                          <button
                            type="button"
                            onClick={() => openRunAction(run, "pickup")}
                            className="btn-primary text-xs"
                          >
                            Verify Pickup OTP
                          </button>
                        )}
                        {(run.status === "IN_TRANSIT" || run.status === "REROUTE_NEEDED") && (
                          <>
                            <Link
                              href={`/live-tracking?run=${encodeURIComponent(run.run_id)}`}
                              className="btn-secondary text-xs"
                            >
                              Open Live Tracking
                            </Link>
                            <button
                              type="button"
                              onClick={() => openRunAction(run, "delivery")}
                              className="btn-primary text-xs"
                            >
                              Verify Delivery PIN
                            </button>
                            <button
                              type="button"
                              onClick={() => openRunAction(run, "reroute")}
                              className="btn-secondary text-xs"
                            >
                              Reroute / Split
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          onClick={() => openRunAction(run, "cancel")}
                          className="rounded-xl border border-red-200 bg-white px-3 py-2 text-xs font-bold text-red-700"
                        >
                          Cancel Run
                        </button>
                      </div>
                    )}
                  </div>

                  {isSelected && actionMode && (
                    <form
                      onSubmit={(e) => submitRunAction(e, run)}
                      className="mt-4 rounded-xl border border-slate-200 bg-[var(--surface-raised)] p-4"
                    >
                      {actionMode === "pickup" && (
                        <div className="flex flex-wrap items-end gap-3">
                          <label className="text-xs font-bold">
                            Pickup OTP
                            <input
                              type="text"
                              value={otpInput}
                              onChange={(e) => setOtpInput(e.target.value)}
                              className="mt-1 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                              required
                            />
                          </label>
                          <label className="text-xs font-bold">
                            Actual Quantity
                            <input
                              type="number"
                              min={1}
                              max={run.claimed_quantity}
                              value={actualQtyInput}
                              onChange={(e) => setActualQtyInput(Number(e.target.value))}
                              className="mt-1 block w-28 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                              required
                            />
                          </label>
                          <button type="submit" disabled={submittingAction} className="btn-primary text-xs">
                            Confirm Pickup
                          </button>
                        </div>
                      )}

                      {actionMode === "delivery" && (
                        <div className="space-y-3">
                          <div className="flex flex-wrap items-end gap-3">
                            <label className="text-xs font-bold">
                              Delivery PIN
                              <input
                                type="text"
                                value={pinInput}
                                onChange={(e) => setPinInput(e.target.value)}
                                className="mt-1 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                                required
                              />
                            </label>
                            <label className="text-xs font-bold">
                              Received Quantity
                              <input
                                type="number"
                                min={1}
                                max={run.claimed_quantity}
                                value={actualQtyInput}
                                onChange={(e) => setActualQtyInput(Number(e.target.value))}
                                className="mt-1 block w-28 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                                required
                              />
                            </label>
                            <label className="text-xs font-bold">
                              Photo Proof (optional)
                              <input
                                type="file"
                                accept="image/jpeg,image/png,image/webp"
                                disabled={uploadingProof}
                                onChange={(e) => {
                                  const f = e.target.files?.[0];
                                  if (f) void handleProofFile(run.run_id, f);
                                }}
                                className="mt-1 block text-xs"
                              />
                            </label>
                          </div>
                          {proofKeys.length > 0 && (
                            <p className="text-xs text-emerald-700">
                              Attached proofs: {proofKeys.length}
                            </p>
                          )}
                          <button type="submit" disabled={submittingAction || uploadingProof} className="btn-primary text-xs">
                            Confirm Delivery
                          </button>
                        </div>
                      )}

                      {actionMode === "reroute" && (
                        <div className="flex flex-wrap items-end gap-3">
                          <label className="text-xs font-bold">
                            Target Shelter Need
                            <select
                              value={targetNeedId}
                              onChange={(e) => setTargetNeedId(e.target.value)}
                              className="mt-1 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                            >
                              <option value="">Auto-select best fallback shelter</option>
                              {openNeeds
                                .filter((n) => n.need_id !== run.shelter_need_id)
                                .map((n) => (
                                  <option key={n.need_id} value={n.need_id}>
                                    {n.shelter_name} ({n.city}, need {n.remaining_unclaimed_need})
                                  </option>
                                ))}
                            </select>
                          </label>
                          <label className="text-xs font-bold">
                            Split Qty (blank = full run)
                            <input
                              type="number"
                              min={1}
                              max={run.claimed_quantity}
                              value={splitQtyInput}
                              onChange={(e) => setSplitQtyInput(e.target.value)}
                              placeholder="All"
                              className="mt-1 block w-32 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                            />
                          </label>
                          <button type="submit" disabled={submittingAction} className="btn-primary text-xs">
                            Execute Atomic Reroute
                          </button>
                        </div>
                      )}

                      {actionMode === "cancel" && (
                        <div className="flex flex-wrap items-end gap-3">
                          <label className="flex-1 text-xs font-bold">
                            Cancellation Reason
                            <input
                              type="text"
                              minLength={2}
                              value={cancelReason}
                              onChange={(e) => setCancelReason(e.target.value)}
                              placeholder="e.g. Vehicle breakdown"
                              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                              required
                            />
                          </label>
                          <button
                            type="submit"
                            disabled={submittingAction}
                            className="rounded-xl bg-red-600 px-4 py-2 text-xs font-bold text-white"
                          >
                            Confirm Cancel
                          </button>
                        </div>
                      )}
                    </form>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section className="mt-10">
        <h2 className="text-xl font-extrabold">Live Custody & Reroute Telemetry</h2>
        <div className="card mt-3 divide-y divide-slate-100">
          {events.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">No dispatch events recorded yet.</p>
          ) : (
            events.map((ev) => (
              <div key={ev.event_id} className="flex flex-wrap items-center justify-between gap-2 p-4 text-sm">
                <div>
                  <span className="font-mono text-sm font-bold text-[var(--lime)]">
                    {formatEventType(ev.event_type)}
                  </span>
                  <p className="text-slate-700">{ev.detail}</p>
                </div>
                <span className="text-xs text-slate-400">
                  {new Date(ev.created_at).toLocaleString()}
                </span>
              </div>
            ))
          )}
        </div>
      </section>
    </AppShell>
  );
}
