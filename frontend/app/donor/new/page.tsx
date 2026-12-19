"use client";

import AppShell from "../../components/AppShell";

export default function NewDonation() {
  return (
    <AppShell>
      <div className="max-w-2xl">
        <h1 className="text-3xl font-extrabold">Register donation</h1>
        <form className="card mt-6 grid gap-5 p-6" onSubmit={(e) => e.preventDefault()}>
          <label className="text-sm font-bold">Item type
            <select className="mt-2 w-full rounded-xl border border-slate-300 p-3"><option>BLANKET</option><option>JACKET</option></select>
          </label>
          <label className="text-sm font-bold">Committed quantity
            <input className="mt-2 w-full rounded-xl border border-slate-300 p-3" type="number" min="1" defaultValue="1" />
          </label>
          <label className="text-sm font-bold">Size or variant
            <input className="mt-2 w-full rounded-xl border border-slate-300 p-3" />
          </label>
          <label className="text-sm font-bold">Collection address
            <textarea className="mt-2 w-full rounded-xl border border-slate-300 p-3" />
          </label>
          <button className="btn-primary" type="submit">Create donation and parcels</button>
        </form>
      </div>
    </AppShell>
  );
}
