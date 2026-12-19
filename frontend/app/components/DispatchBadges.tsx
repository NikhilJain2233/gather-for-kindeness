"use client";

export function SeverityBadge({ severity }: { severity: string }) {
  const styles =
    severity === "CRITICAL"
      ? "bg-red-100 text-red-800 border-red-200"
      : severity === "HIGH"
        ? "bg-amber-100 text-amber-800 border-amber-200"
        : "bg-slate-100 text-slate-700 border-slate-200";

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-bold ${styles}`}
    >
      {severity}
    </span>
  );
}

export function RunStatusBadge({ status }: { status: string }) {
  const styles =
    status === "REROUTE_NEEDED"
      ? "bg-amber-100 text-amber-900 border-amber-300"
      : status === "IN_TRANSIT"
        ? "bg-blue-100 text-blue-800 border-blue-200"
        : status === "DELIVERED"
          ? "bg-emerald-100 text-emerald-800 border-emerald-200"
          : status === "CANCELLED"
            ? "bg-slate-100 text-slate-500 border-slate-200"
            : "bg-teal-100 text-teal-800 border-teal-200";

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-bold ${styles}`}
    >
      {status.replaceAll("_", " ")}
    </span>
  );
}
