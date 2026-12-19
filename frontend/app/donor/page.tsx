import AppShell from "../components/AppShell";
import Link from "next/link";

export default function Donor() {
  return (
    <AppShell>
      <div className="flex items-center justify-between">
        <div><h1 className="text-3xl font-extrabold">My donations</h1><p className="mt-2 text-slate-600">Track parcels and volunteer custody.</p></div>
        <Link href="/donor/new" className="btn-primary">New donation</Link>
      </div>
      <div className="card mt-8 p-6 text-slate-600">No donations loaded. Connect to the backend or register one.</div>
    </AppShell>
  );
}
