"use client";

import { useEffect, useRef, useState } from "react";
import { Html5Qrcode } from "html5-qrcode";
import AppShell from "../components/AppShell";

export default function Scan() {
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const scanner = new Html5Qrcode("parcel-scanner");
    scanner.start(
      { facingMode: "environment" },
      { fps: 10, qrbox: { width: 250, height: 250 } },
      (text) => { setResult(text); void scanner.stop(); },
      () => {}
    ).catch((reason) => setError(String(reason)));
    return () => { void scanner.stop().catch(() => {}); };
  }, []);
  return (
    <AppShell>
      <h1 className="text-3xl font-extrabold">Scan parcel QR</h1>
      <p className="mt-2 text-slate-600">Camera access is used only for local QR scanning.</p>
      <div className="card mt-6 overflow-hidden p-4">
        <div id="parcel-scanner" className="mx-auto max-w-md" />
        {result && <p className="mt-4 break-all rounded-xl bg-emerald-50 p-3">Scanned verification: {result}</p>}
        {error && <p className="mt-4 rounded-xl bg-red-50 p-3 text-red-700">Camera unavailable: {error}</p>}
      </div>
      <div className="card mt-5 p-5">
        <label className="text-sm font-bold">Manual verification fallback
          <input className="mt-2 w-full rounded-xl border border-slate-300 p-3" placeholder="Parcel ID or QR token" />
        </label>
      </div>
    </AppShell>
  );
}
