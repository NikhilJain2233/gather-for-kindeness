"use client";

export function SeverityBadge({ severity }: { severity: string }) {
  const tone =
    severity.toUpperCase() === "CRITICAL"
      ? "critical"
      : severity.toUpperCase() === "HIGH"
        ? "high"
        : "normal";

  return (
    <span className={`status-badge status-badge--${tone}`}>
      {severity}
    </span>
  );
}

export function RunStatusBadge({ status }: { status: string }) {
  const tone =
    status === "IN_TRANSIT"
      ? "transit"
      : status === "REROUTE_NEEDED"
        ? "high"
        : status === "CANCELLED"
          ? "cancelled"
          : "normal";

  return (
    <span className={`status-badge status-badge--${tone}`}>
      {status.replaceAll("_", " ")}
    </span>
  );
}
