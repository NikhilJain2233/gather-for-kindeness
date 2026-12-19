"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, CalendarDays, MapPin, PackageCheck } from "lucide-react";
import AppShell from "../components/AppShell";
import { DispatchRun, fetchMyRuns } from "../../lib/dispatch";

export default function MissionCompletePage() {
  const [runs, setRuns] = useState<DispatchRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    fetchMyRuns()
      .then((items) => setRuns(items.filter((run) => run.status === "DELIVERED")))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="eyebrow">Your history</p>
            <h1 className="mt-2 text-3xl font-extrabold">Completed deliveries</h1>
            <p className="mt-2 text-sm text-slate-500">A record of deliveries confirmed by the dispatch system.</p>
          </div>
          <Link href="/dashboard" className="btn-secondary shrink-0 text-sm">
            Back to dashboard
          </Link>
        </div>

        {loading ? (
          <div className="card mt-6 p-6 text-sm text-slate-500" role="status">Loading your delivery history…</div>
        ) : error ? (
          <div className="card mt-6 p-6">
            <h2 className="font-bold">History is unavailable</h2>
            <p className="mt-2 text-sm text-slate-500">We couldn’t load your completed deliveries. Check your connection and try again.</p>
            <Link href="/dispatch" className="btn-secondary mt-4 text-sm">Open dispatch</Link>
          </div>
        ) : runs.length === 0 ? (
          <div className="card mt-6 p-6">
            <h2 className="font-bold">No completed deliveries yet</h2>
            <p className="mt-2 text-sm text-slate-500">Once a delivery is verified, it will appear here.</p>
            <Link href="/dispatch" className="btn-primary mt-4 text-sm">Browse deliveries <ArrowRight className="h-4 w-4" /></Link>
          </div>
        ) : (
          <div className="mt-6 space-y-3">
            {runs.map((run) => (
              <article key={run.run_id} className="card flex flex-wrap items-center justify-between gap-4 p-5">
                <div className="flex min-w-0 items-start gap-3">
                  <span className="dashboard-icon-chip mt-0.5"><PackageCheck className="h-5 w-5" /></span>
                  <div className="min-w-0">
                    <h2 className="font-bold">{run.shelter_name}</h2>
                    <p className="mt-1 text-sm text-slate-500">{run.delivered_quantity ?? "Quantity not recorded"} blankets delivered</p>
                    <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
                      <MapPin className="h-3.5 w-3.5" /> {run.distance_km == null ? "Distance not recorded" : `${run.distance_km} km`}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-500">
                  <CalendarDays className="h-4 w-4" />
                  {run.delivered_at ? new Date(run.delivered_at).toLocaleDateString() : "Date not recorded"}
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
